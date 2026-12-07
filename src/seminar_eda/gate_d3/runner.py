"""Sequential paired execution with durable attempt history and resumable evidence."""

from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from .artifacts import (
    decode,
    digest,
    extract_verified,
    hashes,
    identity,
    member,
    read_json,
    write_csv,
    write_json,
)
from .engines import (
    SHA256,
    adapter,
    adapter_argv,
    adapter_identity,
    parse_if4,
    validate_result,
    verify_package,
)
from .journal import (
    ARCHIVE_MANIFEST,
    Checkpoints,
    _append,
    _checkpoint_meta,
    _progress,
    _verified_history,
    completed_slots,
    evidence_kind,
)
from .plan import slots
from .supervisor import environment, supervise
from .workloads import stream_input, verified_d2


def utc() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def runner_identity(root: Path) -> dict:
    tracked = list((root / "src/seminar_eda/gate_d3").glob("*.py"))
    tracked += [
        root / f"src/seminar_eda/gate_b/{name}.py" for name in ("newsp", "records", "__init__")
    ]
    commit = dirty = None
    if (root / ".git").exists():
        commit = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
        ).strip()
        dirty = bool(subprocess.check_output(["git", "-C", str(root), "status", "--porcelain"]))
    return {
        "code_sha256": identity(hashes(root, tracked)),
        "git_commit": commit,
        "git_dirty": dirty,
    }


def preflight(
    config: dict,
    plan: dict,
    experiment: str,
    mode: str,
    workload: Path | None,
    roots: dict,
    approval: Path | None = None,
    *,
    fixtures: bool = False,
    engine: str = "BOTH",
) -> dict:
    spec = config["experiments"]["experiments"][experiment]
    registry = config["engine_registry"]
    policy = config["resource_policy"]
    blockers, missing, packages = [], [], {}
    compatible, memory = environment()
    memory_required = policy["memory_bytes"] + policy["host_reserve_bytes"]
    if memory["available_bytes"] < memory_required:
        blockers.append(
            f"Insufficient available RAM for shared envelope: {memory_required} bytes required"
        )
    if policy["monitor"] != "linux-proc-sampled-tree-rss":
        blockers.append("Unimplemented process-tree enforcement policy")
    if any(
        policy[key] is not None
        for key in ("thread_limit", "logical_work_limit", "file_limit_bytes", "tuple_limit")
    ):
        blockers.append(
            "Configured native limits require a revised, qualified owner adapter and runner"
        )
    if not workload or not workload.is_file():
        missing.append("gate_d2_workload.zip")
    else:
        try:
            verified_d2(workload, config["gate_d3"]["d2"])
        except (ValueError, OSError, KeyError, BadZipFile) as error:
            blockers.append(str(error))
    if engine not in {"BOTH", *config["experiments"]["engines"]}:
        raise ValueError(f"Unknown engine selection: {engine}")
    if engine != "BOTH" and (experiment != "PILOT_D4" or mode == "OFFICIAL"):
        blockers.append("Single-engine execution is limited to DRY_RUN/PILOT for PILOT_D4")
    selected_engines = config["experiments"]["engines"] if engine == "BOTH" else [engine]
    for selected in selected_engines:
        registration = registry["engines"][selected]
        root = roots.get(selected)
        pin = registration["package_manifest_sha256"]
        if root is None or not (root / "engine_manifest.json").is_file():
            missing.append(f"{selected}/engine_manifest.json")
        if not pin:
            blockers.append(registration["status"])
        if root is not None and pin:
            try:
                package = adapter(root, pin, selected, fixtures=fixtures)
                for key in ("measurement_mode", "timing_contract"):
                    if package[key] != registry[key]:
                        raise ValueError(f"{selected} incompatible {key}")
                packages[selected] = package
            except (ValueError, OSError, KeyError) as error:
                blockers.append(str(error))
    if (
        len(packages) == 2
        and packages["E1"]["effective_limits"] != packages["E2"]["effective_limits"]
    ):
        blockers.append("E1/E2 native resource limits differ")
    if any(plan["cases"][key]["replay_status"] != "success" for key in plan["members"][experiment]):
        blockers.append("D2 stream replay failed on at least one selected graph")
    if mode == "PILOT" and spec["kind"] != "PILOT":
        blockers.append("PILOT mode requires PILOT_D4")
    if mode == "OFFICIAL" or (mode == "DRY_RUN" and spec["kind"] in {"CORE", "OPTIONAL"}):
        pin = config["gate_d3"]["official_approval_sha256"]
        if fixtures or not pin or not approval or not approval.is_file() or digest(approval) != pin:
            blockers.append("OFFICIAL_AUTHORIZED pending pinned D4 qualification and Lead approval")
        else:
            evidence = read_json(approval)
            unlocked = {
                **config,
                "gate_d3": {**config["gate_d3"], "official_approval_sha256": None},
            }
            expected = {
                "config_sha256_without_approval": identity(unlocked),
                "input_sha256": plan["input_sha256"],
                "environment_sha256": identity(compatible),
                "engine_packages": {
                    key: value["manifest_sha256"] for key, value in packages.items()
                },
                "d4_status": "QUALIFIED",
                "decision": "OFFICIAL_AUTHORIZED",
            }
            refs = evidence.get("evidence", {})
            required = {"real_e1_e2_if3_if4_if5", "m0", "resource_validation", "kaggle_pilot"}
            if (
                any(evidence.get(k) != v for k, v in expected.items())
                or experiment not in evidence.get("experiments", [])
                or not isinstance(evidence.get("approved_by"), str)
                or not evidence["approved_by"].strip()
                or not required <= set(refs)
            ):
                blockers.append(
                    "Official qualification does not cover this environment/configuration"
                )
            else:
                for key in sorted(required):
                    try:
                        ref = refs[key]
                        if (
                            not SHA256.fullmatch(ref["sha256"])
                            or digest(member(approval.parent, ref["path"])) != ref["sha256"]
                        ):
                            raise ValueError("SHA-256 mismatch")
                    except (OSError, ValueError, KeyError, TypeError) as error:
                        blockers.append(f"Invalid qualification evidence for {key}: {error}")
        if spec["kind"] not in {"CORE", "OPTIONAL"}:
            blockers.append("Selected experiment is not an official execution experiment")
        if spec["kind"] == "OPTIONAL" and experiment not in config["gate_d3"]["optional_enabled"]:
            blockers.append(f"{experiment} is disabled in the locked configuration")
    return {
        "missing": missing,
        "blockers": blockers,
        "packages": packages,
        "environment": compatible,
        "memory": memory,
    }


