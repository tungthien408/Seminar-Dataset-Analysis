"""Run bounded validation with checked, non-overwriting metadata checkpoints."""

import csv
import json
import re
import shutil
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from seminar_eda.audit import _environment, _git_state, _peak_rss_bytes
from seminar_eda.checkpoint import sha256_file, write_json
from seminar_eda.config import SessionPaths, parse_registry
from seminar_eda.sources import SourceBlockedError

from .acquire import MIN_WORK_DISK_BYTES, acquire_inputs, input_specs, inspect_input

BASE_OUTPUTS = {"environment.json", "run.log", "summary.csv", "validation.json"}


def _source_report(source: dict, files: list[Path], limit: int) -> tuple[dict, list[dict]]:
    gate = source["gate_b"]
    adapter = gate["adapter"]
    if adapter == "snap":
        from .snap import inspect

        return inspect(files[0], limit, directed=gate["directed"])
    if adapter == "snb":
        from .snb import inspect

        return inspect(files[0], files[1], limit, gate["max_expanded_bytes"])
    if adapter == "newsp":
        from .newsp import inspect

        return inspect(files[0], limit, gate["max_expanded_bytes"], gate["member_sha256"])
    raise SourceBlockedError(gate["blocker"])


def run_validation(
    project: Path,
    paths: SessionPaths,
    source_id: str,
    *,
    row_limit: int | None = None,
    acquire: bool = False,
    rights_reference: str | None = None,
) -> Path:
    registry = (project / "configs/datasets.json").read_bytes()
    sources = {source["id"]: source for source in parse_registry(registry)}
    if source_id not in sources:
        raise ValueError(f"Unknown source: {source_id}")
    source = sources[source_id]
    gate = source["gate_b"]
    limit = gate["row_limit"] if row_limit is None else row_limit
    if type(limit) is not int or not 1 <= limit <= 100_000:
        raise ValueError("row_limit must be between 1 and 100000")
    now = datetime.now(UTC)
    run_id = f"{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:12]}"
    run = paths.output / source_id / run_id
    run.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    manifest = {
        "schema_version": 1,
        "gate": "B",
        "run_id": run_id,
        "source_id": source_id,
        "started_at_utc": now.isoformat(),
        "git": _git_state(project.resolve()),
        "code_sha256": {
            f"src/seminar_eda/gate_b/{path.name}": sha256_file(path)
            for path in sorted(Path(__file__).parent.glob("*.py"))
        },
        "registry_sha256": sha256(registry).hexdigest(),
        "lock_sha256": sha256_file(project / "uv.lock"),
        "source_version": source["version"],
        "license": source["license"],
        "terms_url": gate["terms_url"],
        "rights_reference": rights_reference,
        "method": f"Gate B bounded raw validation: {gate['adapter']}",
        "row_limit": limit,
        "seeds_used": [],
        "inputs": [],
    }
    report: dict = {"source_id": source_id, "status": "success", "reason": None}
    rows: list[dict] = []
    artifacts: tuple[str, ...] = ()
    log = run / "run.log"
    log.write_text("running: Gate B bounded raw validation\n", encoding="utf-8")
    try:
        write_json(run / "environment.json", _environment(paths))
        if shutil.disk_usage(run).free < MIN_WORK_DISK_BYTES:
            raise OSError("Insufficient disk for validation artifacts")
        if gate["adapter"] is None:
            raise SourceBlockedError(gate["blocker"])
        raw = paths.data / "raw" / source_id
        specs = input_specs(source)
        files = [raw / item["name"] for item in specs]
        if acquire:
            acquire_inputs(source, raw)
        if any(not path.exists() for path in files):
            missing = ", ".join(path.name for path in files if not path.exists())
            raise SourceBlockedError(
                f"Missing raw input: {missing}. {gate.get('blocker', 'Use --acquire for verified SF0.1.')}"
            )
        if not gate["download_allowed"] and not (rights_reference or "").strip():
            raise SourceBlockedError(gate["blocker"])
        for path, item in zip(files, specs, strict=True):
            manifest["inputs"].append(inspect_input(path, item))
        with log.open("a", encoding="utf-8") as output:
            output.write(f"verified SHA-256 for {len(files)} raw input(s)\n")
        report["details"], rows = _source_report(source, files, limit)
    except SourceBlockedError as error:
        report.update(status="blocked", reason=str(error))
    except Exception as error:
        report.update(status="failed", reason=f"{type(error).__name__}: {error}")
    if not (run / "environment.json").exists():
        write_json(run / "environment.json", {"status": "unavailable", "reason": report["reason"]})
    with (run / "summary.csv").open("x", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=["scope", "metric", "value", "unit", "status"])
        writer.writeheader()
        writer.writerows(rows)
    if report["status"] == "success" and gate["adapter"] == "snb":
        from .plotting import plot_snb_updates

        try:
            artifacts = plot_snb_updates(
                run / "summary.csv",
                {
                    "source_id": source_id,
                    "registry_sha256": manifest["registry_sha256"],
                    "git": manifest["git"],
                    "code_sha256": manifest["code_sha256"],
                    "source_input_sha256": {
                        item["filename"]: item["sha256"] for item in manifest["inputs"]
                    },
                    "seed": None,
                },
            )
        except Exception as error:
            report.update(status="failed", reason=f"Figure export: {type(error).__name__}: {error}")
    write_json(run / "validation.json", report)
    with log.open("a", encoding="utf-8") as output:
        output.write(f"{report['status']}: {report['reason'] or 'bounded checks finished'}\n")
    manifest.update(
        status=report["status"],
        reason=report["reason"],
        elapsed_seconds=perf_counter() - started,
        process_peak_rss_bytes=_peak_rss_bytes(),
        output_sha256={
            name: sha256_file(run / name) for name in sorted(BASE_OUTPUTS | set(artifacts))
        },
    )
    _verify_files(run, manifest["output_sha256"])
    write_json(run / "manifest.json", manifest)
    return run


def _verify_files(run: Path, checksums: dict[str, str]) -> None:
    if not BASE_OUTPUTS <= checksums.keys() or any(
        re.fullmatch(r"[A-Za-z0-9_]+\.[A-Za-z0-9_.]+", name) is None for name in checksums
    ):
        raise ValueError("Unexpected Gate B artifact paths")
    for name, expected in checksums.items():
        path = run / name
        if path.is_symlink() or not path.is_file() or sha256_file(path) != expected:
            raise ValueError(f"Gate B output missing or checksum mismatch: {name}")


def verify_run(run: Path) -> dict:
    marker = run / "manifest.json"
    if marker.is_symlink():
        raise ValueError("Gate B manifest must be a regular file")
    manifest = json.loads(marker.read_bytes())
    if (
        manifest["gate"] != "B"
        or manifest["run_id"] != run.name
        or re.fullmatch(r"[a-z0-9_]+", manifest["source_id"]) is None
        or manifest["status"] not in {"success", "blocked", "failed"}
    ):
        raise ValueError("Unexpected Gate B manifest")
    _verify_files(run, manifest["output_sha256"])
    return manifest


def publish_run(run: Path, destination: Path) -> Path:
    manifest = verify_run(run)
    target = destination / manifest["source_id"] / run.name
    target.mkdir(parents=True, exist_ok=False)
    for name in manifest["output_sha256"]:
        with (run / name).open("rb") as source, (target / name).open("xb") as output:
            shutil.copyfileobj(source, output)
    _verify_files(target, manifest["output_sha256"])
    write_json(target / "manifest.json", manifest)
    verify_run(target)
    return target
