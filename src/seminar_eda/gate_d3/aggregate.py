"""Verify and aggregate D3 evidence without relaunching engines."""

from collections import Counter, defaultdict
from contextlib import ExitStack
from itertools import accumulate
from pathlib import Path
from statistics import correlation
from tempfile import TemporaryDirectory

from .artifacts import (
    digest,
    encode,
    extract_verified,
    hashes,
    identity,
    member,
    read_json,
    verify_zip,
    write_csv,
    write_json,
)
from .engines import parse_if4, verify_if5
from .plan import slots
from .journal import ARCHIVE_MANIFEST, SINGLE_ENGINE_EVIDENCE, _pair_selection, _verified_history
from .statistics import describe, event_signature, run_metrics


def _load_evidence(path: Path, scratch: Path) -> tuple[dict, list[dict], Path]:
    manifest = verify_zip(path, ARCHIVE_MANIFEST, "files")
    if manifest["kind"] == SINGLE_ENGINE_EVIDENCE:
        raise ValueError(f"Single-engine pilot evidence is diagnostic only: {path}")
    if manifest["kind"] != "D3_EVIDENCE":
        raise ValueError(f"Unexpected archive type: {path}")
    extract_verified(path, scratch, manifest, "files", ARCHIVE_MANIFEST)
    if not (scratch / "attempts").exists():
        (scratch / "attempts").mkdir()
    config = read_json(scratch / "config.json")
    plan = read_json(scratch / "plan.json")
    lock = read_json(scratch / "execution_lock.json")
    exp = manifest["experiment"]
    bound = {k: v for k, v in lock.items() if k != "compatibility_id"}
    if (
        manifest["compatibility_id"] != lock["compatibility_id"]
        or identity(bound) != lock["compatibility_id"]
        or manifest["plan_id"] != plan["plan_id"]
        or lock["plan_id"] != plan["plan_id"]
        or "single_engine" in lock
        or lock["config_sha256"] != identity(config)
        or plan["config_sha256"] != identity(config)
        or identity({k: v for k, v in plan.items() if k != "plan_id"}) != plan["plan_id"]
        or identity(read_json(scratch / "query_suites.json")) != plan["queries_sha256"]
        or identity(read_json(scratch / "input_manifest.json")) != plan["input_sha256"]
        or identity(read_json(scratch / "common_stream_manifest.json")) != plan["streams_sha256"]
    ):
        raise ValueError(f"Evidence config/plan/lock mismatch: {path}")
    schedule = [slot for slot in slots(plan, config, exp) if slot["owner"] == exp]
    rows = _verified_history(scratch, schedule, lock)
    return {"config": config, "plan": plan, "lock": lock, **manifest}, rows, scratch


def _table(rows: list[dict], by: list[str], fields: list[str], expected: int) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[key] for key in by)].append(row)
    return [
        {
            **dict(zip(by, key, strict=True)),
            "metric": field,
            **describe([row[field] for row in group if row[field] is not None], expected),
        }
        for key, group in groups.items()
        for field in fields
    ]