def _lock(
    root: Path, config: dict, plan: dict, mode: str, checks: dict, single_engine: str | None
) -> dict:
    source = runner_identity(root)
    bound = {
        "plan_id": plan["plan_id"],
        "config_sha256": identity(config),
        "runner_sha256": source["code_sha256"],
        "mode": mode,
        "resource_policy": config["resource_policy"],
        "environment": checks["environment"],
        "engines": {key: adapter_identity(value) for key, value in checks["packages"].items()},
    }
    if single_engine is not None:
        bound["single_engine"] = single_engine
    return {**bound, "compatibility_id": identity(bound)}


def _prepare(zip_path: Path, dest: Path, config: dict, plan: dict, assigned: list[dict]) -> dict:
    manifest = verified_d2(zip_path, config["gate_d3"]["d2"])
    # Only copy matching inputs required by the selected owner, with exact D2 bytes.
    dest.mkdir()
    prepared, verified_streams = {}, {}
    with ZipFile(zip_path) as archive:
        for key in dict.fromkeys(row["workload_id"] for row in assigned):
            case = plan["cases"][key]
            paths = {}
            for kind in ("graph", "query"):
                name = case[f"{kind}_file"]
                target = member(dest, name)
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(name) as source, target.open("xb") as output:
                        shutil.copyfileobj(source, output)
                    target.chmod(0o444)
                if manifest["output_sha256"][name] != case[f"{kind}_sha256"]:
                    raise ValueError(f"Plan {kind} does not match archived D2 input")
                paths[kind] = target
            stream_key = (case["stream_id"], case["stream_sha256"], case["indices_sha256"])
            if stream_key not in verified_streams:
                raw, indices, parsed = stream_input(archive, case["source"], case["updates"])
                if (
                    sha256(raw).hexdigest() != case["stream_sha256"]
                    or identity(indices) != case["indices_sha256"]
                ):
                    raise ValueError("Derived stream or source indices changed")
                target = dest / f"{case['stream_sha256']}.graph"
                if not target.exists():
                    target.write_bytes(raw)
                    target.chmod(0o444)
                verified_streams[stream_key] = (
                    target,
                    ["+" if op == b"e" else "-" for op, _ in parsed],
                )
            paths["stream"], paths["operations"] = verified_streams[stream_key]
            prepared[key] = paths
    return prepared


