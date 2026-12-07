"""Run contained, resumable stages and publish Gate D2 handoff artifacts."""

import argparse
import os
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from seminar_eda.audit import _environment, _git_state, _peak_rss_bytes
from seminar_eda.checkpoint import sha256_file, write_json
from seminar_eda.config import SessionPaths, parse_registry
from seminar_eda.gate_b.acquire import input_specs
from seminar_eda.gate_c.workflow import (
    _memory_limit,
    checksums,
    digest_object,
    json_data,
    verify_input,
)
from seminar_eda.gate_d1.engines import APX_COMMIT, RF_COMMIT, build_engine, run_measured

from . import checkpoints, graphs, stages
from .pilot import failure_status
from .report import export_report
from .validation import validation_tables

ROOT = Path(__file__).resolve().parents[3]
DATASET = "netflow_newsp"
VARIANTS = ("xs", "s", "m", "l", "xl")
MIB = 2**20


def load_config(path: Path) -> dict:
    config = json_data(path)
    ranges = {
        "schema_version": (1, 1),
        "seed": (0, 2**32 - 1),
        "min_updates": (1, 10_000),
        "main_queries": (60, 90),
        "pilot_queries": (6, 12),
        "pilot_max_cases": (1, 48),
        "pilot_prefix_updates": (1, 1000),
        "pilot_timeout_seconds": (1, 120),
        "stage_timeout_seconds": (10, 1800),
        "ram_limit_mib": (512, 16384),
        "disk_reserve_mib": (128, 16384),
        "max_case_file_mib": (1, 128),
    }
    if config.keys() != ranges.keys() | {"sizes", "screen_sizes", "extra_seeds", "pilot_sizes"}:
        raise ValueError("Unexpected or missing Gate D2 config keys")
    for key, (low, high) in ranges.items():
        if type(config[key]) is not int or not low <= config[key] <= high:
            raise ValueError(f"Expected {key} in [{low}, {high}]")
    sizes = config["sizes"]
    if not isinstance(sizes, dict) or sizes.keys() != set(VARIANTS):
        raise ValueError("Expected target sizes xs, s, m, l and xl")
    counts = [sizes[key] for key in VARIANTS]
    if any(type(n) is not int or not 2 <= n <= 3_114_895 for n in counts) or counts != sorted(
        set(counts)
    ):
        raise ValueError("Target sizes must be strictly increasing within the source universe")
    for field in ("screen_sizes", "pilot_sizes"):
        values = config[field]
        if (
            not isinstance(values, list)
            or not values
            or len(set(values)) != len(values)
            or not set(values) <= set(VARIANTS)
        ):
            raise ValueError(f"Invalid {field}")
    if max(sizes[key] for key in config["pilot_sizes"]) > 100_000:
        raise ValueError("Pilot graph targets must have at most 100,000 vertices")
    seeds = config["extra_seeds"]
    if (
        not isinstance(seeds, list)
        or len(seeds) > 3
        or any(type(n) is not int or not 0 <= n < 2**32 for n in seeds)
        or len(set(seeds + [config["seed"]])) != len(seeds) + 1
    ):
        raise ValueError("Invalid extra seeds")
    return config


def source_identity() -> str:
    files = [
        *sorted((ROOT / "src/seminar_eda").rglob("*.py")),
        ROOT / "configs/datasets.json",
        ROOT / "scripts/run_gate_d2.py",
        ROOT / "pyproject.toml",
        ROOT / "uv.lock",
    ]
    return digest_object({str(path.relative_to(ROOT)): sha256_file(path) for path in files})


