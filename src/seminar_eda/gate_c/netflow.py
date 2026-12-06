"""NewSP source-order stream statistics and independent, tracked-pair replay."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from seminar_eda.gate_b import newsp
from seminar_eda.gate_b.records import lines

from .graph import degree_summary, read_profile
from .queries import inspect_queries


def inspect(path: Path, stage: str, config: dict, maximum: int) -> dict:
    with ZipFile(path) as archive:
        inventory, named, queries = newsp._inventory(archive, maximum)
        if stage == "C2":
            with archive.open(named[newsp.INIT_NAME]) as stream:
                payload = read_profile(stream, config, snap=False)
            payload["archive_other_files"] = [
                row for row in inventory if row["role"] == "other" and not row["name"].endswith("/")
            ]
            return payload
        if stage == "C4":
            return inspect_queries(archive, queries, config["max_query_vertices"])
        streams = {}
        digests = {}
        for name in sorted(named.keys() & newsp.STREAM_NAMES):
            with archive.open(named[name]) as stream:
                digest = sha256()
                records = []
                seen = 0
                for seen, line in enumerate(lines(stream), 1):
                    digest.update(line)
                    if seen <= config["max_updates_per_file"]:
                        records.append(newsp.record(line, static=False))
                scope = "complete_file" if seen == len(records) else "prefix"
                streams[name] = (records, scope)
                digests[name] = digest.hexdigest()
        vertices, initial, counts, degrees, g0_hash = _initial_state(
            archive, named[newsp.INIT_NAME], streams
        )
        return {
            "streams": {
                name: {
                    **stream_profile(parsed, scope, vertices, initial, counts, degrees),
                    "member_sha256": digests[name],
                }
                for name, (parsed, scope) in streams.items()
            },
            "g0_member_sha256": g0_hash,
            "missing_streams": sorted(newsp.STREAM_NAMES - streams.keys()),
            "initial_records": counts,
            "origin": "Author-distributed scenarios; the NewSP paper describes the last 10,000 NetFlow edges for insertions (VII-A.1). Mixed stream construction and trace timestamps unverified.",
            "time_unit": "source record index; no timestamp",
            "independent_g0": True,
        }


def _initial_state(archive: ZipFile, member: str, streams: dict) -> tuple:
    watched = {
        tuple(sorted(value[1][:2]))
        for parsed, _ in streams.values()
        for value in parsed
        if value and value[0] in (b"e", b"-e")
    }
    endpoints = {u for key in watched for u in key}
    degrees = dict.fromkeys(endpoints, 0)
    vertices = {}
    initial = {}
    counts = Counter(
        dict.fromkeys(("edge_records", "invalid", "ambiguous", "loops", "ordering"), 0)
    )
    digest = sha256()
    with archive.open(member) as stream:
        for line in lines(stream):
            digest.update(line)
            value = newsp.record(line, static=True)
            if value is None:
                counts["invalid"] += 1
            elif value[0] == b"v":
                u, label = value[1]
                if u in endpoints:
                    counts["ambiguous"] += u in vertices
                    vertices[u] = label
            else:
                u, v, label = value[1]
                counts["edge_records"] += 1
                if u in degrees:
                    degrees[u] += 1
                if v in degrees:
                    degrees[v] += 1
                key = (u, v) if u <= v else (v, u)
                if key in watched:
                    counts["loops"] += u == v
                    counts["ordering"] += u not in vertices or v not in vertices
                    counts["ambiguous"] += key in initial
                    initial[key] = label
    return vertices, initial, dict(counts), degrees, digest.hexdigest()


def stream_profile(
    parsed: list,
    scope: str,
    vertices: dict,
    initial: dict,
    counts: dict,
    degrees: dict,
) -> dict:
    blocked = any(value for key, value in counts.items() if key != "edge_records")
    replay = newsp._replay(parsed, scope, vertices, initial, blocked)
    hits = Counter()
    pair_counts = Counter()
    labels = Counter()
    signatures = Counter()
    changes = [{"index": 0, "edge_records_after": counts["edge_records"]}]
    new_ids = set()
    edge_total = counts["edge_records"]
    for index, item in enumerate(parsed, 1):
        if not item:
            continue
        op, values = item
        if op == b"v":
            new_ids.add(values[0])
        if op not in (b"e", b"-e"):
            continue
        u, v, label = values
        hits.update((u, v))
        pair_counts[tuple(sorted((u, v)))] += 1
        labels[(op.decode(), label)] += 1
        if u in vertices and v in vertices:
            first, second = sorted((vertices[u], vertices[v]))
            signatures[f"{first}:{second}:{label}"] += 1
        if index <= replay["replay_applied"]:
            edge_total += 1 if op == b"e" else -1
            if index % 250 == 0 or index == replay["replay_applied"]:
                changes.append({"index": index, "edge_records_after": edge_total})
    endpoints = [vertex for vertex in sorted(hits) if vertex in vertices]
    endpoint_degree = np.asarray([degrees[v] for v in endpoints], dtype=np.int64)
    ops = replay["operation_counts"]
    edge_ops = ops.get("e", 0) + ops.get("-e", 0)
    hub_cut = degree_summary(endpoint_degree, np.asarray(endpoints))["percentiles"]["P99"]
    known_hits = sum(hits[v] for v in endpoints)
    return {
        **replay,
        "edge_insertion_fraction": ops.get("e", 0) / edge_ops if edge_ops else None,
        "edge_deletion_fraction": ops.get("-e", 0) / edge_ops if edge_ops else None,
        "unique_endpoints": len(hits),
        "edge_endpoint_ids_absent_in_g0": len(hits) - len(endpoints),
        "vertex_insertion_ids": len(new_ids),
        "unique_pairs": len(pair_counts),
        "pairs_updated_more_than_once": sum(value > 1 for value in pair_counts.values()),
        "pair_update_frequency": dict(Counter(pair_counts.values())),
        "edge_label_operations": [
            {"op": op, "label": label, "count": count}
            for (op, label), count in sorted(labels.items())
        ],
        "update_label_signatures": dict(signatures),
        "g0_degree_unique_endpoints": degree_summary(endpoint_degree, np.asarray(endpoints)),
        "g0_endpoint_degree_weighted_hits": dict(_degree_hits(endpoints, degrees, hits)),
        "endpoint_hub_threshold_p99_in_touched_vertices": hub_cut,
        "known_endpoint_hits_at_or_above_touched_p99_fraction": (
            sum(hits[v] for v in endpoints if degrees[v] >= hub_cut) / known_hits
            if known_hits
            else None
        ),
        "edge_count_trajectory": changes if not blocked else [],
    }


def _degree_hits(endpoints: list, degrees: dict, hits: Counter) -> Counter:
    counts = Counter()
    for vertex in endpoints:
        counts[degrees[vertex]] += hits[vertex]
    return counts
