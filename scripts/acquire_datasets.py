"""Gate B1: acquire and verify the four approved raw archives without extracting them."""

import argparse
import os
import subprocess
import sys
from datetime import UTC, datetime
from hashlib import file_digest
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from seminar_eda.checkpoint import sha256_file, write_json  # noqa: E402
from seminar_eda.config import parse_registry, resolve_paths  # noqa: E402
from seminar_eda.gate_b.acquire import acquire_inputs, input_specs, inspect_input  # noqa: E402


def verify_archive(path: Path, gate: dict) -> list[str]:
    """Check archive structure, full compressed streams and any known member hashes."""
    if path.name.endswith(".tar.zst"):
        subprocess.run(["zstd", "-q", "-t", "--", str(path)], check=True)
        subprocess.run(["tar", "--zstd", "-tf", str(path)], stdout=subprocess.DEVNULL, check=True)
        return ["zstd_stream", "tar_directory"]
    if path.suffix == ".gz":
        subprocess.run(["gzip", "-t", "--", str(path)], check=True)
        return ["gzip_crc_and_size"]
    if path.suffix == ".zip":
        with ZipFile(path) as archive:
            if sum(info.file_size for info in archive.infolist()) > gate["max_expanded_bytes"]:
                raise ValueError("ZIP exceeds decompression budget")
            bad_member = archive.testzip()
            if bad_member is not None:
                raise ValueError(f"ZIP CRC mismatch: {bad_member}")
            verified = ["zip_crc_all_members"]
            for member_name, expected in gate["member_sha256"].items():
                matches = [
                    name
                    for name in archive.namelist()
                    if Path(name).name == member_name and Path(name).parent.name == "data_graph"
                ]
                if len(matches) != 1:
                    raise ValueError(f"Missing or ambiguous ZIP member: {member_name}")
                with archive.open(matches[0]) as stream:
                    actual = file_digest(stream, "sha256").hexdigest()
                if actual != expected:
                    raise ValueError(f"ZIP member SHA-256 mismatch: {member_name}")
                verified.append(f"sha256:{matches[0]}")
            return verified
    raise ValueError(f"Unsupported archive: {path.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="Use local files without GET")
    parser.add_argument("--manifest", type=Path, help="Output path for a new JSON manifest")
    args = parser.parse_args()
    paths = resolve_paths(ROOT, colab="COLAB_RELEASE_TAG" in os.environ)
    registry = ROOT / "configs/datasets.json"
    now = datetime.now(UTC)
    manifest_path = args.manifest or (
        paths.output
        / "dataset_acquisition"
        / f"{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}"
        / "manifest.json"
    )
    if manifest_path.exists() or manifest_path.is_symlink():
        parser.error("Manifest path already exists")
    sources = parse_registry(registry.read_bytes())
    entries = []
    for source in sources:
        gate = source["gate_b"]
        if not gate.get("b1_acquisition"):
            continue
        raw = paths.data / "raw" / source["id"]
        specs = input_specs(source)
        previous = {item["name"] for item in specs if (raw / item["name"]).exists()}
        acquisition_error = None
        if not args.verify_only:
            try:
                acquire_inputs(source, raw, gate_b1=True)
            except (OSError, ValueError) as error:
                acquisition_error = str(error)
        for item in specs:
            path = raw / item["name"]
            entry = {
                "source_id": source["id"],
                "version": source["version"],
                "path_under_data_root": str(path.relative_to(paths.data)),
                "source_url": item["url"],
                "license": source["license"],
                "checksum_evidence": item["file_evidence"],
                "terms_url": gate["terms_url"],
                "terms_status": gate["b1_terms_status"],
            }
            try:
                entry.update(inspect_input(path, item))
                if item.get("provider_md5"):
                    with path.open("rb") as stream:
                        actual_md5 = file_digest(stream, "md5").hexdigest()
                    if actual_md5 != item["provider_md5"]:
                        raise ValueError("Provider MD5 mismatch")
                    entry["provider_md5"] = actual_md5
                    entry["provider_metadata_url"] = item["provider_file_metadata_url"]
                entry["archive_checks"] = verify_archive(path, gate)
                entry["status"] = "verified"
                entry["transfer"] = "existing" if item["name"] in previous else "downloaded"
            except (OSError, ValueError, BadZipFile, subprocess.CalledProcessError) as error:
                entry.update(status="failed", reason=str(error))
                if acquisition_error:
                    entry["acquisition_error"] = acquisition_error
            entries.append(entry)
            print(f"{entry['status']}: {entry['path_under_data_root']}", flush=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    complete = len(entries) == 4 and all(entry["status"] == "verified" for entry in entries)
    write_json(
        manifest_path,
        {
            "gate": "B1",
            "verified_at_utc": datetime.now(UTC).isoformat(),
            "registry_sha256": sha256_file(registry),
            "status": "complete" if complete else "incomplete",
            "archives": entries,
        },
    )
    print(manifest_path)
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
