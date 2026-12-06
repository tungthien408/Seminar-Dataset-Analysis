"""Serial Gate C orchestration, verified publication, and checkpoint reuse."""

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from seminar_eda.audit import _environment, _git_state, _peak_rss_bytes
from seminar_eda.checkpoint import sha256_file, write_json
from seminar_eda.config import SessionPaths, parse_registry
from seminar_eda.gate_b.acquire import input_specs

from .suitability import DATASETS, NETFLOW, PROCESSED, SNAP, SNB

ROOT = Path(__file__).resolve().parents[3]
REUSABLE = {"SUCCESS", "NOT_REQUIRED"}
STATUSES = REUSABLE | {"PARTIAL", "BLOCKED", "FAILED", "SKIPPED"}
DATA_DIR = {
    SNAP: "datasets/livejournal_snap",
    PROCESSED: "datasets/livejournal_processed",
    SNB: "datasets/snb",
    NETFLOW: "datasets/netflow",
}
MIB = 1024**2


def json_data(path: Path) -> dict:
    return json.loads(path.read_bytes())


def digest_object(value: dict) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def checksums(directory: Path) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): sha256_file(path)
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def verify_files(root: Path, expected: dict[str, str]) -> None:
    for name, digest in expected.items():
        relative = Path(name)
        path = root / relative
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or not path.resolve().is_relative_to(root.resolve())
            or path.is_symlink()
            or not path.is_file()
            or sha256_file(path) != digest
        ):
            raise ValueError(f"Output checksum mismatch or unsafe path: {name}")


def resume_checkpoint(prior: Path, key: str, identity: dict) -> dict | None:
    try:
        checkpoint = prior / "checkpoints" / f"{key}.json"
        state = json_data(checkpoint)
        if (
            checkpoint.is_symlink()
            or state["status"] not in REUSABLE
            or state["identity"] != identity
            or state["task"] != key
            or state["run_id"] != prior.name
            or not state["output_sha256"]
        ):
            return None
        verify_files(prior, state["output_sha256"])
        return state
    except (ValueError, OSError, KeyError, TypeError, AttributeError):
        return None


def verify_input(path: Path, spec: dict) -> dict:
    expected = spec["sha256"]
    size = path.stat().st_size
    actual = sha256_file(path)
    if size != spec["compressed_bytes"] or not expected or actual != expected:
        raise ValueError(f"Input checksum or byte size mismatch: {path.name}")
    return {"filename": path.name, "bytes": size, "sha256": actual, "uri": spec["url"]}


def load_config(path: Path) -> dict:
    config = json_data(path)
    ranges = {
        "schema_version": (1, 1),
        "timeout_seconds": (10, 3600),
        "ram_limit_mib": (512, 16384),
        "disk_reserve_mib": (128, 16384),
        "max_graph_edges": (1, 50_000_000),
        "max_graph_vertices": (1, 10_000_000),
        "max_updates_per_file": (1, 500_000),
        "max_query_vertices": (2, 256),
        "pilot_query_limit": (1, 6),
        "pilot_update_prefix": (1, 10_000),
        "graph_prefix_lines": (1, 50_000_000),
    }
    if config.keys() != ranges.keys() | {"copy_raw_to_work"}:
        raise ValueError("Gate C config fields differ from the documented schema")
    for key, (minimum, maximum) in ranges.items():
        value = config[key]
        if key == "graph_prefix_lines" and value is None:
            continue
        if type(value) is not int or not minimum <= value <= maximum:
            raise ValueError(f"{key} must be an integer in [{minimum}, {maximum}]")
    if type(config["copy_raw_to_work"]) is not bool:
        raise ValueError("copy_raw_to_work must be boolean")
    return config


