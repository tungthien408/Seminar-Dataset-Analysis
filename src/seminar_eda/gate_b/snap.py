"""Validate an ordered prefix of the documented SNAP LiveJournal adjacency list."""

import gzip
import re
from itertools import islice
from pathlib import Path
from typing import BinaryIO

from .records import count_row, lines


def scan_edges(stream: BinaryIO, limit: int, *, directed: bool) -> dict:
    edges = set()
    vertices = set()
    counts = dict(valid_edges=0, self_loops=0, repeated_edges=0, malformed_records=0)
    header = {}
    checked = 0
    for line in islice(lines(stream), limit):
        checked += 1
        if line.startswith(b"#"):
            declared = re.search(rb"^#\s*Nodes:\s*(\d+)\s+Edges:\s*(\d+)", line)
            if declared:
                header["vertices"] = int(declared[1])
                header["edges"] = int(declared[2])
            if line.rstrip(b"\r\n") == b"# FromNodeId\tToNodeId":
                header["columns"] = ["FromNodeId", "ToNodeId"]
            continue
        pair = line.rstrip(b"\r\n").split(b"\t")
        if len(pair) != 2 or any(not part.isdigit() or len(part) > 20 for part in pair):
            counts["malformed_records"] += 1
            continue
        u, v = map(int, pair)
        counts["valid_edges"] += 1
        counts["self_loops"] += u == v
        vertices.update((u, v))
        key = (u, v) if directed or u <= v else (v, u)
        counts["repeated_edges"] += key in edges
        edges.add(key)
    return {
        **counts,
        "lines_checked": checked,
        "endpoint_ids_seen": len(vertices),
        "direction": "directed" if directed else "undirected",
        "scope": "prefix" if stream.read(1) else "complete_file",
        "header_source_reported": header,
        "id_min": min(vertices, default=None),
        "id_max": max(vertices, default=None),
    }


def inspect(path: Path, limit: int, *, directed: bool) -> tuple[dict, list[dict]]:
    with gzip.open(path, "rb") as stream:
        result = scan_edges(stream, limit, directed=directed)
    metrics = [
        count_row(result["scope"], metric, result[metric])
        for metric in (
            "lines_checked",
            "valid_edges",
            "malformed_records",
            "self_loops",
            "repeated_edges",
        )
    ]
    metrics.append(
        count_row(result["scope"], "endpoint_ids_seen", result["endpoint_ids_seen"], "ids")
    )
    return result, metrics