def _coverage(
    plan: dict, config: dict, selected: dict, locations: dict, wanted: list[str]
) -> tuple[list[dict], list[dict]]:
    coverage, slots_table = [], []
    design = config["experiments"]
    timeout_enabled = config["resource_policy"]["execution_timeout_seconds"] is not None
    for exp in wanted:
        spec = design["experiments"][exp]
        if spec["kind"] == "ANALYSIS":
            continue
        schedule = slots(plan, config, exp)
        for slot in schedule:
            row = selected.get(slot["slot_id"])
            case = plan["cases"][slot["workload_id"]]
            slots_table.append(
                {
                    "experiment": exp,
                    **slot,
                    "graph": case["graph"],
                    "k": case["k"],
                    "stream": case["stream"],
                    "status": row["status"]
                    if row
                    else ("MISSING_DEPENDENCY" if slot["owner"] != exp else "PENDING"),
                    "run_id": row["run_id"] if row else None,
                }
            )
        for engine in design["engines"]:
            for dimension in ("all", "graph", "k", "stream"):
                groups = defaultdict(list)
                for slot in schedule:
                    if slot["engine"] == engine:
                        case = plan["cases"][slot["workload_id"]]
                        groups["all" if dimension == "all" else case[dimension]].append(slot)
                for label, group in groups.items():
                    counts = Counter(
                        selected[row["slot_id"]]["status"]
                        for row in group
                        if row["slot_id"] in selected
                    )
                    missing_dep = sum(
                        row["slot_id"] not in selected and row["owner"] != exp for row in group
                    )
                    attempted = len(group) - sum(row["slot_id"] not in selected for row in group)
                    coverage.append(
                        {
                            "experiment": exp,
                            "engine": engine,
                            "dimension": dimension,
                            "group": label,
                            "expected": len(group),
                            "recorded": attempted,
                            "missing": len(group) - attempted,
                            "missing_dependency": missing_dep,
                            "successful": counts["SUCCESS"],
                            "failed": counts["FAILED"],
                            "resource_limit": counts["RESOURCE_LIMIT"],
                            "timeout": counts["TIMEOUT"],
                            "blocked": counts["BLOCKED"],
                            "completion_rate": (
                                counts["SUCCESS"] / attempted if attempted else None
                            ),
                            "resource_failure_rate": counts["RESOURCE_LIMIT"] / attempted
                            if attempted
                            else None,
                            "timeout_rate": (
                                counts["TIMEOUT"] / attempted
                                if attempted and timeout_enabled
                                else None
                            ),
                            "status": (
                                "MISSING_DEPENDENCY"
                                if missing_dep
                                else "PARTIAL"
                                if attempted != len(group)
                                else "COMPLETE"
                            ),
                            "owner_evidence_present": exp in locations,
                        }
                    )
    return coverage, slots_table


def _recheck(
    row: dict, root: Path, stream: dict, case: dict, config: dict, lock: dict
) -> tuple[list[dict], dict]:
    folder = member(root, row["artifact_dir"])
    result = row["outcome"]
    path = member(folder, result["report"])
    request = read_json(folder / "request.json")
    expected = {
        **{
            k: row[k]
            for k in (
                "run_id",
                "case_id",
                "session_id",
                "engine",
                "repetition",
                "attempt",
                "experiment_id",
                "workload_id",
            )
        },
        **{
            k: case[k]
            for k in (
                "coordinates",
                "namespace",
                "semantics",
                "k",
                "updates",
                "indices_sha256",
                "source_sha256",
            )
        },
        "digest_version": config["gate_d3"]["digest_version"],
        "input_sha256": {k: case[f"{k}_sha256"] for k in ("graph", "query", "stream")},
    }
    if any(request.get(key) != value for key, value in expected.items()):
        raise ValueError("Recorded request differs from the execution plan")
    # Check the operation sequence against the archive-bound stream manifest.
    operations = stream["operations"]
    steps, summary = parse_if4(path, row["run_id"], row["case_id"], row["engine"], operations)
    if summary != result["summary"] or summary["status"] != "PASS":
        raise ValueError("Successful ledger row has incompatible IF-4 summary")
    verify_if5(folder / "if5_run.jsonl", summary, path, request, lock["engines"][row["engine"]])
    if read_json(folder / "observation.json") != result["observation"]:
        raise ValueError("Attempt observation differs from archived verifier output")
    return steps, summary


