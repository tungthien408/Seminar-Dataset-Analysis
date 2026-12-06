"""Lock original queries and validate complete, independent NewSP streams."""

import shutil
from array import array
from collections import Counter, defaultdict, deque
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from seminar_eda.checkpoint import sha256_file
from seminar_eda.gate_b import newsp
from seminar_eda.gate_b.records import lines
from seminar_eda.gate_c.graph import CHUNK, GraphScan
from seminar_eda.gate_c.queries import inspect_queries

INSERTION = "Ninsertion.graph"
DELETION = "Ndeletion50.graph"
UPDATE_COUNT = 10_000
LABELS = (0, 1, 2)
STRATUM = ("vertices", "edges", "topology", "edge_connectivity")


def select_queries(profiles: list[dict], per_label: int, seed: int) -> tuple[list[dict], dict]:
    """Round-robin through shared strata, then fill any shortfalls within each label."""
    strata = {label: defaultdict(deque) for label in LABELS}

    def priority(row: dict) -> str:
        return sha256(f"{seed}:{row['path']}".encode()).hexdigest()

    for row in sorted(profiles, key=lambda row: (priority(row), row["path"])):
        if (
            row.get("e2_query_structure") == "PASS_K0"
            and row["dense_zero_based_ids"]
            and set(row["edge_labels"]) in ({0}, {1}, {2})
        ):
            label = next(iter(row["edge_labels"]))
            key = tuple(row[field] for field in STRATUM)
            strata[label][key].append(row)
    eligible = {label: sum(map(len, groups.values())) for label, groups in strata.items()}
    shared = sorted(set.intersection(*(set(groups) for groups in strata.values())))
    selected = []
    rounds = 0
    while rounds < per_label:
        active = [key for key in shared if all(strata[label][key] for label in LABELS)]
        if not active:
            break
        for key in active[: per_label - rounds]:
            for label in LABELS:
                selected.append((label, strata[label][key].popleft(), True))
            rounds += 1
    for label, groups in strata.items():
        remaining = sorted(
            (row for rows in groups.values() for row in rows),
            key=lambda row: (priority(row), row["path"]),
        )
        for row in remaining[: per_label - rounds]:
            selected.append((label, row, False))

    queries = [
        {
            "selection_index": index,
            "query_id": row["query_id"],
            "path": row["path"],
            "member_sha256": row["member_sha256"],
            "edge_label": label,
            **{field: row[field] for field in STRATUM},
            "k_max": row["edge_connectivity"] - 1,
            "matched_stratum": matched,
            "vertex_label_histogram": dict(row["vertex_labels"]),
            "edge_label_histogram": dict(row["edge_labels"]),
        }
        for index, (label, row, matched) in enumerate(selected, 1)
    ]
    return queries, {
        "policy": "Round-robin in sorted shared (vertices, edges, topology, min-cut) strata, "
        "then fill from each label by SHA-256(seed:path).",
        "seed": seed,
        "target_per_label": per_label,
        "eligible_by_label": eligible,
        "selected_by_label": {
            label: sum(q["edge_label"] == label for q in queries) for label in LABELS
        },
        "matched_triplets": rounds,
        "corpus_members": len(profiles),
        "limitations": (
            "Equal strata across all three labels. Internal topology and vertex-label patterns may differ."
            if rounds == per_label
            else "Insufficient shared strata or members to match every query. Selection and strata are recorded."
        ),
    }


def _scan_graph(path: Path, watched: set[tuple[int, int]]) -> tuple[dict, dict, array]:
    # Full duplicate QC uses compact keys, and replay needs only updated pairs.
    graph = GraphScan(directed=False, edge_limit=8_000_000, vertex_limit=5_000_000)
    labels = array("I")
    tracked = {}
    with path.open("rb") as stream:
        for i, line in enumerate(lines(stream), 1):
            item = newsp.record(line, static=True)
            if item is None:
                raise ValueError(f"G0 invalid syntax at record {i}")
            op, values = item
            if op == b"v":
                vertex, label = values
                if graph.keys or vertex != len(labels):
                    raise ValueError(f"G0 requires dense ordered declarations at record {i}")
                graph.vertex(vertex, label)
                labels.append(label)
            else:
                u, v, label = values
                if u == v or max(u, v) >= len(labels):
                    raise ValueError(f"G0 loop or undeclared endpoint at record {i}")
                graph.edge(u, v, label)
                key = newsp._edge(u, v)
                if key in watched:
                    tracked[key] = label
    if not labels or not graph.keys:
        raise ValueError("G0 is empty")
    keys = np.frombuffer(graph.keys, dtype=np.uint64)
    keys.sort()
    for start in range(1, len(keys), CHUNK):
        stop = start + CHUNK
        if np.any(keys[start:stop] == keys[start - 1 : min(stop, len(keys)) - 1]):
            raise ValueError("G0 contains duplicate undirected endpoint pairs")
    return (
        {
            "status": "SUCCESS",
            "vertices": len(labels),
            "edges": len(keys),
            "edge_labels": dict(sorted(graph.edge_labels.items())),
            "vertex_labels": dict(sorted(graph.vertex_labels.items())),
            "method": "Full syntax, ordered dense IDs, simple undirected edge QC",
        },
        tracked,
        labels,
    )


