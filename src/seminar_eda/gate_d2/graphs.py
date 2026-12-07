"""Compact original-ID NewSP graphs and deterministic induced samples."""

from array import array
from collections import deque
from pathlib import Path
from typing import BinaryIO

import numpy as np

from seminar_eda.gate_b.newsp import record
from seminar_eda.gate_b.records import lines
from seminar_eda.gate_c.graph import degree_summary

METHODS = {
    "uniform": "Seeded permutation of all declared vertices. Sparse graphs can lose most edges and updates.",
    "bfs": "BFS in source topology with seeded restart roots and ascending neighbors. Favors connected neighborhoods.",
    "walk": "Uniform neighbor steps with seeded roots, restarting every 64 steps or after 16 revisits. Favors higher-degree neighborhoods.",
    "update_aware": "Interleave update endpoint pairs and BFS vertices. Pairs cycle through stream/operation/label strata in seeded order. Workload-conditioned and biased toward active vertices.",
}


def read_graph(stream: BinaryIO) -> tuple[np.ndarray, np.ndarray]:
    """Read pinned NewSP G0 with ordered dense declarations and a simple edge set."""
    labels, triples = array("I"), array("I")
    for index, line in enumerate(lines(stream), 1):
        item = record(line, static=True)
        if item is None:
            raise ValueError(f"G0 invalid grammar at record {index}")
        op, fields = item
        if op == b"v":
            vertex, label = fields
            if triples or vertex != len(labels):
                raise ValueError(f"G0 declarations not dense and ordered at record {index}")
            labels.append(label)
        else:
            u, v, _ = fields
            if u == v or max(u, v) >= len(labels):
                raise ValueError(f"G0 loop or undeclared endpoint at record {index}")
            triples.extend(fields)
    if not labels:
        raise ValueError("Empty G0 vertex universe")
    return np.frombuffer(labels, dtype=np.uint32), np.frombuffer(triples, dtype=np.uint32).reshape(
        -1, 3
    )


def pair_keys(edges: np.ndarray) -> np.ndarray:
    u, v = edges[:, 0], edges[:, 1]
    return (np.minimum(u, v).astype(np.uint64) << 32) | np.maximum(u, v)


def build_index(cache: Path, labels: np.ndarray, edges: np.ndarray) -> None:
    """Keep source-oriented edges and construct sorted compact adjacency separately."""
    keys = pair_keys(edges)
    rank = np.argsort(keys)
    ordered = keys[rank]
    if np.any(ordered[1:] == ordered[:-1]):
        raise ValueError("G0 contains duplicate undirected pairs")
    np.save(cache / "keys.npy", ordered)
    np.save(cache / "key_labels.npy", edges[rank, 2])
    np.save(cache / "labels.npy", labels)
    np.save(cache / "edges.npy", edges)
    size = len(labels)
    offsets = np.empty(size + 1, dtype=np.int64)
    offsets[0] = 0
    # Sort (source, destination) arcs to make traversal independent of raw edge order.
    u, v = edges[:, 0], edges[:, 1]
    arcs = np.concatenate(((u.astype(np.uint64) << 32) | v, (v.astype(np.uint64) << 32) | u))
    arcs.sort()
    degree = np.bincount(u, minlength=size) + np.bincount(v, minlength=size)
    np.cumsum(degree, out=offsets[1:])
    np.save(cache / "offsets.npy", offsets)
    np.save(cache / "neighbors.npy", arcs.astype(np.uint32))


def bfs_vertices(roots: np.ndarray, offsets: np.ndarray, neighbors: np.ndarray):
    seen = np.zeros(len(roots), dtype=bool)
    pending = deque()
    for root in roots.tolist():
        if seen[root]:
            continue
        seen[root] = True
        pending.append(root)
        while pending:
            vertex = pending.popleft()
            yield vertex
            for neighbor in neighbors[offsets[vertex] : offsets[vertex + 1]].tolist():
                if not seen[neighbor]:
                    seen[neighbor] = True
                    pending.append(neighbor)


def walk_vertices(roots: np.ndarray, offsets: np.ndarray, neighbors: np.ndarray, rng):
    seen = np.zeros(len(roots), dtype=bool)
    for vertex in roots.tolist():
        if seen[vertex]:
            continue
        seen[vertex] = True
        yield vertex
        revisits = 0
        for _ in range(64):
            low, high = offsets[vertex : vertex + 2]
            if low == high or revisits >= 16:
                break
            vertex = int(neighbors[rng.integers(low, high)])
            if seen[vertex]:
                revisits += 1
            else:
                seen[vertex] = True
                revisits = 0
                yield vertex


def conditioned_vertices(bfs, pairs: list[tuple[int, int]], size: int):
    seen = np.zeros(size, dtype=bool)
    for u, v in pairs:
        for vertex in (u, v):
            if not seen[vertex]:
                seen[vertex] = True
                yield vertex
        added = 0
        for vertex in bfs:
            if not seen[vertex]:
                seen[vertex] = True
                yield vertex
                added += 1
                if added == 2:
                    break
    for vertex in bfs:
        if not seen[vertex]:
            yield vertex


