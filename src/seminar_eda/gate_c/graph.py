"""Exact record and endpoint-pair profiles using bounded compact arrays."""

import gzip
import re
from array import array
from collections import Counter
from itertools import islice
from pathlib import Path
from typing import BinaryIO

import numpy as np

from seminar_eda.gate_b.newsp import record
from seminar_eda.gate_b.records import lines

CHUNK = 500_000
ID_MASK = 2**32 - 1


def degree_summary(degree: np.ndarray, ids: np.ndarray) -> dict:
    """Summarize incidences, with nearest-rank percentiles and deterministic hub ties."""
    values, counts = np.unique(degree, return_counts=True)
    cumulative = counts.cumsum()
    n = len(degree)
    top = []
    if n:
        cutoff = np.partition(degree, n - min(10, n))[n - min(10, n)]
        indices = np.concatenate(
            [
                np.flatnonzero(degree > cutoff),
                np.flatnonzero(degree == cutoff)[:10],
            ]
        )
        top = sorted(
            ((int(ids[i]), int(degree[i])) for i in indices),
            key=lambda item: (-item[1], item[0]),
        )[:10]
    return {
        "histogram": {int(k): int(v) for k, v in zip(values, counts)},
        "mean": float(degree.mean()) if n else None,
        "min": int(values[0]) if n else None,
        "max": int(values[-1]) if n else None,
        "median": float(np.median(degree)) if n else None,
        "percentiles": {
            f"P{p}": int(values[np.searchsorted(cumulative, (n * p + 99) // 100)]) if n else None
            for p in (50, 90, 95, 99)
        },
        "hubs": [{"id": key, "degree": value} for key, value in top],
    }


class GraphScan:
    """Pack original u32 pairs, with separate labels, counts and incidence semantics."""

    def __init__(self, directed: bool, edge_limit: int, vertex_limit: int) -> None:
        self.directed = directed
        self.edge_limit = edge_limit
        self.vertex_limit = vertex_limit
        self.keys = array("Q")
        self.declared = array("I")
        self.vertex_labels = Counter()
        self.edge_labels = Counter()
        self.loops = 0

    def vertex(self, key: int, label: int | None = None) -> None:
        if len(self.declared) >= self.vertex_limit or not 0 <= key <= ID_MASK:
            raise ValueError("Graph vertex capacity or u32 ID exceeded")
        self.declared.append(key)
        if label is not None:
            self.edge_or_vertex_label(self.vertex_labels, label)

    @staticmethod
    def edge_or_vertex_label(counts: Counter, label: int) -> None:
        if len(counts) >= 4096 and label not in counts:
            raise ValueError("Graph label cardinality budget exceeded")
        counts[label] += 1

    def edge(self, u: int, v: int, label: int | None = None) -> None:
        if len(self.keys) >= self.edge_limit or not (0 <= u <= ID_MASK and 0 <= v <= ID_MASK):
            raise ValueError("Graph edge capacity or u32 ID exceeded")
        if not self.directed and u > v:
            u, v = v, u
        self.keys.append((u << 32) | v)
        self.loops += u == v
        if label is not None:
            self.edge_or_vertex_label(self.edge_labels, label)

    def profile(self, *, has_vertex_records: bool) -> dict:
        keys = np.frombuffer(self.keys, dtype=np.uint64)
        declared = np.frombuffer(self.declared, dtype=np.uint32)
        endpoints = np.empty(2 * len(keys) + len(declared), dtype=np.uint32)
        endpoints[2 * len(keys) :] = declared
        for i in range(0, len(keys), CHUNK):
            chunk = keys[i : i + CHUNK]
            endpoints[i : i + len(chunk)] = chunk >> 32
            endpoints[len(keys) + i : len(keys) + i + len(chunk)] = chunk
        endpoints.sort()
        ids = np.unique(endpoints)
        del endpoints
        if len(ids) > self.vertex_limit:
            raise ValueError("Graph unique vertex ID budget exceeded")
        left = np.zeros(len(ids), dtype=np.int64)
        right = np.zeros_like(left)
        for i in range(0, len(keys), CHUNK):
            chunk = keys[i : i + CHUNK]
            np.add.at(left, np.searchsorted(ids, (chunk >> 32).astype(np.uint32)), 1)
            np.add.at(right, np.searchsorted(ids, chunk.astype(np.uint32)), 1)
        keys.sort()
        unique = 0
        unique_loops = 0
        for i in range(0, len(keys), CHUNK):
            chunk = keys[i : i + CHUNK]
            first = np.empty(len(chunk), dtype=bool)
            first[0] = i == 0 or keys[i - 1] != chunk[0]
            first[1:] = chunk[1:] != chunk[:-1]
            unique += int(first.sum())
            unique_loops += int(np.count_nonzero(first & ((chunk >> 32) == (chunk & ID_MASK))))
        n = len(ids)
        total = left + right
        declared_unique = len(np.unique(declared)) if has_vertex_records else None
        possible = n * (n - 1) // (1 if self.directed else 2)
        return {
            "direction": "directed" if self.directed else "undirected",
            "endpoint_or_declared_vertices": n,
            "vertex_records": len(declared) if has_vertex_records else None,
            "unique_declared_vertices": declared_unique,
            "duplicate_vertex_records": len(declared) - declared_unique
            if has_vertex_records
            else None,
            "undeclared_endpoint_ids": n - declared_unique if has_vertex_records else None,
            "edge_records": len(keys),
            "unique_endpoint_pairs": unique,
            "repeated_pair_records": len(keys) - unique,
            "self_loop_records": self.loops,
            "isolates": int((total == 0).sum()) if has_vertex_records else None,
            "density_unique_nonloop_pairs": (unique - unique_loops) / possible
            if possible
            else None,
            "degree": (
                {"in": degree_summary(right, ids), "out": degree_summary(left, ids)}
                if self.directed
                else {"incidence": degree_summary(total, ids)}
            ),
            "vertex_label_records": dict(self.vertex_labels) if has_vertex_records else None,
            "edge_label_records": dict(self.edge_labels) if has_vertex_records else None,
            "components_status": "DEFERRED",
            "method": "Exact parsed record degrees; loops contribute 2 incidences in undirected scope",
        }


def read_profile(
    stream: BinaryIO,
    config: dict,
    *,
    snap: bool,
    directed: bool = False,
) -> dict:
    graph = GraphScan(directed, config["max_graph_edges"], config["max_graph_vertices"])
    total = invalid = vertices_after_edges = 0
    declared = {}
    prefix = config["graph_prefix_lines"]
    for line in islice(lines(stream), prefix):
        total += 1
        if snap:
            if line.startswith(b"#"):
                match = re.search(rb"^#\s*Nodes:\s*(\d+)\s+Edges:\s*(\d+)", line)
                if match:
                    declared = {"vertices": int(match[1]), "edges": int(match[2])}
                continue
            tokens = line.rstrip(b"\r\n").split(b"\t")
            if len(tokens) == 2 and all(t.isdigit() and len(t) <= 10 for t in tokens):
                graph.edge(*map(int, tokens))
                continue
        else:
            value = record(line, static=True)
            if value:
                kind, fields = value
                if kind == b"v":
                    vertices_after_edges += bool(graph.keys)
                    graph.vertex(*fields)
                else:
                    graph.edge(*fields)
                continue
        invalid += 1
    truncated = prefix is not None and total == prefix and bool(stream.read(1))
    result = graph.profile(has_vertex_records=not snap)
    result.update(
        source_reported=declared,
        scope="ordered_prefix" if truncated else "complete_file",
        lines_checked=total,
        invalid_syntax=invalid,
        data_quality="ISSUES"
        if any(
            (
                invalid,
                result["duplicate_vertex_records"],
                result["undeclared_endpoint_ids"],
                result["repeated_pair_records"],
                result["self_loop_records"],
            )
        )
        else "PASS_IN_SCOPE",
    )
    if not snap:
        result["vertex_records_after_first_edge"] = vertices_after_edges
        result["declaration_order"] = (
            "PASS_IN_SCOPE"
            if not vertices_after_edges and not result["undeclared_endpoint_ids"]
            else "REQUIRES_INTERLEAVED_VERTEX_ORDER_QC"
        )
    if snap:
        result["isolates_status"] = "UNAVAILABLE_EDGE_LIST_ONLY"
    return result


def snap_profile(path: Path, config: dict) -> dict:
    with gzip.open(path, "rb") as stream:
        return read_profile(stream, config, snap=True)