class Run:
    """A new run with immutable published checkpoints and local scratch."""

    def __init__(self, output: Path, work: Path, prior: Path | None, identity: dict, config: dict):
        self.output, self.work, self.prior = output, work, prior
        self.config, self.identity = config, identity
        self.cache = work / "cache"
        self.cache.mkdir()
        self.states = {}
        (output / "checkpoints").mkdir()
        (output / "logs").mkdir()

    def stage(
        self,
        key: str,
        task: str,
        relative: str,
        args: dict,
        dependencies: dict | None = None,
        *,
        reuse: bool = True,
    ) -> dict:
        identity = {**self.identity, "dependencies": dependencies or {}}
        start = perf_counter()
        target = self.work / key
        destination = self.output / relative
        previous = (
            checkpoints.restore(self.prior, key, relative, identity)
            if self.prior and reuse
            else None
        )
        log = self.work / f"{key}.log"
        state = {
            "run_id": self.output.name,
            "key": key,
            "identity": identity,
            "relative": relative,
            "status": "PASS",
            "log": f"logs/{key}.log",
        }
        if previous:
            artifacts = previous["output_sha256"]
            checkpoints.publish(self.prior / relative, destination, artifacts)
            state["reused_from"] = self.prior.name
            state["resumed_measurement"] = previous.get("measurement") or previous.get(
                "resumed_measurement"
            )
            log.write_text(f"Verified checkpoint reused from {self.prior.name}\n", encoding="utf-8")
        else:
            target.mkdir()
            request = self.work / f"{key}.request.json"
            write_json(
                request,
                {
                    "cache": str(self.cache),
                    "target": str(target),
                    "task": task,
                    "args": args,
                    "config": self.config,
                    "full": str(self.work / "source-data.json"),
                },
            )
            measured = {}
            try:
                reserve = self.config["disk_reserve_mib"] * MIB
                working_budget = (512 if task == "source" else 128) * MIB
                publish_budget = (128 if task == "graph" else 32) * MIB
                if (
                    shutil.disk_usage(self.work).free < reserve + working_budget
                    or shutil.disk_usage(self.output).free < reserve + publish_budget
                ):
                    raise OSError("No space left above configured disk reserve and stage budget")
                if self.config["ram_limit_bytes"] < 512 * MIB:
                    raise MemoryError("Available RAM below 512 MiB stage minimum")
                timeout = self.config["stage_timeout_seconds"]
                if task == "pilot":
                    timeout = min(timeout, self.config["pilot_timeout_seconds"] + 30)
                measured = run_measured(
                    [sys.executable, "-m", "seminar_eda.gate_d2.worker", str(request)],
                    log,
                    timeout,
                    self.config["ram_limit_bytes"],
                    256 * MIB,
                    ROOT,
                )
                state["measurement"] = measured
                if measured["exit_code"] or measured["timed_out"]:
                    captured = log.read_text(encoding="utf-8", errors="replace")
                    state["status"] = failure_status(measured, captured)
                    state["reason"] = (
                        "Stage wall timeout"
                        if measured["timed_out"]
                        else next((line for line in reversed(captured.splitlines()) if line), "")[
                            :500
                        ]
                    )
                else:
                    result = json_data(target / "result.json")
                    if not result["passed"]:
                        state["status"] = result["data"].get("status", "FAILED")
                        state["reason"] = result["data"].get(
                            "reason", "Stage checks failed; see result"
                        )
            except (OSError, ValueError, MemoryError) as error:
                state.update(
                    status=failure_status(
                        measured or {"timed_out": False, "exit_code": 1},
                        type(error).__name__ + ": " + str(error),
                    ),
                    reason=str(error),
                )
                with log.open("a", encoding="utf-8") as output:
                    output.write(f"{type(error).__name__}: {error}\n")
            # An interrupted writer can leave partial data. Publish only complete envelopes.
            artifacts = checksums(target) if (target / "result.json").is_file() else {}
            if artifacts:
                checkpoints.publish(target, destination, artifacts)
        checkpoints.publish(self.work, self.output / "logs", {log.name: sha256_file(log)})
        state.update(output_sha256=artifacts, elapsed_seconds=round(perf_counter() - start, 6))
        write_json(self.output / "checkpoints" / f"{key}.json", state)
        self.states[key] = state
        print(f"{key} {state['status']} ({state['elapsed_seconds']:.2f}s)", flush=True)
        if "result.json" in artifacts:
            return json_data(destination / "result.json")["data"]
        return {}

    def passed(self, key: str) -> bool:
        return self.states.get(key, {}).get("status") == "PASS"