def _stage_payload(request: dict, output: Path) -> tuple[str, str, dict]:
    dataset, stage = request["key"].split(".")
    sources = request["sources"]
    source = sources.get(dataset, {})
    config = request["config"]
    run = Path(request["run"])
    work = Path(request["work"])
    inputs = [Path(path) for path in request["files"]]
    status, reason = "SUCCESS", "Analytical scope processed"
    if stage == "C1":
        for asset in sorted((ROOT / "docs/gate_c_literature").iterdir()):
            if asset.is_file():
                shutil.copyfile(asset, output / asset.name)
        evidence = json_data(output / "literature_evidence.json")
        for row in evidence["claims"]:
            if not {"source", "location", "status", "value", "scope", "confidence"} <= row.keys():
                raise ValueError("Incomplete literature evidence")
        details = {
            "verified_claims": sum(row["status"] == "VERIFIED" for row in evidence["claims"]),
            "claims": len(evidence["claims"]),
        }
    elif dataset == NETFLOW and stage in {"C2", "C3", "C4"}:
        from .netflow import inspect

        details = inspect(inputs[0], stage, config, source["gate_b"]["max_expanded_bytes"])
        if stage == "C3":
            expected = source["gate_b"]["member_sha256"]
            actual = {name: row["member_sha256"] for name, row in details["streams"].items()}
            actual["Ndata.graph"] = details["g0_member_sha256"]
            if any(actual.get(name) != value for name, value in expected.items()):
                raise ValueError("NetFlow member SHA-256 differs from the pinned Gate B manifest")
            replay_ok = not details["missing_streams"] and all(
                s["replay_status"] == "success" and s["scope"] == "complete_file"
                for s in details["streams"].values()
            )
            details["data_quality"] = "PASS_IN_SCOPE" if replay_ok else "ISSUES_OR_LIMITED_SCOPE"
            if not replay_ok:
                status, reason = (
                    "PARTIAL",
                    "At least one source stream has incomplete or invalid replay",
                )
    elif dataset == SNAP and stage == "C2":
        from .graph import snap_profile

        details = snap_profile(inputs[0], config)
    elif dataset == SNB and stage in {"C2", "C3"}:
        from .snb import snapshot_profile, stream_profile

        maximum = source["gate_b"]["max_expanded_bytes"]
        roles = {spec["role"]: path for spec, path in zip(input_specs(source), inputs, strict=True)}
        snapshot = roles["initial_graph"]
        details = (
            snapshot_profile(snapshot, maximum, config)
            if stage == "C2"
            else stream_profile(snapshot, roles["update_stream"], maximum)
        )
    elif stage == "C5-RF":
        from .pilot import run_pilot

        rf_source = Path(request["rf_source"]) if request["rf_source"] else None
        files = [
            json_data(run / DATA_DIR[NETFLOW] / f"{item}.json")["details"]
            for item in ("C2", "C3", "C4")
        ]
        details = run_pilot(inputs[0], *files, config, work, output, rf_source)
        status, reason = details["status"], details["reason"]
    elif stage == "C5":
        from .suitability import compatibility

        details = compatibility(request["states"])
        status, reason = "PARTIAL", "E1/E2 end-to-end pilot and event parity are blocked"
    elif stage == "C6":
        from .report import generate

        details = generate(output, run, request["states"], request["identity"])
    else:
        raise ValueError(f"Unexpected worker stage: {stage}")
    if stage == "C2" and source.get("source_reported_graph"):
        details["registry_source_reported"] = source["source_reported_graph"]
    if stage == "C2" and details.get("scope") == "ordered_prefix":
        status, reason = "PARTIAL", "Ordered QC prefix, no whole-graph inference"
    return status, reason, details


def worker(path: Path) -> None:
    import resource

    request = json_data(path)
    output = Path(request["output"])
    started = perf_counter()
    try:
        cap = request["address_space_bytes"]
        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
        status, reason, details = _stage_payload(request, output)
    except Exception as error:
        status, reason, details = "FAILED", f"{type(error).__name__}: {error}", {}
    write_json(
        output / "receipt.json",
        {
            "status": status,
            "reason": reason,
            "details": details,
            "data_quality": details.get("data_quality", "NOT_EVALUATED"),
            "resources": {
                "elapsed_seconds": perf_counter() - started,
                "peak_rss_bytes": _peak_rss_bytes(),
                "address_space_limit_bytes": request["address_space_bytes"],
            },
        },
    )


def _child(request: dict, temp: Path, log: Path, timeout: int) -> dict:
    request_path = temp / "request.json"
    write_json(request_path, request)
    with log.open("wb") as captured:
        with subprocess.Popen(
            [sys.executable, "-m", "seminar_eda.gate_c.workflow", "--worker", str(request_path)],
            cwd=ROOT,
            stdout=captured,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env={
                **os.environ,
                "PYTHONPATH": str(ROOT / "src"),
                "MPLBACKEND": "Agg",
                "MPLCONFIGDIR": str(temp / "mpl"),
                "OPENBLAS_NUM_THREADS": "1",
                "OMP_NUM_THREADS": "1",
                "MKL_NUM_THREADS": "1",
            },
        ) as process:
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                raise TimeoutError(f"Stage exceeded {timeout} seconds") from None
        if process.returncode:
            raise RuntimeError(f"Worker exit code {process.returncode}; see stage log")
    return json_data(Path(request["output"]) / "receipt.json")