def sample_order(
    cache: Path, method: str, seed: int, count: int, pairs: list[tuple[int, int]]
) -> np.ndarray:
    from itertools import islice

    offsets = np.load(cache / "offsets.npy", mmap_mode="r")
    size = len(offsets) - 1
    count = min(size, count)
    rng = np.random.Generator(np.random.PCG64(seed))
    roots = rng.permutation(size).astype(np.uint32)
    if method == "uniform":
        return roots[:count].copy()
    neighbors = np.load(cache / "neighbors.npy", mmap_mode="r")
    if method == "walk":
        vertices = walk_vertices(roots, offsets, neighbors, rng)
    else:
        vertices = bfs_vertices(roots, offsets, neighbors)
        if method == "update_aware":
            vertices = conditioned_vertices(vertices, pairs, size)
        elif method != "bfs":
            raise ValueError(f"Unknown sampling method {method}")
    return np.fromiter(islice(vertices, count), dtype=np.uint32, count=count)


def membership(size: int, selected: np.ndarray) -> np.ndarray:
    if len(selected) and (int(selected.max()) >= size or np.any(selected[1:] <= selected[:-1])):
        raise ValueError("Expected unique sorted original IDs in vertex universe")
    mask = np.zeros(size, dtype=bool)
    mask[selected] = True
    return mask


def induced(edges: np.ndarray, mask: np.ndarray) -> np.ndarray:
    return edges[mask[edges[:, 0]] & mask[edges[:, 1]]]


def components(n: int, u: np.ndarray, v: np.ndarray) -> tuple[int, int]:
    """Exact component sizes with path compression and union by size."""
    parents = array("i", [-1]) * n
    count, largest = n, int(n > 0)
    for a, b in zip(u.tolist(), v.tolist()):
        while parents[a] >= 0:
            if parents[parents[a]] >= 0:
                parents[a] = parents[parents[a]]
            a = parents[a]
        while parents[b] >= 0:
            if parents[parents[b]] >= 0:
                parents[b] = parents[parents[b]]
            b = parents[b]
        if a == b:
            continue
        if parents[a] > parents[b]:
            a, b = b, a
        parents[a] += parents[b]
        parents[b] = a
        count -= 1
        largest = max(largest, -parents[a])
    return count, largest


def distribution(values: np.ndarray) -> dict[str, int]:
    codes, counts = np.unique(values, return_counts=True)
    return dict(zip(map(str, codes), map(int, counts)))


def profile(labels: np.ndarray, ids: np.ndarray, edges: np.ndarray, hubs: np.ndarray) -> dict:
    n, m = len(ids), len(edges)
    full = n == len(labels)
    u, v = (
        (edges[:, 0], edges[:, 1])
        if full
        else (np.searchsorted(ids, edges[:, 0]), np.searchsorted(ids, edges[:, 1]))
    )
    degree = np.bincount(u, minlength=n) + np.bincount(v, minlength=n)
    details = degree_summary(degree, ids)
    count, largest = components(n, u, v)
    return {
        "vertices": n,
        "edges": m,
        "density": 2 * m / (n * (n - 1)) if n > 1 else None,
        "degree_mean": details["mean"],
        "degree_min": details["min"],
        "degree_median": details["median"],
        "degree_max": details["max"],
        **details["percentiles"],
        "degree_histogram": details["histogram"],
        "vertex_labels": distribution(labels[ids]),
        "edge_labels": distribution(edges[:, 2]),
        "isolates": int((degree == 0).sum()),
        "isolate_rate": float((degree == 0).mean()),
        "components": count,
        "largest_component": largest,
        "largest_component_share": largest / n,
        "full_top_1pct_vertices": len(hubs),
        "retained_full_top_1pct_vertices": len(np.intersect1d(ids, hubs, assume_unique=True)),
    }


def write_graph(path: Path, ids: np.ndarray, labels: np.ndarray, edges: np.ndarray) -> None:
    with path.open("xb") as output:
        for vertex in ids.tolist():
            output.write(f"v {vertex} {labels[vertex]}\n".encode())
        for u, v, label in edges.tolist():
            output.write(f"e {u} {v} {label}\n".encode())


def validate_graph(path: Path, ids: np.ndarray, labels: np.ndarray, edges: np.ndarray) -> None:
    """Reparse every emitted row and compare with expected source-derived sequences."""
    with path.open("rb") as stream:
        rows = lines(stream)
        for vertex in ids.tolist():
            if record(next(rows, b""), static=True) != (b"v", (vertex, int(labels[vertex]))):
                raise ValueError(f"Exported vertex or original label mismatch at ID {vertex}")
        for index, edge in enumerate(edges.tolist(), 1):
            if record(next(rows, b""), static=True) != (b"e", tuple(edge)):
                raise ValueError(f"Exported induced edge mismatch at sample row {index}")
        if next(rows, None) is not None:
            raise ValueError("Unexpected records at end of sample graph")