def _correlation(metrics: list[dict]) -> list[dict]:
    cohorts = defaultdict(list)
    seen = set()
    for row in metrics:
        source = "EXP02" if "EXP02" in row["experiments"] else "EXP07"
        key = (row["k"], row["engine"], row["effective_mode"], row["metric"])
        if (row["workload_id"], key) in seen:
            continue
        seen.add((row["workload_id"], key))
        cohorts[(*key, source)].append(row)
    out = []
    for (k, engine, mode, metric, source), rows in cohorts.items():
        for field in (
            "vertices",
            "edges",
            "density",
            "edge_label_types",
            "edge_connectivity",
            "symmetry",
            "mean_event_volume",
        ):
            pairs = [
                (row[field], row["median"])
                for row in rows
                if row[field] is not None and row["median"] is not None
            ]
            x, y = zip(*pairs) if pairs else ((), ())
            value = correlation(x, y) if len(set(x)) > 1 and len(set(y)) > 1 else None
            out.append(
                {
                    "k": k,
                    "engine": engine,
                    "effective_mode": mode,
                    "metric": metric,
                    "source": source,
                    "query_feature": field,
                    "n_queries": len(pairs),
                    "pearson_r": value,
                    "status": "OBSERVED" if value is not None else "UNAVAILABLE",
                }
            )
    return out


