"""Serial Gate D1 runs, checksum-verified checkpoints, and offline evidence."""

import argparse
import os
import re
import shutil
import subprocess
from collections import Counter
from datetime import UTC, datetime
from hashlib import file_digest
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from seminar_eda.audit import _environment, _git_state, _peak_rss_bytes
from seminar_eda.checkpoint import sha256_file, write_json
from seminar_eda.config import SessionPaths, parse_registry
from seminar_eda.gate_b.acquire import input_specs
from seminar_eda.gate_c.report import _csv
from seminar_eda.gate_c.workflow import (
    _memory_limit,
    checksums,
    digest_object,
    json_data,
    verify_files,
    verify_input,
)

from .engines import APX_COMMIT, RF_COMMIT, build_engine, run_case
from .report import CASE_COLUMNS, QUERY_COLUMNS, generate
from .workload import DELETION, INSERTION, LABELS, UPDATE_COUNT, inspect_archive

ROOT = Path(__file__).resolve().parents[3]
DATASET = "netflow_newsp"
MIB = 2**20


def load_config(path: Path) -> dict:
    config = json_data(path)
    ranges = {
        "schema_version": (1, 1),
        "queries_per_label": (1, 30),
        "selection_seed": (0, 2**32 - 1),
        "bin_updates": (1, UPDATE_COUNT),
        "timeout_seconds": (1, 3600),
        "ram_limit_mib": (512, 16384),
        "disk_reserve_mib": (128, 16384),
        "max_case_file_mib": (8, 128),
        "deletion_queries_per_label": (0, 10),
    }
    if config.keys() != ranges.keys():
        raise ValueError("Unexpected/missing Gate D1 config fields")
    for field, (low, high) in ranges.items():
        if type(config[field]) is not int or not low <= config[field] <= high:
            raise ValueError(f"{field} must be an integer in [{low}, {high}]")
    if config["deletion_queries_per_label"] > config["queries_per_label"]:
        raise ValueError("Cannot request more deletion queries than locked queries per label")
    return config


def source_digest() -> str:
    files = [
        ROOT / "configs/datasets.json",
        ROOT / "configs/gate_d1.json",
        ROOT / "pyproject.toml",
        ROOT / "uv.lock",
        ROOT / "notebooks/Gate_D1_Master.ipynb",
        ROOT / "scripts/run_gate_d1.py",
        *sorted((ROOT / "src/seminar_eda").rglob("*.py")),
    ]
    return digest_object({p.relative_to(ROOT).as_posix(): sha256_file(p) for p in files})