def _stage_engine(package: dict, target: Path) -> dict:
    source = Path(package["root"])
    for name in [*package["files"], "engine_manifest.json"]:
        file = member(target, name)
        file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(member(source, name), file)
        file.chmod(0o555 if name == package["binary"] else 0o444)
    staged = {**package, "root": str(target)}
    verify_package(staged)
    return staged


def _active(
    run: Path,
    attempt: dict,
    paths: dict,
    config: dict,
    package: dict,
    policy: dict,
    checks: Checkpoints,
    deadline: float,
) -> dict:
    case = attempt["case"]
    folder = run / ".active" / attempt["run_id"]
    folder.mkdir(parents=True)
    input_sha256 = {key: case[f"{key}_sha256"] for key in ("graph", "query", "stream")}
    request = {
        **{
            key: attempt[key]
            for key in (
                "run_id",
                "case_id",
                "session_id",
                "attempt",
                "engine",
                "repetition",
                "experiment_id",
                "workload_id",
                "slot_id",
                "order_in_pair",
            )
        },
        **{
            key: case[key]
            for key in (
                "coordinates",
                "namespace",
                "semantics",
                "k",
                "updates",
                "indices_sha256",
                "source_sha256",
            )
        },
        "input_paths": {key: str(paths[key]) for key in input_sha256},
        "input_sha256": input_sha256,
        "digest_version": config["gate_d3"]["digest_version"],
        "resource_policy": policy,
        "package_root": package["root"],
        "package_manifest_sha256": package["manifest_sha256"],
        "requested_mode": package["requested_mode"],
        "report_dir": str(folder),
    }
    request_path = folder / "request.json"
    write_json(request_path, request)
    engine_measure, checker_measure, validation_measure, outcome = {}, {}, {}, {}
    status, reason = "FAILED", None
    try:
        verify_package(package)
        for key, expected in input_sha256.items():
            if digest(paths[key]) != expected:
                raise ValueError(f"Staged input changed: {key}")
        engine_measure = supervise(
            adapter_argv(package, "launcher", request_path),
            folder,
            folder / "engine.log",
            policy,
            deadline,
            checks.tick,
        )
        status, reason = engine_measure["status"], engine_measure["reason"]
        raw_report = folder / f"{request['run_id']}.run.jsonl"
        if status == "SUCCESS" and package["scope"] != "fixture":
            checker = member(Path(package["root"]), package["if4_checker"])
            checker_measure = supervise(
                [sys.executable, "-B", str(checker), str(raw_report)],
                folder,
                folder / "if4_checker.log",
                policy,
                deadline,
                checks.tick,
                run_timeout=False,
            )
            status, reason = checker_measure["status"], checker_measure["reason"]
            if status not in {"SUCCESS", "SESSION_INTERRUPTED"}:
                status, reason = "FAILED", f"IF-4 checker: {reason}"
        if status == "SUCCESS":
            validation_measure = supervise(
                adapter_argv(package, "verifier", request_path),
                folder,
                folder / "verifier.log",
                policy,
                deadline,
                checks.tick,
                run_timeout=False,
            )
            status, reason = validation_measure["status"], validation_measure["reason"]
            if status not in {"SUCCESS", "SESSION_INTERRUPTED"}:
                status, reason = "FAILED", f"owner verifier: {reason}"
            if status == "SUCCESS":
                outcome = validate_result(folder, request, paths["operations"], package)
        verify_package(package)
        for key, expected in input_sha256.items():
            if digest(paths[key]) != expected:
                raise ValueError(f"Staged input changed during execution: {key}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        status, reason, outcome = "FAILED", str(error), {}
    effective = outcome.get("observation", {}).get("effective_mode")
    prefix = None
    raw_report = folder / f"{request['run_id']}.run.jsonl"
    if status != "SUCCESS" and raw_report.is_file() and not raw_report.is_symlink():
        try:
            _, prefix_summary = parse_if4(
                raw_report,
                request["run_id"],
                request["case_id"],
                request["engine"],
                paths["operations"],
            )
            prefix = {key: prefix_summary[key] for key in ("status", "steps_done", "steps_total")}
        except (OSError, ValueError, KeyError, TypeError):
            pass
    observation_file = folder / "observation.json"
    reported = {}
    if observation_file.is_file():
        try:
            observed = read_json(observation_file)
            reported = {k: observed.get(k) for k in ("effective_mode", "fallback_reason")}
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    attempt = {
        **{key: value for key, value in attempt.items() if key != "case"},
        "status": status,
        "reason": reason,
        "measurement": engine_measure,
        "verification_measurement": validation_measure,
        "if4_checker_measurement": checker_measure,
        "unadmitted_if4_prefix": prefix,
        "requested_mode": package["requested_mode"],
        "effective_mode": effective,
        "reported_mode": reported,
        "fallback_reason": outcome.get("observation", {}).get("fallback_reason"),
        "correctness": "UNCOMPARED",
        "finished_utc": utc(),
        "outcome": outcome,
        "execution_id": identity([attempt["execution_lock"], effective]),
    }
    final = run / "attempts" / attempt["run_id"]
    attempt["artifact_dir"] = final.relative_to(run).as_posix()
    write_json(folder / "attempt.json", attempt)
    # A directory becomes visible to the snapshot coordinator only after the attempt is complete.
    for artifact in folder.rglob("*"):
        if artifact.is_symlink() or (not artifact.is_file() and not artifact.is_dir()):
            artifact.unlink()
            raise ValueError("Owner adapter emitted an unsupported artifact path")
        if artifact.is_file():
            with artifact.open("rb") as file:
                os.fsync(file.fileno())
    folder.rename(final)
    _append(run, attempt)
    return attempt


def summary(
    config: dict,
    plan: dict,
    experiment: str,
    checks: dict,
    completed: int = 0,
    *,
    engine: str = "BOTH",
) -> dict:
    schedule = _schedule(plan, config, experiment, engine)
    assigned = [row for row in schedule if row["owner"] == experiment]
    reused = [row for row in schedule if row["owner"] != experiment]
    cases = [plan["cases"][name] for name in plan["members"][experiment]]
    spec = config["experiments"]["experiments"][experiment]
    suite = spec.get("suite")
    return {
        "experiment": experiment,
        "engine": engine,
        "scope": "PAIRED" if engine == "BOTH" else "SINGLE_ENGINE_DIAGNOSTIC",
        "plan_id": plan["plan_id"],
        "query_suite": config["gate_d3"]["core_suite"] if suite == "CONFIGURED_CORE" else suite,
        "graph_variants": sorted({row["graph"] for row in cases}),
        "k_values": sorted({row["k"] for row in cases}),
        "streams": sorted(
            {f"{row['stream_type']}/{row['stream_id']}/{row['stream_sha256']}" for row in cases}
        ),
        "repetitions": max((row["repetition"] for row in schedule), default=0),
        "logical_workloads": len(cases),
        "unique_workloads": len({r["workload_id"] for r in cases}),
        "assigned_workloads": len({r["workload_id"] for r in assigned}),
        "reused_dependencies": dict(Counter(row["owner"] for row in reused)),
        "complete_executions": completed,
        "pending_executions": len(assigned) - completed,
        "missing_artifacts": checks["missing"],
        "admission_blockers": checks["blockers"],
    }


def _schedule(plan: dict, config: dict, experiment: str, engine: str) -> list[dict]:
    return [row for row in slots(plan, config, experiment) if engine in ("BOTH", row["engine"])]


def run_experiment(
    kit: Path,
    config: dict,
    plan: dict,
    experiment: str,
    mode: str,
    workload: Path | None,
    roots: dict,
    output: Path,
    *,
    resume: Path | None = None,
    approval: Path | None = None,
    start: float | None = None,
    fixtures: bool = False,
    engine: str = "BOTH",
) -> dict:
    start = time.monotonic() if start is None else start
    if mode not in {"DRY_RUN", "PILOT", "OFFICIAL"}:
        raise ValueError(f"Invalid execution mode: {mode}")
    spec = config["experiments"]["experiments"][experiment]
    if spec["kind"] == "ANALYSIS":
        if mode != "DRY_RUN":
            raise ValueError("Use ANALYSIS for an analysis-only experiment")
        if engine != "BOTH":
            raise ValueError("Analysis requires paired evidence (BOTH)")
        return {
            **summary(config, plan, experiment, {"missing": [], "blockers": []}),
            "status": "DRY_RUN",
            "analysis_dependencies": {"required": spec["required"], "optional": spec["optional"]},
        }
    checks = preflight(
        config, plan, experiment, mode, workload, roots, approval, fixtures=fixtures, engine=engine
    )
    single_engine = None if engine == "BOTH" else engine
    schedule = _schedule(plan, config, experiment, engine)
    assigned = [row for row in schedule if row["owner"] == experiment]
    reused = [row for row in schedule if row["owner"] != experiment]
    lock_mode = ("PILOT" if experiment == "PILOT_D4" else "OFFICIAL") if mode == "DRY_RUN" else mode
    lock = _lock(kit, config, plan, lock_mode, checks, single_engine)
    session_id = f"d3_{datetime.now(UTC):%Y%m%dT%H%M%SZ}_{uuid4().hex[:12]}"
    prior = None
    if resume:
        try:
            prior = _checkpoint_meta(resume, experiment, lock)
        except (OSError, ValueError, KeyError, BadZipFile) as error:
            checks["blockers"].append(str(error))
    completed = 0
    if prior:
        with ZipFile(resume) as archive:
            restored = decode(archive.read("progress.json"))
            completed = restored["completed"]
    report = summary(config, plan, experiment, checks, completed, engine=engine)
    if mode == "DRY_RUN" or checks["blockers"] or checks["missing"]:
        result = {
            **report,
            "status": "DRY_RUN" if mode == "DRY_RUN" else "BLOCKED",
            "environment": checks["environment"],
            "memory": checks["memory"],
        }
        output.mkdir(parents=True, exist_ok=True)
        write_json(output / f"{experiment}_preflight_{session_id}.json", result)
        return result

    policy = config["resource_policy"]
    output.mkdir(parents=True, exist_ok=True)
    run = output / "runs" / experiment / session_id
    run.parent.mkdir(parents=True, exist_ok=True)
    if prior:
        extract_verified(resume, run, prior, "files", ARCHIVE_MANIFEST)
        (run / ARCHIVE_MANIFEST).unlink()
        (run / "attempts").mkdir(exist_ok=True)
        if any(
            identity(read_json(run / name)) != identity(value)
            for name, value in (
                ("config.json", config),
                ("execution_lock.json", lock),
                ("plan.json", plan),
            )
        ):
            raise ValueError("Restored config, plan or execution lock differs")
        rows = _verified_history(run, assigned, lock)
        (run / "previous_sessions").mkdir(exist_ok=True)
        write_json(
            run / "previous_sessions" / f"{prior['session_id']}.json",
            {"archive_sha256": digest(resume), "snapshot": restored},
        )
        active = restored.get("in_flight")
        if active:
            expected = next(
                (slot for slot in assigned if slot["slot_id"] == active["slot_id"]), None
            )
            if (
                not expected
                or active["session_id"] != prior["session_id"]
                or any(active.get(key) != value for key, value in expected.items())
                or active["run_id"] in {row["run_id"] for row in rows}
                or active["execution_lock"]
                != identity([lock["compatibility_id"], expected["slot_id"]])
            ):
                raise ValueError("Invalid in-flight attempt metadata in checkpoint")
            package = checks["packages"][active["engine"]]
            folder = member(run, f"attempts/{active['run_id']}")
            folder.mkdir()
            interrupted = {
                **active,
                "artifact_dir": folder.relative_to(run).as_posix(),
                "status": "SESSION_INTERRUPTED",
                "reason": "in flight when the checkpoint was taken",
                "correctness": "UNCOMPARED",
                "requested_mode": package["requested_mode"],
                "effective_mode": None,
                "outcome": {},
                "measurement": {},
                "execution_id": identity([active["execution_lock"], None]),
                "finished_utc": None,
                "in_flight_snapshot_only": True,
            }
            write_json(folder / "attempt.json", interrupted)
            _append(run, interrupted)
            rows.append(interrupted)
    else:
        run.mkdir()
        (run / "attempts").mkdir()
        (run / "run_ledger.jsonl").touch(exist_ok=False)
        write_json(run / "config.json", config)
        write_json(run / "execution_lock.json", lock)
        write_json(run / "plan.json", plan)
        write_csv(run / "execution_plan.csv", schedule)
        for filename in ("input_manifest.json", "query_suites.json", "common_stream_manifest.json"):
            shutil.copyfile(kit / "configs/gate_d3_manifests" / filename, run / filename)
        rows = []
    (run / "sessions").mkdir(exist_ok=True)
    write_json(
        run / "sessions" / f"{session_id}.json",
        {
            "session_id": session_id,
            "timestamp": utc(),
            "compatible": checks["environment"],
            "memory": checks["memory"],
            "disk": shutil.disk_usage(run)._asdict(),
            "source": runner_identity(kit),
            "input_uri": str(workload),
            "input_version": config["gate_d3"]["d2"]["run_id"],
            "input_sha256": config["gate_d3"]["d2"]["workload_sha256"],
            "source_of_session_timer": "monotonic notebook entry or command start",
        },
    )
    write_json(
        run / "manifest.json",
        {
            "schema_version": 1,
            "experiment": experiment,
            "run_id": session_id,
            "started_utc": utc(),
            "plan_id": plan["plan_id"],
            "lock_id": lock["compatibility_id"],
            "mode": mode,
            "engine": engine,
            "scope": report["scope"],
            "fixture": fixtures,
            "input_sha256": plan["input_sha256"],
        },
    )
    meta = {
        "kind": evidence_kind(lock),
        "experiment": experiment,
        "session_id": session_id,
        "compatibility_id": lock["compatibility_id"],
        "plan_id": plan["plan_id"],
    }
    if single_engine is not None:
        meta["single_engine"] = single_engine
    checkpoints = Checkpoints(run, output, start, policy, meta)
    progress = _progress(run, rows, assigned, reused, session_id, single_engine=single_engine)
    deadline = start + policy["safe_stop_seconds"]
    ordinals = Counter(row["slot_id"] for row in rows)
    session_error = None
    try:
        done = completed_slots(rows, assigned, single_engine)
        pending = [slot for slot in assigned if slot["slot_id"] not in done]
        with TemporaryDirectory(dir=run.parent, prefix=".d3-inputs-") as root:
            if pending and time.monotonic() + policy["minimum_launch_seconds"] < deadline:
                paths = _prepare(workload, Path(root) / "inputs", config, plan, pending)
                staged_engines = {
                    engine: _stage_engine(package, Path(root) / engine)
                    for engine, package in checks["packages"].items()
                }
                for index, slot in enumerate(pending, 1):
                    checkpoints.tick()
                    if time.monotonic() + policy["minimum_launch_seconds"] >= deadline:
                        break
                    if shutil.disk_usage(run).free < policy["disk_reserve_bytes"]:
                        raise OSError("Insufficient reserved disk to launch the next execution")
                    package = staged_engines[slot["engine"]]
                    case = plan["cases"][slot["workload_id"]]
                    ordinals[slot["slot_id"]] += 1
                    execution = {
                        **slot,
                        "case": case,
                        "case_id": (
                            f"nf_{case['graph'].lower()}__w{case['workload_id']}__k{case['k']}"
                        ),
                        "run_id": f"{session_id}-{index:04d}",
                        "session_id": session_id,
                        "attempt": ordinals[slot["slot_id"]],
                        "experiment_id": experiment,
                        "execution_lock": identity([lock["compatibility_id"], slot["slot_id"]]),
                        "started_utc": utc(),
                    }
                    _progress(
                        run,
                        rows,
                        assigned,
                        reused,
                        session_id,
                        {k: v for k, v in execution.items() if k != "case"},
                        single_engine=single_engine,
                    )
                    row = _active(
                        run,
                        execution,
                        paths[slot["workload_id"]],
                        config,
                        package,
                        policy,
                        checkpoints,
                        deadline,
                    )
                    rows.append(row)
                    _progress(run, rows, assigned, reused, session_id, single_engine=single_engine)
                    if row["status"] == "SESSION_INTERRUPTED":
                        break
            checkpoints.tick()
    except (OSError, ValueError, KeyError) as error:
        session_error = {"message": str(error), "time_utc": utc()}
        error_log = run / "session_errors" / f"{session_id}.json"
        error_log.parent.mkdir(exist_ok=True)
        write_json(error_log, session_error)
    finally:
        progress = _progress(run, rows, assigned, reused, session_id, single_engine=single_engine)
        if time.monotonic() - start >= policy["checkpoint_seconds"]:
            checkpoints.tick()
        checkpoints.finish(progress["pending"])

    return {
        **report,
        **progress,
        "status": "PARTIAL"
        if progress["pending"] or checkpoints.errors or session_error
        else "COMPLETE",
        "session_error": session_error,
        "elapsed_session_seconds": round(time.monotonic() - start, 3),
        "run_path": str(run),
        "archives": checkpoints.archives,
        "archive_errors": checkpoints.errors,
    }