def run_stages(run: Run, archive: Path, spec: dict, args: argparse.Namespace) -> dict:
    config = run.config
    full = run.stage(
        "source",
        "source",
        "source",
        {
            "archive": str(archive),
            "spec": spec["gate_b"],
        },
        reuse=False,
    )
    write_json(run.work / "source-data.json", full)
    data = {
        "full": full,
        "query": {},
        "candidates": [],
        "decision": {},
        "graphs": {},
        "streams": {},
        "pilot": [],
        "engine": {},
    }
    if not full:
        return data
    inventory = args.gate_c_inventory
    data["query"] = run.stage(
        "queries",
        "queries",
        "queries",
        {
            "archive": str(archive),
            "inventory": str(inventory) if inventory else None,
        },
        {"gate_c_inventory_sha256": sha256_file(inventory) if inventory else None},
    )
    if not all(row["status"] == "PASS" for row in full["streams"].values()):
        return data
    for method in graphs.METHODS:
        for seed in (config["seed"], *config["extra_seeds"]):
            key = f"screen-{method}-{seed}"
            candidate = run.stage(
                key,
                "screen",
                f"screening/{method}-{seed}",
                {
                    "method": method,
                    "seed": seed,
                },
            )
            if run.passed(key):
                candidate["stage"] = run.states[key]
                data["candidates"].append(candidate)
    decision = stages.choose(data["candidates"], config)
    data["decision"] = decision
    method = decision["selected"]
    if method is None:
        return data
    screened = next(
        c["rows"]
        for c in data["candidates"]
        if c["rows"][0]["method"] == method and c["rows"][0]["seed"] == config["seed"]
    )
    order = run.stage(
        "order",
        "order",
        "selection",
        {
            "method": method,
            "screen_hashes": {row["variant"]: row["membership_sha256_le_u32"] for row in screened},
        },
        reuse=False,
    )
    if not run.passed("order"):
        return data
    for variant in VARIANTS:
        base = f"datasets/netflow-{variant}"
        prefix_hash = order["prefix_hashes"][variant]
        graph_args = {"variant": variant, "method": method, "membership_sha256_le_u32": prefix_hash}
        graph = run.stage(f"graph-{variant}", "graph", f"{base}/graph", graph_args, graph_args)
        if run.passed(f"graph-{variant}"):
            data["graphs"][variant] = graph
            data["streams"][variant] = run.stage(
                f"streams-{variant}",
                "stream",
                f"{base}/streams",
                {
                    "variant": variant,
                    "graph_dir": str(run.output / base / "graph"),
                },
                {"graph_sha256": graph["sha256"], "ids_sha256": graph["ids_sha256"]},
            )
    return data