def _publish(path: Path, target: Path, digest: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.partial")
    with path.open("rb") as source, temporary.open("xb") as output:
        shutil.copyfileobj(source, output)
    if sha256_file(temporary) != digest or target.exists():
        raise ValueError(f"Publication checksum mismatch or existing file: {target.name}")
    temporary.rename(target)


def _publish_tree(source: Path, target: Path, files: dict[str, str]) -> None:
    verify_files(source, files)
    for name, digest in files.items():
        _publish(source / name, target / name, digest)


def resume_case(prior: Path, key: str, identity: dict) -> dict | None:
    marker = prior / "checkpoints" / f"{key}.json"
    try:
        checkpoint = json_data(marker)
        artifacts = checkpoint["output_sha256"]
        if (
            marker.is_symlink()
            or checkpoint["run_id"] != prior.name
            or checkpoint["case_id"] != key
            or checkpoint["identity"] != identity
            or checkpoint["status"] != "SUCCESS"
            or not artifacts
            or f"cases/{key}/result.json" not in artifacts
            or not all(name.startswith(f"cases/{key}/") for name in artifacts)
        ):
            return None
        verify_files(prior, artifacts)
        result = json_data(prior / f"cases/{key}/result.json")
        return checkpoint if result["status"] == "SUCCESS" else None
    except (KeyError, TypeError, AttributeError, ValueError, OSError):
        return None


def _case_plan(queries: list[dict], deletion_limit: int) -> list[tuple[str, int, dict]]:
    deletion = [
        q["query_id"]
        for label in LABELS
        for q in sorted(
            (r for r in queries if r["edge_label"] == label),
            key=lambda r: (r["k_max"] < 1, r["selection_index"]),
        )[:deletion_limit]
    ]
    return [
        (stream, k, query)
        for stream, k in product((INSERTION, DELETION), (0, 1))
        for query in queries
        if stream == INSERTION or query["query_id"] in deletion
    ]


def _cases(
    work: Path,
    local: Path,
    run: Path,
    workload: dict,
    identity: dict,
    limits: dict,
    engines: dict,
    resume: Path | None,
    log,
) -> list[dict]:
    rows = []
    for stream, k, query in _case_plan(workload["queries"], limits["deletion_queries_per_label"]):
        key = f"{Path(stream).stem}-k{k}-q{query['selection_index']:02}"
        relative = Path("cases") / key
        case = local / relative
        case.mkdir(parents=True)
        engine = "rapidflow" if k == 0 else "e2"
        binary, build = engines[engine]
        stream_meta = workload["streams"].get(stream, {})
        g0 = workload["g0"]
        case_identity = {
            **identity,
            "engine": engine,
            "engine_source_commit": build["source_commit"],
            "binary_sha256": build.get("binary_sha256"),
            "compiler": build.get("compiler"),
            "query_sha256": query["member_sha256"],
            "stream_sha256": stream_meta.get("sha256"),
            "query_id": query["query_id"],
            "stream": stream,
            "k": k,
            "expected_updates": UPDATE_COUNT,
            "g0_sha256": g0.get("sha256"),
            "ram_limit_bytes": limits["ram_limit_bytes"],
        }
        reused = resume_case(resume, key, case_identity) if resume and binary else None
        if reused:
            files = reused["output_sha256"]
            _publish_tree(resume, local, files)
            result = json_data(case / "result.json")
        else:
            counts = []
            if k > query["k_max"]:
                result = {
                    "status": "NOT_APPLICABLE",
                    "reason": "Requires 0 <= k < edge connectivity",
                }
            elif g0.get("status") != "SUCCESS" or stream_meta.get("status") != "SUCCESS":
                result = {
                    "status": "BLOCKED",
                    "reason": "Full G0 and original stream replay required",
                }
            elif binary is None:
                result = {"status": "BLOCKED", "reason": build["reason"]}
            else:
                result, counts = run_case(binary, k, query, stream, work, case, workload, limits)
            write_json(case / "result.json", result)
            if counts:
                _csv(case / "per_update_events.csv", counts)
            files = {str(relative / name): digest for name, digest in checksums(case).items()}
        _publish_tree(local, run, files)
        checkpoint = {
            "status": result["status"],
            "run_id": run.name,
            "case_id": key,
            "reused_from_run": resume.name if reused else None,
            "identity": case_identity,
            "output_sha256": files,
        }
        marker = local / "checkpoints" / f"{key}.json"
        marker.parent.mkdir(exist_ok=True)
        write_json(marker, checkpoint)
        _publish(marker, run / "checkpoints" / marker.name, sha256_file(marker))
        row = {
            **query,
            **result,
            "k": k,
            "stream": stream,
            "engine": engine,
            "expected_updates": UPDATE_COUNT,
            "engine_source_commit": build["source_commit"],
            "engine_binary_sha256": build.get("binary_sha256"),
            "case_evidence": relative.as_posix(),
            "reused_from_run": checkpoint["reused_from_run"],
        }
        rows.append({column: row.get(column) for column in CASE_COLUMNS})
        log(f"{key} {result['status']} {result.get('reason', '')}".rstrip())
    return rows


def _zip_evidence(local: Path, run: Path, names: dict[str, str]) -> Path:
    archive = local / "gate_d1_evidence.zip"
    required = sum((local / name).stat().st_size for name in names) + MIB
    if shutil.disk_usage(local).free < required:
        raise OSError("Insufficient scratch disk to package evidence")
    with ZipFile(archive, "x", ZIP_DEFLATED) as bundle:
        for name in sorted(names):
            bundle.write(local / name, name)
    with ZipFile(archive) as bundle:
        if set(bundle.namelist()) != names.keys():
            raise ValueError("Evidence ZIP member list mismatch")
        for name, expected in names.items():
            with bundle.open(name) as stream:
                if file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(f"Evidence ZIP member checksum mismatch: {name}")
    digest = sha256_file(archive)
    _publish(archive, run / archive.name, digest)
    sidecar = archive.with_suffix(".zip.sha256")
    sidecar.write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    _publish(sidecar, run / sidecar.name, sha256_file(sidecar))
    return run / archive.name


def _stage_status(rows: list[dict], stream: str, k: int) -> dict:
    relevant = [row["status"] for row in rows if row["stream"] == stream and row["k"] == k]
    counts = dict(Counter(relevant))
    executable = [status for status in relevant if status != "NOT_APPLICABLE"]
    if not relevant:
        status = "BLOCKED"
    elif not executable:
        status = "NOT_APPLICABLE"
    elif all(result == "SUCCESS" for result in executable):
        status = "SUCCESS"
    elif all(result == "BLOCKED" for result in executable):
        status = "BLOCKED"
    else:
        status = "PARTIAL"
    return {
        "status": status,
        "cases": counts,
        "reason": ", ".join(f"{count} {key}" for key, count in sorted(counts.items()))
        or "No locked Q available",
    }


def run_gate(args: argparse.Namespace) -> Path:
    config = load_config(args.config)
    roots = SessionPaths(
        args.data_root.resolve(), args.work_root.resolve(), args.output_root.resolve()
    )
    if (
        roots.work.is_relative_to(roots.data)
        or roots.output.is_relative_to(roots.data)
        or roots.data.is_relative_to(roots.output)
        or roots.work == roots.output
    ):
        raise ValueError("Use a separate raw root, scratch root and output destination")
    roots.output.mkdir(parents=True, exist_ok=True)
    environment = _environment(roots)
    limits = {**config, "ram_limit_bytes": _memory_limit(environment, config)}
    source = next(
        s
        for s in parse_registry((ROOT / "configs/datasets.json").read_bytes())
        if s["id"] == DATASET
    )
    (spec,) = input_specs(source)
    started = perf_counter()
    now = datetime.now(UTC)
    run = roots.output / f"{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:12]}"
    run.mkdir()
    with TemporaryDirectory(prefix=f"{run.name}-", dir=roots.work) as temporary:
        work = Path(temporary)
        local = work / "evidence"
        logs = local / "logs"
        logs.mkdir(parents=True)
        if args.preflight_log:
            shutil.copyfile(args.preflight_log, logs / "preflight.log")
        execution = run / "execution.log"

        def log(message: str) -> None:
            line = f"{datetime.now(UTC).isoformat()} {message}"
            print(line, flush=True)
            with execution.open("a", encoding="utf-8") as out:
                out.write(line + "\n")

        log(f"D1 run {run.name}, inspect_only={args.inspect_only}")
        git = _git_state(ROOT)
        if args.expected_commit and (git["commit"] != args.expected_commit or git["dirty"]):
            raise ValueError("EDA source is not a clean checkout of the requested commit")
        source_sha = source_digest()
        identity = {
            "distribution_sha256": source_sha,
            "git_commit": git["commit"],
            "source_zip_sha256": args.source_archive_sha256,
            "config_sha256": digest_object(config),
            "selection_seed": config["selection_seed"],
        }
        write_json(local / "environment.json", environment)
        write_json(local / "config.json", config)
        _publish_tree(local, run, checksums(local))
        workload = {"queries": [], "selection": {}, "streams": {}, "g0": {}}
        data_profile = {
            "filename": spec["name"],
            "uri": spec["url"],
            "expected_sha256": spec["sha256"],
            "version": source["version"],
            "license": source["license"],
            "terms_status": source["gate_b"].get("b1_terms_status"),
        }
        raw = roots.data / DATASET / spec["name"]
        try:
            if not raw.is_file():
                raise FileNotFoundError(f"Missing authorized archive {DATASET}/{spec['name']}")
            data_profile.update(verify_input(raw, spec))
            workload = inspect_archive(raw, work, config, source["gate_b"]["max_expanded_bytes"])
            insertion = workload["streams"].get(INSERTION, {})
            quality = workload["g0"].get("status") == insertion.get("status") == "SUCCESS" and bool(
                workload["queries"]
            )
            inspection = {
                "status": "SUCCESS" if quality else "PARTIAL",
                "reason": (
                    f"Original complete G0 and {insertion['records']:,} insertion records validated"
                    if quality
                    else "Review workload inspection and stream replay details"
                ),
            }
        except (ValueError, OSError, BadZipFile, MemoryError) as error:
            inspection = {
                "status": "BLOCKED" if not raw.is_file() else "FAILED",
                "reason": str(error),
            }
        log(f"D1.1 {inspection['status']} {inspection['reason']}")
        coverage = workload.pop("coverage", [])
        query_lock = {
            "schema_version": 1,
            "archive_sha256": data_profile.get("sha256"),
            **workload["selection"],
            "queries": workload["queries"],
        }
        write_json(local / "query_lock.json", query_lock)
        _csv(local / "query_selection.csv", workload["queries"], QUERY_COLUMNS)
        for name in ("query_lock.json", "query_selection.csv"):
            _publish(local / name, run / name, sha256_file(local / name))
        identity.update(
            archive_sha256=data_profile.get("sha256"),
            query_lock_sha256=sha256_file(local / "query_lock.json"),
        )
        queries = workload["queries"]
        log(f"Locked {len(queries)} queries · SHA-256 {identity['query_lock_sha256']}")
        engines = {}
        rf_source = args.rf_source
        plan = _case_plan(queries, config["deletion_queries_per_label"])
        for k, engine, commit, checkout in (
            (0, "rapidflow", RF_COMMIT, args.rf_source),
            (1, "e2", APX_COMMIT, args.apx_source),
        ):
            reason = None
            if args.inspect_only:
                reason = "Inspection-only run; matching workload is planned for Colab CPU"
            elif workload["g0"].get("status") != "SUCCESS" or not any(
                ck == k
                and k <= q["k_max"]
                and workload["streams"].get(stream, {}).get("status") == "SUCCESS"
                for stream, ck, q in plan
            ):
                reason = "No complete, validated eligible workloads"
            if reason is None:
                try:
                    log(f"Building {engine} at {commit}")
                    engines[engine] = build_engine(
                        engine,
                        work,
                        logs,
                        checkout,
                        rf_source,
                        limits["ram_limit_bytes"],
                        config["max_case_file_mib"] * MIB,
                    )
                    if k == 0 and rf_source is None:
                        rf_source = work / "rapidflow-source"
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    reason = str(error)
            if reason is not None:
                engines[engine] = (
                    None,
                    {"status": "BLOCKED", "source_commit": commit, "reason": reason},
                )
                log(f"{engine} BLOCKED {reason}")
            _publish_tree(
                local,
                run,
                {
                    f"logs/{path.name}": sha256_file(path)
                    for path in sorted(logs.glob(f"{engine}-build-*.log"))
                },
            )

        rows = _cases(work, local, run, workload, identity, limits, engines, args.resume, log)
        stages = {
            "D1.1 workload inspection": inspection,
            "D1.2 RapidFlow k=0": _stage_status(rows, INSERTION, 0),
            "D1.3 E2 k=1": _stage_status(rows, INSERTION, 1),
            "D1.3 đối chiếu E1/oracle trên NetFlow": {
                "status": "BLOCKED",
                "reason": "E1 integration unavailable; independent D-R oracle limited to small fixtures",
            },
        }
        for k in (0, 1):
            stages[f"D1.4 Ndeletion50 k={k}"] = (
                _stage_status(rows, DELETION, k)
                if config["deletion_queries_per_label"]
                else {"status": "SKIPPED", "reason": "Optional deletion workload disabled"}
            )
        generate(local, {**workload, "coverage": coverage}, rows, identity, stages)
        log("Reports generated; verifying run files and evidence ZIP")
        shutil.copyfile(execution, local / execution.name)
        names = checksums(local)
        _publish_tree(
            local, run, {name: value for name, value in names.items() if not (run / name).exists()}
        )
        verify_files(run, names)
        primary = [value["status"] for value in stages.values() if value["status"] != "SKIPPED"]
        manifest = {
            "schema_version": 1,
            "dataset": DATASET,
            "run_id": run.name,
            "started_utc": now.isoformat(),
            "status": "SUCCESS" if set(primary) == {"SUCCESS"} else "PARTIAL",
            "identity": identity,
            "git": git,
            "input": data_profile,
            "workload": workload,
            "config": config,
            "limits": limits,
            "stages": stages,
            "execution_mode": "inspection_only" if args.inspect_only else "matching",
            "engines": {name: info for name, (_, info) in engines.items()},
            "environment_path": "environment.json",
            "execution_log": "execution.log",
            "elapsed_seconds": round(perf_counter() - started, 6),
            "runner_peak_rss_bytes": _peak_rss_bytes(),
            "resume_from": args.resume.name if args.resume else None,
            "output_sha256": names,
            "units": {
                "elapsed_seconds": "wall-clock seconds including process setup",
                "peak_rss_kib": "Linux wait4 ru_maxrss, KiB",
                "updates": "1-indexed source records",
            },
        }
        marker = local / "manifest.json"
        write_json(marker, manifest)
        try:
            archive = _zip_evidence(local, run, {**names, marker.name: sha256_file(marker)})
        except (OSError, ValueError, BadZipFile) as error:
            manifest["status"] = "PARTIAL"
            manifest["packaging_error"] = str(error)
            failure_marker = work / marker.name
            write_json(failure_marker, manifest)
            _publish(failure_marker, run / marker.name, sha256_file(failure_marker))
            raise
        _publish(marker, run / marker.name, sha256_file(marker))
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-root", type=Path, default=Path(os.getenv("DATA_ROOT", ROOT / "data/raw"))
    )
    parser.add_argument(
        "--work-root", type=Path, default=Path(os.getenv("WORK_ROOT", "/tmp/seminar-gate-d1"))
    )
    parser.add_argument(
        "--output-root", type=Path, default=Path(os.getenv("OUTPUT_ROOT", ROOT / "results/gate-d1"))
    )
    parser.add_argument("--config", type=Path, default=ROOT / "configs/gate_d1.json")
    parser.add_argument("--rf-source", type=Path)
    parser.add_argument("--apx-source", type=Path)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--preflight-log", type=Path)
    parser.add_argument(
        "--inspect-only",
        action="store_true",
        help="Inspect raw NewSP without launching native engines",
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--expected-commit")
    source.add_argument("--source-archive-sha256")
    args = parser.parse_args()
    if args.source_archive_sha256 and not re.fullmatch(r"[0-9a-f]{64}", args.source_archive_sha256):
        parser.error("--source-archive-sha256 requires a lowercase SHA-256 digest")
    for name in ("rf_source", "apx_source", "resume"):
        path = getattr(args, name)
        if path is not None:
            setattr(args, name, path.resolve())
    archive = run_gate(args)
    print(f"Gate D1 evidence · {archive}", flush=True)


if __name__ == "__main__":
    main()