def _analyze(
    root: Path,
    manifest: dict,
    rows: list[dict],
    origins: dict,
    locations: dict,
    selection: list[str],
) -> dict:
    plan, config, lock = (manifest[key] for key in ("plan", "config", "lock"))
    design = config["experiments"]
    work_exps = set(selection)
    for exp in selection:
        spec = design["experiments"][exp]
        if spec["kind"] == "ANALYSIS":
            work_exps.update(spec["required"])
            work_exps.update(dep for dep in spec["optional"] if dep in locations)
    executed_exps = [
        exp
        for exp in plan["members"]
        if exp in work_exps and design["experiments"][exp]["kind"] != "ANALYSIS"
    ]
    schedule = {slot["slot_id"]: slot for exp in executed_exps for slot in slots(plan, config, exp)}
    chosen = _pair_selection(rows, list(schedule.values()), partial=True)
    coverage, execution_rows = _coverage(plan, config, chosen, locations, executed_exps)
    write_csv(root / "coverage.csv", coverage)
    write_csv(root / "execution_coverage.csv", execution_rows)
    write_csv(
        root / "attempts.csv",
        [{k: v for k, v in row.items() if k not in {"outcome"}} for row in rows],
    )
    with (root / "run_ledger.jsonl").open("wb") as ledger:
        for row in rows:
            ledger.write(encode(row) + b"\n")
    pairs = defaultdict(list)
    for row in chosen.values():
        pairs[row["workload_id"], row["repetition"]].append(row)

    graph = read_json(next(iter(locations.values())) / "input_manifest.json")["graphs"]
    query = read_json(next(iter(locations.values())) / "query_suites.json")["queries"]
    stream_data = read_json(next(iter(locations.values())) / "common_stream_manifest.json")
    metrics, correctness, speedups, prefixes = [], [], [], []
    signatures = defaultdict(list)
    by_workload = defaultdict(list)
    for exp in executed_exps:
        for key in plan["members"][exp]:
            by_workload[key].append(exp)
    for (key, rep), pair in pairs.items():
        case = plan["cases"][key]
        stream = stream_data[
            "native" if case["stream_type"] == "NATIVE_RETAINED_STREAM" else "common"
        ][case["stream_id"]]
        base = {
            "workload_id": key,
            "repetition": rep,
            "graph": case["graph"],
            "query_id": case["query_id"],
            "k": case["k"],
            "stream": case["stream"],
            "stream_id": case["stream_id"],
            "stream_type": case["stream_type"],
            "updates": case["updates"],
            "experiments": by_workload[key],
            "insertion_share": case["insertion_share"],
            "deletion_share": case["deletion_share"],
        }
        results = {}
        for row in pair:
            if row["status"] != "SUCCESS":
                continue
            engine = row["engine"]
            steps, parsed = _recheck(row, origins[row["run_id"]], stream, case, config, lock)
            signatures[key, engine, row["effective_mode"]].append(
                tuple(identity(value) for value in event_signature(steps))
            )
            values = run_metrics(row, steps, parsed)
            fields = {
                "engine": engine,
                "effective_mode": row["effective_mode"],
                "requested_mode": row["requested_mode"],
                "run_id": row["run_id"],
                "fallback_reason": row["fallback_reason"],
                "session_id": row["session_id"],
            }
            metrics.append({**base, **fields, **values})
            results[engine] = (steps, values, row)
            if "EXP05" in selection and set(by_workload[key]) & {"EXP01", "EXP04", "EXP08"}:
                points = set(design["experiments"]["EXP05"]["prefixes"])
                for index, cumulative in enumerate(accumulate(s["t_step_ns"] for s in steps), 1):
                    if index in points:
                        prefixes.append(
                            {
                                **base,
                                **fields,
                                "prefix_updates": index,
                                "cumulative_processing_ns": cumulative,
                            }
                        )
        both = set(results) == {"E1", "E2"}
        same_session = len({row["session_id"] for row in pair}) == 1
        count_parity = digest_parity = first_mismatch = None
        if both and same_session:
            s1, s2 = [event_signature(results[e][0]) for e in ("E1", "E2")]
            count_parity, digest_parity = s1[0] == s2[0], s1[1] == s2[1]
            first_mismatch = next(
                (i for i, (a, b) in enumerate(zip(zip(*s1), zip(*s2), strict=True)) if a != b), None
            )
        correctness.append(
            {
                **base,
                "same_session": same_session,
                **{f"{row['engine']}_status": row["status"] for row in pair},
                "event_count_parity": count_parity,
                "digest_parity": digest_parity,
                "first_mismatch_step_index": first_mismatch,
                "available_engines": sorted(results),
                "verdict": "FULL_RUN_PARITY"
                if count_parity and digest_parity
                else "MISMATCH"
                if both and same_session
                else "UNAVAILABLE_INCOMPLETE_PAIR",
            }
        )
        if count_parity and digest_parity:
            a, b = results["E1"], results["E2"]
            for metric in ("stream_processing_ns", "end_to_end_ns"):
                num, den = a[1][metric], b[1][metric]
                speedups.append(
                    {
                        **base,
                        "metric": metric,
                        "e1_mode": a[2]["effective_mode"],
                        "e2_mode": b[2]["effective_mode"],
                        "speedup": num / den if den else None,
                        "e1_run_id": a[2]["run_id"],
                        "e2_run_id": b[2]["run_id"],
                        "session_id": a[2]["session_id"],
                    }
                )
    expected = (
        design["official_repetitions"]
        if lock["mode"] == "OFFICIAL"
        else design["experiments"]["PILOT_D4"]["repetitions"]
    )
    dimensions = ["workload_id", "engine", "effective_mode"]
    metric_names = (
        [
            key
            for key in metrics[0]
            if key
            not in {
                "workload_id",
                "repetition",
                "graph",
                "query_id",
                "k",
                "stream",
                "stream_id",
                "stream_type",
                "updates",
                "experiments",
                "insertion_share",
                "deletion_share",
                "engine",
                "effective_mode",
                "requested_mode",
                "run_id",
                "fallback_reason",
                "session_id",
            }
        ]
        if metrics
        else []
    )
    statistics = _table(metrics, dimensions, metric_names, expected)
    speedup_stats = _table(
        [{**row, "time_metric": row["metric"]} for row in speedups],
        ["workload_id", "time_metric", "e1_mode", "e2_mode"],
        ["speedup"],
        expected,
    )
    event_stability = []
    for (key, engine, mode), values in signatures.items():
        prefix = {
            "workload_id": key,
            "engine": engine,
            "effective_mode": mode,
            "n_valid": len(values),
            "n_expected": expected,
        }
        enough = len(values) > 1
        event_stability.append(
            {
                **prefix,
                "count_stable": (all(s[0] == values[0][0] for s in values) if enough else None),
                "digest_stable": all(s[1] == values[0][1] for s in values) if enough else None,
            }
        )
    for file, contents in (
        ("metrics", metrics),
        ("correctness", correctness),
        ("speedups", speedups),
        ("statistics", statistics),
        ("speedup_statistics", speedup_stats),
        ("result_stability", event_stability),
    ):
        write_csv(root / f"{file}.csv", contents)
    write_csv(root / "graph_context.csv", [{"graph": key, **value} for key, value in graph.items()])
    streams = defaultdict(dict)
    for key in by_workload:
        case = plan["cases"][key]
        row = {
            name: case[name]
            for name in (
                "stream_id",
                "stream_type",
                "updates",
                "insertions",
                "deletions",
                "insertion_share",
                "deletion_share",
                "edge_labels_by_operation",
            )
        }
        streams[case["stream_type"]][case["stream_id"]] = row
    write_csv(
        root / "stream_context.csv", [row for group in streams.values() for row in group.values()]
    )

    if "EXP03" in selection:
        event_volumes = {
            tuple(row[key] for key in dimensions): row["mean"]
            for row in statistics
            if row["metric"] == "event_volume"
        }
        complexity = []
        for row in statistics:
            case = plan["cases"][row["workload_id"]]
            memberships = by_workload[row["workload_id"]]
            if not set(memberships) & {"EXP02", "EXP07"}:
                continue
            features = query[case["query_id"]]
            complexity.append(
                {
                    **row,
                    "k": case["k"],
                    "query_id": case["query_id"],
                    "experiments": memberships,
                    **features,
                    "edge_label_types": len(features["edge_labels"]),
                    "mean_event_volume": event_volumes.get(tuple(row[key] for key in dimensions)),
                }
            )
        write_csv(root / "EXP03_query_complexity.csv", complexity)
        write_csv(root / "EXP03_correlations.csv", _correlation(complexity))
    if "EXP05" in selection:
        write_csv(root / "EXP05_prefix_timing.csv", prefixes)
    if "EXP09" in selection:
        keys = {
            key
            for key, exps in by_workload.items()
            if set(exps)
            & {
                *design["experiments"]["EXP09"]["required"],
                *design["experiments"]["EXP09"]["optional"],
            }
        }
        for file, contents in (
            ("performance", statistics),
            ("results", event_stability),
            ("speedup", speedup_stats),
        ):
            write_csv(root / f"EXP09_{file}.csv", [r for r in contents if r["workload_id"] in keys])

    analysis_status = {}
    for exp in selection:
        spec = design["experiments"][exp]
        if spec["kind"] == "ANALYSIS":
            missing = [
                dep
                for dep in spec["required"]
                if dep not in locations
                or any(
                    row["status"] in ("PENDING", "MISSING_DEPENDENCY")
                    for row in execution_rows
                    if row["experiment"] == dep
                )
            ]
            analysis_status[exp] = {
                "status": "ANALYSIS_PENDING" if missing else "COMPLETE_COVERAGE",
                "missing_or_incomplete_sources": missing,
                "optional_sources_present": [dep for dep in spec["optional"] if dep in locations],
            }
    write_json(root / "analysis_status.json", analysis_status)
    return {
        "unique_selected_executions": len(chosen),
        "attempts": len(rows),
        "matched_pairs": sum(row["verdict"] == "FULL_RUN_PARITY" for row in correctness),
        "analysis": analysis_status,
    }


