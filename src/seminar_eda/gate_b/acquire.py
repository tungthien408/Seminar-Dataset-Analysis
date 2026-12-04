"""Acquire approved archives and keep existing raw files immutable."""

import json
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from seminar_eda.checkpoint import sha256_file, write_json
from seminar_eda.sources import SourceBlockedError

MIN_WORK_DISK_BYTES = 64 * 1024 * 1024


def input_specs(source: dict[str, Any]) -> list[dict[str, Any]]:
    configured = {item["name"]: item for item in source["files"]}
    return [configured[name] for name in source["gate_b"]["inputs"]]


def acquire_inputs(source: dict[str, Any], raw: Path, *, gate_b1: bool = False) -> None:
    gate = source["gate_b"]
    approved = (
        gate.get("b1_acquisition", False)
        if gate_b1
        else (gate["download_allowed"] and bool(gate["terms_url"]))
    )
    if not approved:
        raise SourceBlockedError(gate.get("blocker", "Download terms are unresolved"))
    specs = input_specs(source)
    needed = sum(item["compressed_bytes"] for item in specs if not (raw / item["name"]).exists())
    raw.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(raw).free < needed + MIN_WORK_DISK_BYTES:
        raise OSError("Insufficient disk for compressed inputs and audit reserve")
    for item in specs:
        destination = raw / item["name"]
        if destination.exists() or destination.is_symlink():
            inspect_input(destination, item)
            continue
        _download(item, destination)


def _download(item: dict[str, Any], destination: Path) -> None:
    limit = item["compressed_bytes"]
    with NamedTemporaryFile(dir=destination.parent, prefix=".gate-b-", delete=False) as temp:
        pending = Path(temp.name)
    try:
        response = subprocess.run(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--location",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                "--max-filesize",
                str(limit),
                "--connect-timeout",
                "15",
                "--max-time",
                "900",
                "--write-out",
                "%{http_code}",
                "--output",
                str(pending),
                item["url"],
            ],
            capture_output=True,
            text=True,
        )
        if response.returncode or response.stdout.strip() != "200":
            detail = response.stderr.strip() or f"HTTP {response.stdout.strip()}"
            raise OSError(f"GET {item['name']}: {detail}")
        size = pending.stat().st_size
        digest = sha256_file(pending)
        _check_bytes(item, size, digest)
        os.link(pending, destination)
        write_json(
            _receipt(destination),
            {
                "bytes": size,
                "sha256": digest,
                "source_url": item["url"],
                "http_status": 200,
                "acquired_at_utc": datetime.now(UTC).isoformat(),
            },
        )
    finally:
        pending.unlink()


def _receipt(path: Path) -> Path:
    return path.with_name(path.name + ".acquisition.json")


def _check_bytes(item: dict[str, Any], size: int, digest: str) -> None:
    if item["compressed_bytes"] is not None and size != item["compressed_bytes"]:
        raise ValueError(f"Compressed size mismatch: {item['name']}")
    if item["sha256"] is not None and digest != item["sha256"]:
        raise ValueError(f"SHA-256 mismatch: {item['name']}")


def inspect_input(path: Path, item: dict[str, Any]) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError(f"Required regular raw file: {path}")
    size = path.stat().st_size
    digest = sha256_file(path)
    _check_bytes(item, size, digest)
    receipt = _receipt(path)
    acquired = None
    if receipt.is_file():
        recorded = json.loads(receipt.read_bytes())
        if (recorded["bytes"], recorded["sha256"], recorded["source_url"]) != (
            size,
            digest,
            item["url"],
        ):
            raise ValueError(f"Acquisition receipt mismatch: {item['name']}")
        acquired = recorded["acquired_at_utc"]
    return {
        "filename": path.name,
        "role": item["role"],
        "bytes": size,
        "sha256": digest,
        "expected_sha256": item["sha256"],
        "source_url": item["url"],
        "acquired_at_utc": acquired,
    }
