"""Verify and copy small Gate A checkpoints with exclusive output paths."""

import json
from hashlib import file_digest
from pathlib import Path
from shutil import copyfileobj
from typing import Any

OUTPUT_FILES = ("environment.json", "run.log", "source_audit.json")


def sha256_file(path: Path) -> str:
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def write_json(path: Path, body: dict[str, Any]) -> None:
    data = json.dumps(body, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    with path.open("x", encoding="utf-8") as file:
        file.write(data)


def verify_outputs(run: Path, expected: dict[str, str]) -> None:
    if set(expected) != set(OUTPUT_FILES):
        raise ValueError("Unexpected checkpoint file list")
    for name, digest in expected.items():
        path = run / name
        if path.is_symlink() or not path.is_file() or sha256_file(path) != digest:
            raise ValueError(f"Missing or corrupt checkpoint output: {name}")


def verify_checkpoint(run: Path) -> dict[str, Any]:
    marker = run / "manifest.json"
    if marker.is_symlink():
        raise ValueError("Checkpoint manifest must be a regular file")
    manifest = json.loads(marker.read_text(encoding="utf-8"))
    if manifest["status"] != "success" or manifest["run_id"] != run.name:
        raise ValueError("Checkpoint is incomplete or run ID does not match")
    verify_outputs(run, manifest["output_sha256"])
    return manifest


def copy_checkpoint(run: Path, destination_root: Path) -> Path:
    manifest = verify_checkpoint(run)
    target = destination_root / "source_audit" / run.name
    target.mkdir(parents=True, exist_ok=False)
    for name in OUTPUT_FILES:
        with (run / name).open("rb") as source, (target / name).open("xb") as destination:
            copyfileobj(source, destination)
    verify_outputs(target, manifest["output_sha256"])
    write_json(target / "manifest.json", manifest)
    verify_checkpoint(target)
    return target
