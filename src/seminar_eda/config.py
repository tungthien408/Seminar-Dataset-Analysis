"""Validate Gate A configuration and resolve session roots."""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

DATASET_IDS = {"D01", "D02", "D03"}
ACCESS_STATUSES = {"head_ok", "head_failed", "catalogued", "blocked", "local_unavailable"}


@dataclass(frozen=True)
class SessionPaths:
    data: Path
    work: Path
    output: Path


def resolve_paths(project_root: Path, *, colab: bool = False) -> SessionPaths:
    default_work = Path("/content/seminar_eda") if colab else project_root
    work = Path(os.environ.get("WORK_ROOT") or default_work).expanduser().resolve()
    data = Path(os.environ.get("DATA_ROOT") or work / "data").expanduser().resolve()
    output = Path(os.environ.get("OUTPUT_ROOT") or work / "results").expanduser().resolve()
    if output.is_relative_to(data) or data.is_relative_to(output) or work.is_relative_to(data):
        raise ValueError("DATA_ROOT must be separate from work and output writes")
    return SessionPaths(data, work, output)


def _required_text(record: dict[str, Any], *keys: str) -> None:
    for key in keys:
        if not isinstance(record.get(key), str) or not record[key].strip():
            raise ValueError(f"Expected nonempty text for {key}")


def _files(source: dict[str, Any]) -> None:
    files = source.get("files")
    if not isinstance(files, list):
        raise ValueError("Expected a list of source files")
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("Expected a file record object")
        _required_text(item, "name", "role")
        if not {"url", "compressed_bytes", "expanded_bytes", "sha256"} <= item.keys():
            raise ValueError("Missing URL, byte size or checksum field")
        url = item["url"]
        if url is not None and (
            not isinstance(url, str) or urlsplit(url).scheme != "https" or not urlsplit(url).netloc
        ):
            raise ValueError("Expected a public HTTPS URL or null")
        for key in ("compressed_bytes", "expanded_bytes"):
            size = item[key]
            if size is not None and (type(size) is not int or size < 0):
                raise ValueError(f"Expected a nonnegative integer or null for {key}")
        sha256 = item["sha256"]
        if sha256 is not None and (
            not isinstance(sha256, str) or re.fullmatch(r"[0-9a-f]{64}", sha256) is None
        ):
            raise ValueError("Expected lowercase SHA-256 or null")


def parse_registry(content: bytes) -> list[dict[str, Any]]:
    document = json.loads(content)
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise ValueError("Unsupported source registry schema")
    sources = document.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ValueError("Expected a nonempty source list")
    ids = set()
    families = set()
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("Expected a source record object")
        _required_text(
            source,
            "id",
            "dataset",
            "evidence_status",
            "access_status",
            "adapter_status",
            "schema",
            "blocker",
            "checked_on",
        )
        if (
            source["dataset"] not in DATASET_IDS
            or not re.fullmatch(r"[a-z0-9_]+", source["id"])
            or source["id"] in ids
        ):
            raise ValueError(f"Invalid or duplicate source: {source['id']}")
        if source["access_status"] not in ACCESS_STATUSES or source["adapter_status"] != "blocked":
            raise ValueError(f"Unsupported Gate A status: {source['id']}")
        if source["evidence_status"] not in {"source_reported", "unavailable"}:
            raise ValueError(f"Unsupported evidence status: {source['id']}")
        if not {"version", "license", "references"} <= source.keys() or not source["references"]:
            raise ValueError(f"Missing source provenance fields: {source['id']}")
        _files(source)
        ids.add(source["id"])
        families.add(source["dataset"])
    if families != DATASET_IDS:
        raise ValueError("Expected coverage for D01, D02 and D03")
    return sorted(sources, key=lambda source: (source["dataset"], source["id"]))


def parse_pilot(content: bytes) -> dict[str, Any]:
    pilot = json.loads(content)
    if not isinstance(pilot, dict) or pilot.get("schema_version") != 1:
        raise ValueError("Unsupported pilot schema")
    for key, minimum in (("seeds", 0), ("target_vertices", 1)):
        items = pilot.get(key)
        if (
            not isinstance(items, list)
            or not items
            or any(type(item) is not int or item < minimum for item in items)
            or len(set(items)) != len(items)
        ):
            raise ValueError(f"Expected distinct integers >= {minimum} for {key}")
    if pilot.get("status") != "proposed" or pilot.get("methods") != [
        "uniform_vertex_induced",
        "multi_start_traversal",
    ]:
        raise ValueError("Gate A pilot is a proposal for the two methods in the research plan")
    return pilot
