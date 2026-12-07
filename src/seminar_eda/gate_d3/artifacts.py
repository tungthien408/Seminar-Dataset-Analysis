"""Small, checked file and archive operations for D3."""

import csv
import json
import os
import shutil
from hashlib import file_digest, sha256
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile


def encode(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode()


def identity(value: object) -> str:
    return sha256(encode(value)).hexdigest()


def decode(raw: str | bytes) -> object:
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate JSON key")
        return result

    def invalid(token):
        raise ValueError(f"Invalid JSON number: {token}")

    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def read_json(path: Path) -> dict:
    return decode(path.read_bytes())


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def atomic(path: Path, data: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temp = Path(output.name)
        try:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
            output.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def write_json(path: Path, data: object) -> None:
    atomic(
        path,
        (
            json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False, sort_keys=True) + "\n"
        ).encode(),
    )


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    fields = fields or list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fields)
        writer.writeheader()
        writer.writerows(
            {k: encode(v).decode() if isinstance(v, (dict, list)) else v for k, v in row.items()}
            for row in rows
        )


def member(root: Path, name: str) -> Path:
    path = PurePosixPath(name)
    if not path.parts or path.is_absolute() or ".." in path.parts or path.as_posix() != name:
        raise ValueError(f"Invalid relative path: {name}")
    target = root.joinpath(*path.parts)
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Path escapes artifact root: {name}")
    return target


def hashes(root: Path, paths: list[Path]) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(paths)}


def verify_zip(path: Path, manifest_name: str, field: str) -> dict:
    with ZipFile(path) as archive:
        names = archive.namelist()
        manifest = decode(archive.read(manifest_name))
        expected = manifest[field]
        if len(names) != len(set(names)) or set(names) != {*expected, manifest_name}:
            raise ValueError("Archive member inventory differs from manifest")
        for name in names:
            member(Path("/"), name)
            if archive.getinfo(name).is_dir():
                raise ValueError(f"Unexpected directory in archive: {name}")
        for name, wanted in expected.items():
            with archive.open(name) as source:
                if file_digest(source, "sha256").hexdigest() != wanted:
                    raise ValueError(f"Archive checksum mismatch: {name}")
    return manifest


def extract_verified(path: Path, root: Path, manifest: dict, field: str, name: str) -> None:
    root.mkdir(parents=True, exist_ok=False)
    with ZipFile(path) as archive:
        for item in sorted([*manifest[field], name]):
            output = member(root, item)
            output.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(item) as source, output.open("xb") as target:
                shutil.copyfileobj(source, target)
            if item != name and digest(output) != manifest[field][item]:
                raise ValueError(f"Extracted member changed: {item}")
    if read_json(root / name) != manifest:
        raise ValueError("Extracted manifest changed")


def archive_files(
    path: Path, root: Path, entries: list[Path], metadata: dict, reserve: int = 0
) -> str:
    """Validate a temporary ZIP before exclusive publication on the destination filesystem."""
    if path.exists() or path.with_suffix(".zip.sha256").exists():
        raise FileExistsError(path)
    if shutil.disk_usage(path.parent).free < reserve + sum(p.stat().st_size for p in entries):
        raise OSError("Insufficient disk reserve for evidence archive")
    manifest_name = "archive_manifest.json"
    with NamedTemporaryFile(dir=path.parent, suffix=".zip.tmp", delete=False) as file:
        temp = Path(file.name)
    try:
        manifest = {**metadata, "files": hashes(root, entries)}
        with ZipFile(temp, "w", ZIP_DEFLATED, compresslevel=1) as archive:
            for name in manifest["files"]:
                archive.write(member(root, name), name)
            archive.writestr(manifest_name, encode(manifest))
        verify_zip(temp, manifest_name, "files")
        checksum = digest(temp)
        with temp.open("rb") as completed:
            os.fsync(completed.fileno())
        os.link(temp, path)
        with path.with_suffix(".zip.sha256").open("x", encoding="utf-8") as sidecar:
            sidecar.write(f"{checksum}  {path.name}\n")
        return checksum
    finally:
        temp.unlink(missing_ok=True)
