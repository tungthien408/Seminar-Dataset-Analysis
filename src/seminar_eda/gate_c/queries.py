"""Inventory original NewSP queries and derive graph and contract features."""

from collections import Counter
from hashlib import sha256
from io import BytesIO
from math import comb
from pathlib import PurePosixPath
from zipfile import ZipFile

from seminar_eda.gate_b import newsp


def edge_connectivity(vertices: dict, edges: dict) -> int:
    """Compute an exact global minimum cut for a small simple undirected query."""
    weights = {v: Counter() for v in vertices}
    for u, v in edges:
        weights[u][v] += 1
        weights[v][u] += 1
    best = len(edges)
    while len(weights) > 1:
        active = set(weights)
        connection = Counter()
        previous = None
        while active:
            vertex = max(active, key=lambda v: (connection[v], -v))
            active.remove(vertex)
            if not active:
                best = min(best, connection[vertex])
                if not best:
                    return 0
                for other, value in weights[vertex].items():
                    if other != previous:
                        weights[previous][other] += value
                        weights[other][previous] += value
                    del weights[other][vertex]
                del weights[vertex]
                break
            for other, value in weights[vertex].items():
                connection[other] += value
            previous = vertex
    return best


def query_profile(records: list, trailing: int, max_vertices: int) -> dict:
    vertices = {}
    edges = {}
    invalid_lines = []
    duplicate_vertices = repeated_pairs = self_loops = early_edges = 0
    vertex_records = edge_records = 0
    for index, item in enumerate(records, 1):
        if item is None:
            invalid_lines.append(index)
            continue
        operation, args = item
        if operation == b"v":
            vertex_records += 1
            v, label = args
            duplicate_vertices += v in vertices
            vertices.setdefault(v, label)
        else:
            edge_records += 1
            u, v, label = args
            key = tuple(sorted((u, v)))
            self_loops += u == v
            early_edges += u not in vertices or v not in vertices
            repeated_pairs += key in edges
            edges.setdefault(key, label)
    n, m = len(vertices), len(edges)
    valid = n > 0 and not any(
        (invalid_lines, duplicate_vertices, repeated_pairs, self_loops, early_edges)
    )
    degrees = Counter(dict.fromkeys(vertices, 0))
    neighbours = {v: set() for v in vertices}
    components = 0
    cut = None
    topology = "unknown_unsupported"
    if valid:
        for u, v in edges:
            degrees.update((u, v))
            neighbours[u].add(v)
            neighbours[v].add(u)
        unseen = set(vertices)
        while unseen:
            components += 1
            stack = [unseen.pop()]
            while stack:
                reached = neighbours[stack.pop()] & unseen
                unseen.difference_update(reached)
                stack.extend(reached)
        if components > 1:
            topology = "disconnected"
        elif m == n - 1:
            topology = "tree"
        else:
            topology = "sparse_cyclic" if 2 * m <= 3 * n else "dense_cyclic"
        if 1 < n <= max_vertices and components == 1:
            cut = edge_connectivity(vertices, edges)
    return {
        "schema": "newsp_labeled",
        "valid_simple": valid,
        "lines": len(records) + trailing,
        "trailing_blank_lines": trailing,
        "invalid_syntax_lines": invalid_lines,
        "duplicate_vertices": duplicate_vertices,
        "repeated_pairs": repeated_pairs,
        "self_loops": self_loops,
        "undeclared_at_edge_line": early_edges,
        "vertices": n,
        "vertex_records": vertex_records,
        "edge_records": edge_records,
        "edges": m,
        "vertex_labels": dict(Counter(vertices.values())),
        "edge_labels": dict(Counter(edges.values())),
        "vertex_label_types": len(set(vertices.values())),
        "edge_label_types": len(set(edges.values())),
        "dense_zero_based_ids": all(v in vertices for v in range(n)),
        "degree_histogram": dict(Counter(degrees.values())) if valid else None,
        "max_degree": max(degrees.values()) if valid else None,
        "density": 2 * m / (n * (n - 1)) if valid and n > 1 else None,
        "components": components if valid else None,
        "cycle_rank": m - n + components if valid else None,
        "topology": topology,
        "edge_connectivity": cut,
        "e2_structural_k_max": cut - 1 if cut is not None else None,
        "e2_query_structure": "PASS_K0" if cut else "UNVERIFIED_OR_OUTSIDE_CONTRACT",
        "theoretical_edge_deletion_subsets_k1": 1 + comb(m, 1) if cut and cut > 1 else None,
        "theoretical_edge_deletion_subsets_k2": (
            1 + comb(m, 1) + comb(m, 2) if cut and cut > 2 else None
        ),
    }