def run_pilot(run: Run, data: dict, args: argparse.Namespace) -> None:
    lock = data["query"]
    cases = []
    if run.passed("queries"):
        profiles = {row["query_id"]: row for row in lock["queries"]}
        # Rotate the insertion and mixed stream across queries, using the same choice at both sizes.
        for i, query_id in enumerate(lock["pilot"], 1):
            for k in (0, 1):
                for variant in run.config["pilot_sizes"]:
                    stream = ("Ninsertion.graph", "Ndeletion50.graph")[(i - 1) % 2]
                    cases.append(
                        {
                            "case_id": f"netflow-{variant}-{Path(stream).stem}__q-{i:03}__k{k}",
                            "variant": variant,
                            "stream": stream,
                            "k": k,
                            "query_id": query_id,
                            "engine": "E2",
                            "eligible": k < profiles[query_id]["edge_connectivity"],
                            "edge_connectivity": profiles[query_id]["edge_connectivity"],
                        }
                    )
    attempted = 0
    binary = None
    build = {
        "status": "BLOCKED",
        "source_commit": APX_COMMIT,
        "reason": "No eligible structural workload, or pilot disabled",
    }
    for case in cases:
        variant, stream_name = case["variant"], case["stream"]
        stream = data["streams"].get(variant, {}).get(stream_name, {})
        if not case["eligible"]:
            outcome = {"status": "NOT_APPLICABLE", "reason": "k outside 0 <= k < lambda(Q)"}
        elif stream.get("validation") != "PASS":
            outcome = {"status": "BLOCKED", "reason": "Missing validated graph or stream"}
        elif not stream["updates"]:
            outcome = {"status": "NOT_APPLICABLE", "reason": "Empty retained stream"}
        elif args.skip_matching or attempted >= run.config["pilot_max_cases"]:
            outcome = {"status": "BLOCKED", "reason": "Pilot disabled or configured case ceiling"}
        else:
            if attempted == 0:
                try:
                    binary, build = build_engine(
                        "e2",
                        run.work,
                        run.output / "logs",
                        args.apx_source,
                        args.rf_source,
                        run.config["ram_limit_bytes"],
                        run.config["max_case_file_mib"] * MIB,
                    )
                except (ValueError, OSError) as error:
                    build = {**build, "reason": str(error)}
            attempted += 1
            if binary is None:
                outcome = {"status": "BLOCKED", "reason": build["reason"]}
            else:
                graph = data["graphs"][variant]
                base = run.output / "datasets" / f"netflow-{variant}"
                files = {
                    "graph": str(base / "graph" / graph["graph_file"]),
                    "stream": str(base / "streams" / stream["stream_file"]),
                    "query": str(
                        run.output / "queries" / lock["exports"][case["query_id"]]["pilot"]
                    ),
                }
                key = f"pilot-{case['case_id']}"
                outcome = run.stage(
                    key,
                    "pilot",
                    f"pilot/{case['case_id']}",
                    {
                        "case": case,
                        "files": files,
                        "binary": str(binary),
                    },
                    {
                        "inputs": {role: sha256_file(Path(path)) for role, path in files.items()},
                        "binary_sha256": build["binary_sha256"],
                        "source_commit": APX_COMMIT,
                        "actual_ram_bytes": run.config["ram_limit_bytes"],
                    },
                )
                if not outcome:
                    state = run.states[key]
                    outcome = {
                        **state.get("measurement", {}),
                        "status": state["status"],
                        "reason": state.get("reason"),
                    }
        data["pilot"].append({**case, **outcome})
    data["pilot"].append(
        {
            "engine": "E1",
            "status": "BLOCKED",
            "reason": "Integrated E1 launcher and result ownership unverified",
        }
    )
    data["engine"] = build


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=ROOT / "configs/gate_d2.json")
    parser.add_argument("--gate-c-inventory", type=Path)
    parser.add_argument("--apx-source", type=Path)
    parser.add_argument("--rf-source", type=Path)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--skip-matching", action="store_true")
    parser.add_argument("--preflight-log", type=Path)
    parser.add_argument(
        "--source-pin", help="Verified source ZIP hash or checked-out commit from notebook"
    )
    args = parser.parse_args()
    for name, value in vars(args).items():
        if isinstance(value, Path):
            setattr(args, name, value.resolve())
    if args.resume and not args.resume.is_dir():
        parser.error("--resume requires an existing published run directory")
    if args.preflight_log and not args.preflight_log.is_file():
        parser.error("--preflight-log requires an existing test log")
    if args.gate_c_inventory and not args.gate_c_inventory.is_file():
        parser.error("--gate-c-inventory requires an existing C4.json")
    start, wall = datetime.now(UTC), perf_counter()
    config = load_config(args.config)
    git = _git_state(ROOT)
    paths = SessionPaths(data=args.data_root, work=args.work_root, output=args.output_root)
    if (
        paths.output.is_relative_to(paths.data)
        or paths.data.is_relative_to(paths.output)
        or paths.work.is_relative_to(paths.data)
    ):
        raise ValueError("DATA_ROOT must be separate from work and output writes")
    paths.output.mkdir(parents=True, exist_ok=True)
    environment = _environment(paths)
    limits = {**config, "ram_limit_bytes": _memory_limit(environment, config)}
    source = next(
        s
        for s in parse_registry((ROOT / "configs/datasets.json").read_bytes())
        if s["id"] == DATASET
    )
    spec = input_specs(source)[0]
    archive = paths.data / DATASET / spec["name"]
    try:
        raw = {
            **verify_input(archive, spec),
            "source_revision": source["version"],
            "status": "PASS",
        }
    except (OSError, ValueError) as error:
        raw = {"status": "BLOCKED", "reason": str(error), "expected_sha256": spec["sha256"]}
    run_id = f"{start:%Y%m%dT%H%M%SZ}-{uuid4().hex[:12]}"
    output = paths.output / run_id
    output.mkdir()
    identity = {
        "raw_sha256": raw.get("sha256"),
        "config_sha256": digest_object(config),
        "source_sha256": source_identity(),
        "source_pin": args.source_pin,
        "git": git,
        "numpy": environment["packages"].get("numpy"),
    }
    write_json(output / "environment.json", environment)
    write_json(output / "configuration.json", config)
    os.environ["PYTHONPATH"] = str(ROOT / "src")
    with TemporaryDirectory(prefix=f"d2-{run_id}-", dir=paths.work) as temporary:
        run = Run(output, Path(temporary), args.resume, identity, limits)
        os.environ.setdefault("MPLCONFIGDIR", str(run.work / "mpl"))
        if args.preflight_log:
            checkpoints.publish(
                args.preflight_log.parent,
                output / "logs",
                {args.preflight_log.name: sha256_file(args.preflight_log)},
            )
        data = (
            run_stages(run, archive, source, args)
            if raw["status"] == "PASS"
            else {
                "full": {},
                "query": {},
                "candidates": [],
                "decision": {},
                "graphs": {},
                "streams": {},
            }
        )
        data.update(pilot=[], engine={})
        validation = validation_tables(output, data, run.states, config)
        write_json(
            output / "checkpoints/D2.4-structural.json",
            {
                "run_id": run_id,
                "status": validation["status"],
                "identity": identity,
                "output_sha256": {
                    name: sha256_file(output / name)
                    for name in ("workload_manifest.csv", "workload_validation.csv")
                },
            },
        )
        if validation["status"] == "PASS":
            run_pilot(run, data, args)
        else:
            data["pilot"].append(
                {"status": "BLOCKED", "reason": "Structural validation incomplete"}
            )
        finish(run, data, validation, raw, config, start, wall)