def _distribution_sha() -> str:
    files = {
        path.relative_to(ROOT).as_posix(): sha256_file(path)
        for directory in (
            "src/seminar_eda",
            "configs",
            "docs/gate_c_literature",
            "scripts",
            "tests",
        )
        for path in (ROOT / directory).rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }
    for name in ("pyproject.toml", "notebooks/Gate_C_Master.ipynb"):
        if (ROOT / name).is_file():
            files[name] = sha256_file(ROOT / name)
    return digest_object(files)


def _plan() -> list[tuple[str, list[str], str, bool]]:
    plan = [("all.C1", [], "literature_review", True)]
    for dataset in DATASETS:
        directory = DATA_DIR[dataset]
        required = dataset != PROCESSED
        init = f"{dataset}.INPUT"
        plan.append((init, [], directory, required))
        for stage in ("C2", "C3", "C4"):
            plan.append((f"{dataset}.{stage}", [init], directory, required))
    netflow_dependencies = [f"{NETFLOW}.{stage}" for stage in ("INPUT", "C2", "C3", "C4")]
    plan.extend(
        [
            (f"{NETFLOW}.C5-RF", netflow_dependencies, "compatibility/rapidflow_pilot", True),
            ("all.C5", [], "compatibility", True),
            ("all.C6", [], ".", True),
        ]
    )
    return plan


def _status(status: str, reason: str, details: dict | None = None) -> dict:
    return {
        "status": status,
        "reason": reason,
        "details": details or {},
        "data_quality": "NOT_EVALUATED",
        "resources": {},
    }


def _input(
    source: dict,
    dataset: str,
    roots: SessionPaths,
    config: dict,
    temporary: Path,
) -> tuple[dict, list[Path]]:
    specs = input_specs(source) if source["gate_b"]["adapter"] else []
    if not specs:
        return _status("BLOCKED", source["gate_b"]["blocker"]), []
    files = [roots.data / dataset / spec["name"] for spec in specs]
    if any(not path.is_file() for path in files):
        return _status(
            "BLOCKED",
            "Missing authorized raw archive: "
            + ", ".join(path.name for path in files if not path.is_file()),
        ), []
    evidence = [verify_input(path, spec) for path, spec in zip(files, specs, strict=True)]
    if config["copy_raw_to_work"]:
        needed = sum(row["bytes"] for row in evidence) + config["disk_reserve_mib"] * MIB
        if shutil.disk_usage(temporary).free < needed:
            raise OSError("Insufficient disk for verified raw staging")
        copied = []
        for path, spec in zip(files, specs, strict=True):
            local = temporary / path.name
            shutil.copyfile(path, local)
            verify_input(local, spec)
            copied.append(local)
        files = copied
    return _status(
        "SUCCESS",
        "Archive SHA-256 and bytes match the pinned registry",
        {
            "inputs": evidence,
            "source_version": source["version"],
            "license": source["license"],
            "terms_status": source["gate_b"].get("b1_terms_status"),
            "staged_locally": config["copy_raw_to_work"],
        },
    ), files


def _unavailable(dataset: str, stage: str) -> dict | None:
    if dataset == SNAP and stage in ("C3", "C4"):
        return _status("NOT_REQUIRED", "Native SNAP archive supplies no stream or graph query set")
    if dataset == SNB and stage == "C4":
        return _status(
            "NOT_REQUIRED",
            "SNB Interactive database operations require an approved graph Q contract",
        )
    return None


def _memory_limit(environment: dict, config: dict) -> int:
    memory = environment["ram_bytes"]
    available = memory.get("host_available", 0)
    limit = memory.get("cgroup_v2_limit", 0)
    current = Path("/sys/fs/cgroup/memory.current")
    if limit and current.is_file():
        available = min(available, max(0, limit - int(current.read_text())))
    return min(config["ram_limit_mib"] * MIB, max(0, available - 256 * MIB))


def _archive_run(run: Path, names: dict[str, str]) -> Path:
    verify_files(run, names)
    temporary = run / ".evidence.zip.partial"
    archive_path = run / "gate_c_evidence.zip"
    with ZipFile(temporary, "x", ZIP_DEFLATED) as archive:
        for name in sorted(names):
            archive.write(run / name, name)
    with ZipFile(temporary) as archive:
        if set(archive.namelist()) != set(names):
            raise ValueError("Evidence ZIP member list mismatch")
        for name, expected in names.items():
            with archive.open(name) as stream:
                if sha256(stream.read()).hexdigest() != expected:
                    raise ValueError(f"Evidence ZIP checksum mismatch: {name}")
    temporary.rename(archive_path)
    (run / "gate_c_evidence.zip.sha256").write_text(
        f"{sha256_file(archive_path)}  {archive_path.name}\n", encoding="ascii"
    )
    return archive_path