def inspect_queries(archive: ZipFile, names: list[str], max_vertices: int) -> dict:
    profiles = []
    for index, name in enumerate(sorted(names)):
        path = PurePosixPath(name)
        group = path.parts[path.parts.index("Nquery") + 1] if len(path.parts) > 3 else "."
        digest = None
        with archive.open(name) as stream:
            if archive.getinfo(name).file_size > 128 * 1024:
                profile = {"schema": "file_size_budget", "topology": "unknown_unsupported"}
            else:
                raw = stream.read()
                digest = sha256(raw).hexdigest()
                if group == "staticCaseStudyQuery":
                    profile = _legacy_profile(raw)
                else:
                    records, trailing = newsp.query_records(BytesIO(raw))
                    profile = query_profile(records, trailing, max_vertices)
        profiles.append(
            {
                "query_id": name.removeprefix("netflow/Nquery/"),
                "path": name,
                "group": group,
                "member_sha256": digest,
                "gate_b2_first_12": index < newsp.QUERY_LIMIT,
                **profile,
            }
        )
    return {
        "queries": profiles,
        "groups": dict(Counter(row["group"] for row in profiles)),
        "topologies": dict(Counter(row["topology"] for row in profiles)),
        "data_quality": "MIXED_SCHEMAS_OR_ISSUES"
        if any(not row.get("valid_simple") for row in profiles)
        else "PASS_IN_SCOPE",
        "scope": "all Nquery ZIP members; unsupported retained",
        "classification": "connected acyclic; cyclic average degree ≤3 vs >3 (RapidFlow §6.1)",
    }


def _legacy_profile(raw: bytes) -> dict:
    """Inventory the documented legacy layout without imputing edge labels."""
    source = raw.splitlines()
    header = source[0].split() if source else []
    declared = (
        [int(value) for value in header[1:]]
        if (
            len(header) == 3
            and header[0] == b"t"
            and all(v.isdigit() and len(v) <= 10 for v in header[1:])
        )
        else [None, None]
    )
    last = len(source)
    while last > 1 and not source[last - 1].strip():
        last -= 1
    invalid = [] if declared[0] is not None else [1]
    vertex_records = edge_records = 0
    for number, line in enumerate(source[1:last], 2):
        tokens = line.split()
        if len(tokens) == 4 and tokens[0] == b"v" and all(t.isdigit() for t in tokens[1:]):
            vertex_records += 1
        elif len(tokens) == 3 and tokens[0] == b"e" and all(t.isdigit() for t in tokens[1:]):
            edge_records += 1
        else:
            invalid.append(number)
    return {
        "schema": "legacy_unlabeled_edges",
        "topology": "unknown_unsupported",
        "source_reported_vertices": declared[0],
        "source_reported_edges": declared[1],
        "vertex_records": vertex_records,
        "edge_records": edge_records,
        "invalid_syntax_lines": invalid,
        "trailing_blank_lines": len(source) - last,
        "header_counts_match": declared == [vertex_records, edge_records],
        "blocker": "Legacy header and vertex degree field; edge labels not supplied",
    }
