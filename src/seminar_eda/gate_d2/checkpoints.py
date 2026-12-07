"""Publish verified stage files and independent verified ZIP bundles."""

import shutil
from hashlib import file_digest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from seminar_eda.checkpoint import sha256_file
from seminar_eda.gate_c.workflow import checksums, json_data, verify_files


def publish(source: Path, target: Path, expected: dict[str, str]) -> None:
    verify_files(source, expected)
    for name, digest in expected.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(f".{path.name}.partial")
        with (source / name).open("rb") as original, temp.open("xb") as output:
            shutil.copyfileobj(original, output)
        if path.exists() or sha256_file(temp) != digest:
            raise ValueError(f"Cannot publish {name}: existing file or checksum failure")
        temp.rename(path)


def restore(prior: Path, key: str, relative: str, identity: dict) -> dict | None:
    try:
        marker = prior / "checkpoints" / f"{key}.json"
        state = json_data(marker)
        files = state["output_sha256"]
        if (
            marker.is_symlink()
            or state["run_id"] != prior.name
            or state["key"] != key
            or state["relative"] != relative
            or state["identity"] != identity
            or state["status"] != "PASS"
            or "result.json" not in files
        ):
            return None
        verify_files(prior / relative, files)
        if checksums(prior / relative) != files:
            return None
        return state
    except (KeyError, TypeError, AttributeError, ValueError, OSError):
        return None


def make_archive(local: Path, published: Path, name: str, files: dict[str, str]) -> dict:
    """Build and rehash every ZIP entry, then verify publication of ZIP and sidecar."""
    verify_files(published, files)
    path = local / name
    with ZipFile(path, "x", ZIP_DEFLATED, compresslevel=5) as archive:
        for key in sorted(files):
            archive.write(published / key, key)
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != sorted(files):
            raise ValueError(f"Unexpected ZIP member inventory for {name}")
        for key, expected in files.items():
            with archive.open(key) as member:
                if file_digest(member, "sha256").hexdigest() != expected:
                    raise ValueError(f"Archive member checksum failure: {key}")
    digest = sha256_file(path)
    sidecar = local / f"{name}.sha256"
    sidecar.write_text(f"{digest}  {name}\n", encoding="ascii")
    publish(local, published, {name: digest, sidecar.name: sha256_file(sidecar)})
    return {"path": name, "sha256": digest, "bytes": path.stat().st_size, "entries": len(files)}