def aggregate(
    archives: list[Path], output: Path, *, experiment: str | None = None, figures: bool = True
) -> dict:
    """Produce one report per compatible environment/engine configuration cohort."""
    if not archives:
        raise ValueError("Supply at least one D3 evidence ZIP")
    with ExitStack() as stack:
        scratch = Path(stack.enter_context(TemporaryDirectory(prefix="d3-aggregate-")))
        cohorts, archives_seen, group_definition = {}, set(), None
        for file in sorted(archives, key=str):
            checksum = digest(file)
            if checksum in archives_seen:
                continue
            meta, rows, location = _load_evidence(file, scratch / checksum)
            definition = (meta["plan_id"], meta["lock"]["runner_sha256"], meta["lock"]["mode"])
            if group_definition is not None and definition != group_definition:
                raise ValueError(
                    "Evidence from different plans, runner versions or modes cannot be merged"
                )
            group_definition = definition
            archives_seen.add(checksum)
            cohort = cohorts.setdefault(
                meta["compatibility_id"],
                {
                    "meta": meta,
                    "attempts": {},
                    "roots": {},
                    "archives": [],
                    "owners": {},
                    "duplicates": 0,
                },
            )
            cohort["archives"].append(
                {"path": str(file), "sha256": checksum, "experiment": meta["experiment"]}
            )
            cohort["owners"][meta["experiment"]] = location
            for row in rows:
                cohort["duplicates"] += row["run_id"] in cohort["attempts"]
                prior = cohort["attempts"].setdefault(row["run_id"], row)
                existing = cohort["roots"].setdefault(row["run_id"], location)
                folder = member(location, row["artifact_dir"])
                old_folder = member(existing, row["artifact_dir"])
                if (
                    prior.get("in_flight_snapshot_only") or row.get("in_flight_snapshot_only")
                ) and (prior["execution_lock"], prior["slot_id"], prior["attempt"]) == (
                    row["execution_lock"],
                    row["slot_id"],
                    row["attempt"],
                ):
                    if not row.get("in_flight_snapshot_only"):
                        cohort["attempts"][row["run_id"]] = row
                        cohort["roots"][row["run_id"]] = location
                    continue
                if prior != row or (
                    existing != location
                    and hashes(folder, [p for p in folder.rglob("*") if p.is_file()])
                    != hashes(old_folder, [p for p in old_folder.rglob("*") if p.is_file()])
                ):
                    raise ValueError(f"Conflicting duplicate run: {row['run_id']}")
        output.mkdir(parents=True, exist_ok=False)
        results = {}
        for cohort_id, cohort in sorted(cohorts.items()):
            meta = cohort["meta"]
            design = meta["config"]["experiments"]["experiments"]
            if experiment is not None and experiment not in design:
                raise ValueError(f"Unknown analysis selection: {experiment}")
            if experiment:
                selection = [experiment]
            elif meta["lock"]["mode"] == "PILOT":
                selection = ["PILOT_D4"]
            else:
                selection = [
                    key
                    for key, value in design.items()
                    if value["kind"] in {"CORE", "ANALYSIS"} or key in cohort["owners"]
                ]
            target = output if len(cohorts) == 1 else output / cohort_id[:16]
            target.mkdir(exist_ok=True)
            rows = sorted(cohort["attempts"].values(), key=lambda row: row["run_id"])
            info = _analyze(target, meta, rows, cohort["roots"], cohort["owners"], selection)
            repeated = Counter(row["slot_id"] for row in rows)
            write_csv(
                target / "duplicate_slots.csv",
                [
                    {"slot_id": slot, "distinct_attempts": count}
                    for slot, count in repeated.items()
                    if count > 1
                ],
                ["slot_id", "distinct_attempts"],
            )
            if figures:
                from .figures import plot_summary

                plot_summary(target, meta["plan"], meta["config"], selection)
            results[cohort_id] = {
                **info,
                "selection": selection,
                "directory": str(target),
                "source_archives": cohort["archives"],
                "duplicate_copied_records": cohort["duplicates"],
                "slots_with_multiple_attempts": sum(n > 1 for n in repeated.values()),
            }
        result = {
            "schema_version": 1,
            "plan_id": group_definition[0],
            "cohorts": results,
            "comparisons_across_environment_cohorts": False,
        }
        write_json(
            output / "aggregation_manifest.json",
            {**result, "files": hashes(output, [p for p in output.rglob("*") if p.is_file()])},
        )
        return result