def finish(
    run: Run, data: dict, validation: dict, raw: dict, config: dict, start: datetime, wall: float
) -> None:
    output = run.output
    status = "BLOCKED" if raw["status"] != "PASS" else "PARTIAL"
    # Real E1 availability and Colab execution are separate research limitations.
    e2_cases = [row for row in data["pilot"] if row.get("engine") == "E2"]
    complete = (
        validation["status"] == "PASS"
        and all(run.passed(f"screen-{method}-{config['seed']}") for method in graphs.METHODS)
        and any(row["status"].startswith("SUCCESS") for row in e2_cases)
    )
    if complete:
        status = "SUCCESS"
    export_report(output, data, validation, run.states, raw, status, run.identity, config)
    core = {
        "schema_version": 1,
        "run_id": output.name,
        "status": status,
        "started_at_utc": start.isoformat(),
        "identity": run.identity,
        "source": raw,
        "resume_from": run.prior.name if run.prior else None,
        "selected_method": data["decision"].get("selected"),
        "engine": data["engine"],
        "algorithm_pins": {"e2": APX_COMMIT, "rapidflow_upstream": RF_COMMIT},
        "experiment_scope": "D2 workload preparation and bounded E2 pilot",
        "e1_validation_status": "BLOCKED",
        "structural_status": validation["status"],
        "seed": config["seed"],
        "stage_statuses": {key: state["status"] for key, state in run.states.items()},
        "ram_limit_bytes": run.config["ram_limit_bytes"],
    }
    files = checksums(output)
    bundle_data = {
        key: digest
        for key, digest in files.items()
        if key.startswith(("datasets/", "queries/"))
        or key
        in {
            "workload_manifest.csv",
            "graph_manifest.json",
            "stream_manifest.json",
            "query_manifest.json",
        }
    }
    archives = {}
    archive_errors = {}
    bundles = (
        ("workload", bundle_data),
        (
            "evidence",
            {
                key: digest
                for key, digest in files.items()
                if not key.startswith("datasets/")
                and (not key.startswith("queries/") or key == "queries/result.json")
            },
        ),
    )
    for label, entries in bundles:
        try:
            submanifest = f"{label}_archive_manifest.json"
            write_json(output / submanifest, {**core, "bundle": label, "output_sha256": entries})
            entries = {**entries, submanifest: sha256_file(output / submanifest)}
            reserve = run.config["disk_reserve_mib"] * MIB
            required = reserve + sum((output / name).stat().st_size for name in entries)
            if min(shutil.disk_usage(p).free for p in (run.work, output)) < required:
                raise OSError(f"Insufficient reserved disk for {label} ZIP")
            archives[label] = checkpoints.make_archive(
                run.work, output, f"gate_d2_{label}.zip", entries
            )
        except (OSError, ValueError) as error:
            core["status"] = "PARTIAL" if status != "BLOCKED" else status
            archive_errors[label] = str(error)
    if archive_errors:
        core["archive_errors"] = archive_errors
    write_json(
        output / "manifest.json",
        {
            **core,
            "archives": archives,
            "output_sha256": checksums(output),
            "elapsed_seconds": round(perf_counter() - wall, 6),
            "coordinator_peak_rss_bytes": _peak_rss_bytes(),
            "finished_at_utc": datetime.now(UTC).isoformat(),
        },
    )
    print(f"Gate D2 {core['status']} {output}", flush=True)