def run_gate(
    paths: SessionPaths,
    config: dict,
    *,
    resume: Path | None = None,
    rf_source: Path | None = None,
    preflight_log: Path | None = None,
    source_archive_sha256: str | None = None,
) -> Path:
    data, work, output_root = (path.resolve() for path in (paths.data, paths.work, paths.output))
    if work == output_root:
        raise ValueError("Use distinct WORK_ROOT and OUTPUT_ROOT")
    if any(p.is_relative_to(data) or data.is_relative_to(p) for p in (work, output_root)):
        raise ValueError("Raw input must be outside writable run and work trees")
    if resume is not None and not resume.is_dir():
        raise ValueError("Resume path must be an existing Gate C run directory")
    now = datetime.now(UTC)
    run_id = f"{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:12]}"
    run = output_root / run_id
    scratch = work / run_id
    run.mkdir(parents=True, exist_ok=False)
    scratch.mkdir(parents=True, exist_ok=False)
    (run / "checkpoints").mkdir()
    (run / "logs").mkdir()
    log = run / "execution.log"
    paths = SessionPaths(data, work, output_root)
    environment = _environment(paths)
    write_json(run / "environment.json", environment)
    write_json(run / "configuration.json", config)
    if preflight_log:
        shutil.copyfile(preflight_log, run / "logs/preflight.log")
    registry = ROOT / "configs/datasets.json"
    sources = {row["id"]: row for row in parse_registry(registry.read_bytes())}
    identity = {
        "configuration_sha256": digest_object(config),
        "source_sha256": _distribution_sha(),
        "source_commit": _git_state(ROOT),
        "source_archive_sha256": source_archive_sha256,
        "lock_sha256": sha256_file(ROOT / "uv.lock"),
        "registry_sha256": sha256_file(registry),
        "runtime": {
            "python": environment["python"],
            "platform": environment["platform"],
            "packages": {
                k: environment["packages"].get(k) for k in ("numpy", "matplotlib", "zstandard")
            },
        },
    }
    states = {}
    files = {}
    for key, dependencies, dest, required in _plan():
        dataset, stage = key.split(".")
        print(f"[{stage}] {dataset} …", flush=True)
        temporary = scratch / key
        temporary.mkdir()
        staged = temporary / "output"
        staged.mkdir()
        trace = {
            **identity,
            "inputs": states.get(f"{dataset}.INPUT", {}).get("details", {}).get("inputs", []),
            "dependencies": {
                d: {"status": states[d]["status"], "output_sha256": states[d]["output_sha256"]}
                for d in dependencies
            },
        }
        # Cross-dataset synthesis and resource measurements are regenerated for each run.
        cached = (
            resume_checkpoint(resume, key, trace)
            if (
                resume
                and stage in ("C1", "C2", "C3", "C4")
                and all(states[d]["status"] == "SUCCESS" for d in dependencies)
            )
            else None
        )
        stage_log = run / "logs" / f"{key}.log"
        started = perf_counter()
        try:
            if stage == "INPUT":
                state, files[dataset] = _input(sources[dataset], dataset, paths, config, temporary)
                trace["inputs"] = state["details"].get("inputs", [])
            elif any(states[d]["status"] not in ("SUCCESS", "PARTIAL") for d in dependencies):
                state = _status(
                    "BLOCKED",
                    "Dependency unavailable: "
                    + ", ".join(
                        f"{d} ({states[d]['status']})"
                        for d in dependencies
                        if states[d]["status"] not in ("SUCCESS", "PARTIAL")
                    ),
                )
            elif cached:
                state = {
                    k: cached[k]
                    for k in ("status", "reason", "details", "data_quality", "resources")
                }
                state["reused_from_run"] = cached["run_id"]
            elif unavailable := _unavailable(dataset, stage):
                state = unavailable
            else:
                room = _memory_limit(_environment(paths), config)
                if (
                    room < 384 * MIB
                    or shutil.disk_usage(temporary).free < config["disk_reserve_mib"] * MIB
                ):
                    state = _status(
                        "BLOCKED", "Runtime RAM or scratch disk below configured reserve"
                    )
                else:
                    if stage in ("C5", "C6"):
                        trace["dependencies"] = {
                            k: {"status": s["status"], "output_sha256": s["output_sha256"]}
                            for k, s in states.items()
                        }
                        trace["inputs"] = [
                            item
                            for d in DATASETS
                            for item in states[f"{d}.INPUT"]["details"].get("inputs", [])
                        ]
                    request = {
                        "key": key,
                        "sources": sources,
                        "config": config,
                        "identity": identity,
                        "files": [str(p) for p in files.get(dataset, [])],
                        "work": str(temporary),
                        "output": str(staged),
                        "run": str(run),
                        "rf_source": str(rf_source) if rf_source else None,
                        "address_space_bytes": room,
                        "states": states if stage in ("C5", "C6") else {},
                    }
                    state = _child(request, temporary, stage_log, config["timeout_seconds"])
        except (ValueError, OSError, RuntimeError) as error:
            state = _status("FAILED", f"{type(error).__name__}: {error}")
        result_path = Path(dest) / f"{stage}.json"
        if cached:
            for name in cached["output_sha256"]:
                if name != result_path.as_posix():
                    target = run / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(resume / name, target)
            verify_files(
                run,
                {k: v for k, v in cached["output_sha256"].items() if k != result_path.as_posix()},
            )
        payload_files = {}
        for name, checksum in checksums(staged).items():
            if name == "receipt.json":
                continue
            target = run / dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise FileExistsError(f"Evidence path already published: {target.name}")
            shutil.copyfile(staged / name, target)
            payload_files[target.relative_to(run).as_posix()] = checksum
        if cached:
            payload_files.update(
                {k: v for k, v in cached["output_sha256"].items() if k != result_path.as_posix()}
            )
        state["resources"]["orchestration_elapsed_seconds"] = perf_counter() - started
        state.update(task=key, dataset_id=dataset, stage_id=stage, run_id=run_id, required=required)
        (run / dest).mkdir(parents=True, exist_ok=True)
        stable = {k: state[k] for k in ("status", "reason", "data_quality", "details")}
        write_json(run / result_path, stable)
        payload_files[result_path.as_posix()] = sha256_file(run / result_path)
        verify_files(run, payload_files)
        state.update(identity=trace, output_sha256=payload_files)
        write_json(run / "checkpoints" / f"{key}.json", state)
        # Large numerical intermediates and raw copies exist only below the private scratch run.
        if stage != "INPUT":
            shutil.rmtree(temporary)
        states[key] = state
        msg = f"{key} {state['status']}: {state['reason']}"
        print(msg, flush=True)
        with log.open("a", encoding="utf-8") as progress:
            progress.write(msg + "\n")
    shutil.rmtree(scratch)
    artifacts = checksums(run)
    complete = all(s["status"] in REUSABLE for s in states.values() if s["required"])
    manifest = {
        **identity,
        "run_id": run_id,
        "started_utc": now.isoformat(),
        "finished_utc": datetime.now(UTC).isoformat(),
        "status": "COMPLETE" if complete else "PARTIAL",
        "stages": {
            key: {k: state[k] for k in ("status", "required", "reason", "data_quality")}
            for key, state in states.items()
        },
        "outputs_sha256": artifacts,
        "raw_root": str(data),
        "work_root": str(work),
        "seeds_used": [],
        "resume_from": resume.name if resume else None,
        "execution_scope": "fixture/original inputs as pinned by registry; report describes per-stage scope",
    }
    write_json(run / "manifest.json", manifest)
    result = _archive_run(run, {**artifacts, "manifest.json": sha256_file(run / "manifest.json")})
    print(f"Gate C {manifest['status']} · {result}", flush=True)
    return run


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        worker(Path(sys.argv[2]))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in (
        "data-root",
        "work-root",
        "output-root",
        "config",
        "resume",
        "rf-source",
        "preflight-log",
    ):
        parser.add_argument(
            f"--{opt}", type=Path, required=opt in {"data-root", "work-root", "output-root"}
        )
    parser.add_argument("--expected-commit")
    parser.add_argument("--source-archive-sha256")
    args = parser.parse_args()
    if args.source_archive_sha256 and not re.fullmatch("[0-9a-f]{64}", args.source_archive_sha256):
        parser.error("Expected a SHA-256 for the verified source archive")
    if args.expected_commit:
        git = _git_state(ROOT)
        if not re.fullmatch("[0-9a-f]{40}", args.expected_commit) or git != {
            "commit": args.expected_commit,
            "dirty": False,
        }:
            parser.error("Expected a clean checkout of the exact configured commit")
    run_gate(
        SessionPaths(args.data_root, args.work_root, args.output_root),
        load_config(args.config or ROOT / "configs/gate_c.json"),
        resume=args.resume,
        rf_source=args.rf_source,
        preflight_log=args.preflight_log,
        source_archive_sha256=args.source_archive_sha256,
    )


if __name__ == "__main__":
    main()
