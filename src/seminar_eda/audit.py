"""Produce a Gate A audit from local evidence, without reading datasets."""

import importlib.metadata
import os
import platform
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

from .checkpoint import OUTPUT_FILES, sha256_file, verify_outputs, write_json
from .config import SessionPaths, parse_pilot, parse_registry


def _memory_bytes() -> dict[str, int]:
    path = Path("/proc/meminfo")
    if not path.is_file():
        return {}
    keys = {"MemTotal": "host_total", "MemAvailable": "host_available"}
    values = {}
    for line in path.read_text(encoding="ascii").splitlines():
        key, value = line.split(":", 1)
        if key in keys:
            values[keys[key]] = int(value.split()[0]) * 1024
    limit = Path("/sys/fs/cgroup/memory.max")
    if limit.is_file():
        value = limit.read_text(encoding="ascii").strip()
        if value.isdecimal():
            values["cgroup_v2_limit"] = int(value)
    return values


def _environment(paths: SessionPaths) -> dict[str, Any]:
    paths.work.mkdir(parents=True, exist_ok=True)
    return {
        "python": platform.python_version(),
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "cpu_logical": os.process_cpu_count() if sys.version_info >= (3, 13) else os.cpu_count(),
        "ram_bytes": _memory_bytes(),
        "work_disk_free_bytes": shutil.disk_usage(paths.work).free,
        "output_disk_free_bytes": shutil.disk_usage(paths.output).free,
        "packages": {
            distribution.metadata["Name"]: distribution.version
            for distribution in importlib.metadata.distributions()
        },
    }


def _git_state(root: Path) -> dict[str, Any]:
    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", "-C", str(root), *args], text=True, stderr=subprocess.DEVNULL, timeout=10
        ).strip()

    try:
        if Path(git("rev-parse", "--show-toplevel")).resolve() != root:
            return {"commit": None, "dirty": None}
        return {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain"))}
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "dirty": None}


def _peak_rss_bytes() -> int | None:
    if sys.platform not in {"linux", "darwin"}:
        return None
    import resource

    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value * 1024 if sys.platform == "linux" else value


def run_audit(project_root: Path, paths: SessionPaths) -> Path:
    root = project_root.resolve()
    now = datetime.now(UTC)
    run_id = f"{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:12]}"
    run = paths.output / "source_audit" / run_id
    run.mkdir(parents=True, exist_ok=False)
    log = run / "run.log"
    log.write_text("running: validating Gate A configuration\n", encoding="utf-8")
    start = perf_counter()
    manifest = {
        "schema_version": 1,
        "run_id": run_id,
        "started_at_utc": now.isoformat(),
        "method": "validate local source registry and record session metadata",
        "dataset_analysis_status": "not_run",
        "seeds_used": [],
        "git": _git_state(root),
    }
    try:
        environment = _environment(paths)
        write_json(run / "environment.json", environment)
        registry = (root / "configs/datasets.json").read_bytes()
        pilot_config = (root / "configs/pilot.json").read_bytes()
        manifest["project_input_sha256"] = {
            "configs/datasets.json": sha256(registry).hexdigest(),
            "configs/pilot.json": sha256(pilot_config).hexdigest(),
            "uv.lock": sha256_file(root / "uv.lock"),
        }
        write_json(
            run / "source_audit.json",
            {
                "schema_version": 1,
                "environment": environment,
                "sources": parse_registry(registry),
                "pilot_proposal": parse_pilot(pilot_config),
            },
        )
        with log.open("a", encoding="utf-8") as file:
            file.write("Registry and pilot proposal validated. Real dataset analysis: NOT RUN.\n")
        checksums = {name: sha256_file(run / name) for name in OUTPUT_FILES}
        verify_outputs(run, checksums)
        write_json(
            run / "manifest.json",
            {
                **manifest,
                "status": "success",
                "output_sha256": checksums,
                "elapsed_seconds": perf_counter() - start,
                "process_peak_rss_bytes": _peak_rss_bytes(),
            },
        )
    except (Exception, KeyboardInterrupt) as error:
        with log.open("a", encoding="utf-8") as file:
            file.write(f"failed: {type(error).__name__}: {error}\n")
        write_json(
            run / "failure.json",
            {
                **manifest,
                "status": "failed",
                "reason": f"{type(error).__name__}: {error}",
                "elapsed_seconds": perf_counter() - start,
            },
        )
        raise
    return run