def inspect_archive(
    path: Path,
    work: Path,
    config: dict,
    max_expanded_bytes: int,
    *,
    expected_updates: int = UPDATE_COUNT,
) -> dict:
    with ZipFile(path) as archive:
        _, members, query_paths = newsp._inventory(archive, max_expanded_bytes)
        profiles = inspect_queries(archive, query_paths, 128)["queries"]
        queries, selection = select_queries(
            profiles, config["queries_per_label"], config["selection_seed"]
        )
        payload = {"queries": queries, "selection": selection, "streams": {}, "g0": {}}
        for row in queries:
            query = work / f"q-{row['selection_index']:02}.graph"
            with query.open("xb") as output:
                output.write(archive.read(row["path"]))
            if sha256_file(query) != row["member_sha256"]:
                raise ValueError(f"Selected Q digest mismatch: {row['path']}")
        if shutil.disk_usage(work).free < max_expanded_bytes + config["disk_reserve_mib"] * 2**20:
            payload["g0"] = {"status": "BLOCKED", "reason": "Insufficient staging disk"}
            return payload

        stream_names = [INSERTION]
        if config["deletion_queries_per_label"]:
            stream_names.append(DELETION)
        parsed = {}
        watched = set()
        for name in stream_names:
            if name not in members:
                payload["streams"][name] = {"status": "BLOCKED", "reason": "Missing archive member"}
                continue
            metadata = payload["streams"][name] = {"member": members[name]}
            try:
                if archive.getinfo(members[name]).file_size > 4 * 2**20:
                    raise ValueError("Stream exceeds staging byte budget")
                raw = archive.read(members[name])
                with (work / name).open("xb") as output:
                    output.write(raw)
                records = [newsp.record(line, static=False) for line in raw.splitlines()]
                metadata.update(sha256=sha256(raw).hexdigest(), records=len(records))
                if len(records) != expected_updates or any(
                    row is None or row[0] not in ({b"e"} if name == INSERTION else {b"e", b"-e"})
                    for row in records
                ):
                    raise ValueError(f"Expected {expected_updates:,} source-order edge updates")
                parsed[name] = records
                watched.update(newsp._edge(*row[1][:2]) for row in records)
            except ValueError as error:
                metadata.update(status="FAILED", reason=str(error))

        g0 = work / newsp.INIT_NAME
        with archive.open(members[newsp.INIT_NAME]) as source, g0.open("xb") as target:
            shutil.copyfileobj(source, target)
        try:
            graph, tracked, labels = _scan_graph(g0, watched)
        except ValueError as error:
            payload["g0"] = {"status": "FAILED", "reason": str(error)}
            return payload
        payload["g0"] = {
            **graph,
            "member": members[newsp.INIT_NAME],
            "sha256": sha256_file(g0),
            "bytes": g0.stat().st_size,
        }
        vertices = {u: labels[u] for u in {v for pair in watched for v in pair} if u < len(labels)}
        for name, records in parsed.items():
            metadata = payload["streams"][name]
            replay = newsp._replay(records, "complete_file", vertices, tracked, False)
            metadata.update(
                replay=replay,
                label_operations=[
                    {"operation": op.decode(), "edge_label": label, "updates": count}
                    for (op, label), count in sorted(
                        Counter((op, args[2]) for op, args in records).items()
                    )
                ],
                status="SUCCESS" if replay["replay_status"] == "success" else "FAILED",
                reason=replay["reason"],
            )
        payload["coverage"] = coverage_rows(queries, parsed, config["bin_updates"])
    return payload


def coverage_rows(queries: list[dict], streams: dict, bin_updates: int) -> list[dict]:
    rows = []
    for stream, records in streams.items():
        intervals = [("whole_stream", 0, len(records))]
        intervals.extend(
            ("bin", start, min(start + bin_updates, len(records)))
            for start in range(0, len(records), bin_updates)
        )
        for scope, start, stop in intervals:
            chunk = records[start:stop]
            counts = Counter((op, label) for op, (_, _, label) in chunk)
            for query in queries:
                label = query["edge_label"]
                insertions, deletions = counts[b"e", label], counts[b"-e", label]
                rows.append(
                    {
                        "stream": stream,
                        "scope": scope,
                        "query_id": query["query_id"],
                        "edge_label": label,
                        "first_update": start + 1,
                        "last_update": start + len(chunk),
                        "updates": len(chunk),
                        "compatible_updates": insertions + deletions,
                        "compatible_insertions": insertions,
                        "compatible_deletions": deletions,
                        "method": "edge_label_only",
                    }
                )
    return rows
