"""Inspect NewSP's graph, independent update streams and query files in ZIP."""

from collections import Counter
from collections.abc import Iterable
from hashlib import file_digest, sha256
from itertools import islice
from pathlib import Path, PurePosixPath
from typing import BinaryIO
from zipfile import ZipFile

from .records import count_row, lines

INIT_NAME = "Ndata.graph"
STREAM_NAMES = {"Ninsertion.graph"} | {f"Ndeletion{i}.graph" for i in (10, 20, 30, 40, 50)}
ARITY = {b"v": 2, b"-v": 2, b"e": 3, b"-e": 3}
QUERY_LIMIT = 12
LABEL_LIMIT = 4096


def record(line: bytes, *, static: bool) -> tuple[bytes, tuple[int, ...]] | None:
    fields = line.split()
    if not fields:
        return None
    op, *arguments = fields
    arity = ARITY.get(op)
    if arity != len(arguments) or (static and op.startswith(b"-")):
        return None
    if any(not token.isdigit() or len(token) > 10 for token in arguments):
        return None
    values = tuple(map(int, arguments))
    return (op, values) if all(value <= 2**32 - 1 for value in values) else None


def _edge(u: int, v: int) -> tuple[int, int]:
    return (u, v) if u <= v else (v, u)


def _parse_query_lines(raw_lines: Iterable[bytes]) -> tuple[list, int]:
    """Accept whitespace after the final query record, keeping physical line positions."""
    records = []
    pending_blanks = 0
    for line in raw_lines:
        if not line.strip():
            pending_blanks += 1
            continue
        records.extend([None] * pending_blanks)
        pending_blanks = 0
        records.append(record(line, static=True))
    return records, pending_blanks


def query_records(stream: BinaryIO) -> tuple[list, int]:
    return _parse_query_lines(lines(stream))


def _bounded_query_prefix(stream: BinaryIO, limit: int) -> tuple[list, str]:
    records, trailing = _parse_query_lines(islice(lines(stream), limit))
    if stream.read(1):
        records.extend([None] * trailing)
        return records, "prefix"
    return records, "complete_file"


def _prefix(archive: ZipFile, member: str, limit: int, *, static: bool) -> tuple[list, str]:
    with archive.open(member) as stream:
        parsed = [record(line, static=static) for line in islice(lines(stream), limit)]
        return parsed, "prefix" if stream.read(1) else "complete_file"


def _static_quality(records: list, scope: str) -> dict:
    vertices = {}
    edges = set()
    vertex_labels = Counter()
    edge_labels = Counter()
    counts = dict(
        invalid_syntax=0,
        duplicate_vertices=0,
        repeated_pairs=0,
        self_loops=0,
        undeclared_endpoint_edges=0,
    )
    for value in records:
        if value is None:
            counts["invalid_syntax"] += 1
            continue
        kind, fields = value
        if kind == b"v":
            vertex, label = fields
            counts["duplicate_vertices"] += vertex in vertices
            vertices.setdefault(vertex, label)
            vertex_labels[label] += 1
            continue
        u, v, label = fields
        key = _edge(u, v)
        counts["self_loops"] += u == v
        counts["undeclared_endpoint_edges"] += u not in vertices or v not in vertices
        counts["repeated_pairs"] += key in edges
        edges.add(key)
        edge_labels[label] += 1
    return {
        **counts,
        "lines_checked": len(records),
        "scope": scope,
        "vertex_label_records": dict(sorted(vertex_labels.items())),
        "edge_label_records": dict(sorted(edge_labels.items())),
    }


def _initial_projection(archive: ZipFile, member: str, streams: dict) -> tuple[dict, dict, dict]:
    watched_edges = set()
    for parsed, _scope in streams.values():
        for value in parsed:
            if value is not None and value[0] in {b"e", b"-e"}:
                watched_edges.add(_edge(*value[1][:2]))
    watched_vertices = {vertex for key in watched_edges for vertex in key}
    vertices = {}
    edges = {}
    vertex_labels = Counter()
    edge_labels = Counter()
    counts = dict(
        additional_vertex_label_records=0,
        additional_edge_label_records=0,
        invalid_syntax=0,
        ambiguous_vertices=0,
        ambiguous_edges=0,
        undeclared_endpoint_tracked=0,
        self_loops_tracked=0,
        vertex_records=0,
        edge_records=0,
    )
    with archive.open(member) as stream:
        for line in lines(stream):
            value = record(line, static=True)
            if value is None:
                counts["invalid_syntax"] += 1
                continue
            kind, fields = value
            if kind == b"v":
                counts["vertex_records"] += 1
                u, label = fields
                if label in vertex_labels or len(vertex_labels) < LABEL_LIMIT:
                    vertex_labels[label] += 1
                else:
                    counts["additional_vertex_label_records"] += 1
                if u in watched_vertices:
                    counts["ambiguous_vertices"] += u in vertices
                    vertices[u] = label
            else:
                counts["edge_records"] += 1
                u, v, label = fields
                if label in edge_labels or len(edge_labels) < LABEL_LIMIT:
                    edge_labels[label] += 1
                else:
                    counts["additional_edge_label_records"] += 1
                key = _edge(u, v)
                if key in watched_edges:
                    counts["ambiguous_edges"] += key in edges
                    counts["undeclared_endpoint_tracked"] += u not in vertices or v not in vertices
                    counts["self_loops_tracked"] += u == v
                    edges[key] = label
    return (
        vertices,
        edges,
        {
            **counts,
            "vertex_label_records": dict(sorted(vertex_labels.items())),
            "edge_label_records": dict(sorted(edge_labels.items())),
        },
    )


def _replay(parsed: list, scope: str, vertices: dict, initial: dict, blocked: bool) -> dict:
    operations = Counter(value[0].decode("ascii") for value in parsed if value is not None)
    result = {
        "scope": scope,
        "lines_checked": len(parsed),
        "syntax_errors": parsed.count(None),
        "operation_counts": dict(sorted(operations.items())),
        "replay_applied": 0,
        "first_unapplied_line": None,
        "reason": None,
        "tracked_final_state_sha256": None,
    }
    if blocked:
        return {**result, "replay_status": "unavailable", "reason": "ambiguous_initial_projection"}
    if not parsed:
        return {**result, "replay_status": "skipped", "reason": "empty_stream"}
    edges = initial.copy()
    keys = set()
    for index, value in enumerate(parsed, start=1):
        reason = None
        if value is None:
            reason = "invalid_record"
        elif value[0] in {b"v", b"-v"}:
            reason = "vertex_operation_not_replayed"
        else:
            op, (u, v, label) = value
            key = _edge(u, v)
            keys.add(key)
            if u == v or u not in vertices or v not in vertices:
                reason = "invalid_endpoint"
            elif op == b"e":
                if key in edges:
                    reason = "edge_already_present"
                else:
                    edges[key] = label
            elif key not in edges or edges[key] != label:
                reason = "edge_missing_or_wrong_label"
            else:
                del edges[key]
        if reason:
            return {
                **result,
                "replay_status": "unavailable" if reason.startswith("vertex_") else "failed",
                "first_unapplied_line": index,
                "reason": reason,
            }
        result["replay_applied"] += 1
    digest = sha256()
    for u, v in sorted(keys):
        label = edges.get((u, v))
        digest.update(f"{u}\t{v}\t{label if label is not None else 'absent'}\n".encode())
    return {
        **result,
        "replay_status": "success",
        "state_key_count": len(keys),
        "tracked_final_state_sha256": digest.hexdigest(),
    }


def _inventory(archive: ZipFile, maximum: int) -> tuple[list, dict, list]:
    members = archive.infolist()
    if len(members) > 8192 or sum(m.file_size for m in members) > maximum:
        raise ValueError("NewSP archive exceeds member or decompressed byte budget")
    inventory = []
    named = {}
    queries = []
    seen = set()
    for member in members:
        path = PurePosixPath(member.filename)
        if path.is_absolute() or ".." in path.parts or member.filename in seen:
            raise ValueError("Unsafe or duplicate ZIP member")
        seen.add(member.filename)
        role = "other"
        if not member.is_dir() and path.parent.name == "data_graph":
            if path.name in {INIT_NAME, *STREAM_NAMES}:
                if path.name in named:
                    raise ValueError("Ambiguous NewSP graph or stream name")
                named[path.name] = member.filename
                role = "G0" if path.name == INIT_NAME else "S"
        if not member.is_dir() and "Nquery" in path.parts:
            queries.append(member.filename)
            role = "Q"
        inventory.append({"name": member.filename, "bytes": member.file_size, "role": role})
    if INIT_NAME not in named or "Ninsertion.graph" not in named:
        raise ValueError("NewSP G0 or insertion stream is missing")
    return inventory, named, queries


def inspect(
    path: Path, limit: int, maximum: int, member_digests: dict[str, str]
) -> tuple[dict, list[dict]]:
    with ZipFile(path) as archive:
        inventory, named, queries = _inventory(archive, maximum)
        for name, expected in member_digests.items():
            with archive.open(named[name]) as stream:
                if file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(f"NewSP member SHA-256 mismatch: {name}")
        g0 = _static_quality(*_prefix(archive, named[INIT_NAME], limit, static=True))
        streams = {
            name: _prefix(archive, named[name], limit, static=False)
            for name in sorted(named.keys() & STREAM_NAMES)
        }
        selected_queries = sorted(queries)[:QUERY_LIMIT]
        legacy_queries = [
            name for name in sorted(queries) if "staticCaseStudyQuery" in PurePosixPath(name).parts
        ]
        verified_queries = {}
        for name in selected_queries:
            if name in legacy_queries:
                continue
            with archive.open(name) as stream:
                records, scope = _bounded_query_prefix(stream, limit)
            verified_queries[name] = _static_quality(records, scope)
        vertices, initial, counts = _initial_projection(archive, named[INIT_NAME], streams)
        blocked = any(
            counts[key]
            for key in (
                "invalid_syntax",
                "ambiguous_vertices",
                "ambiguous_edges",
                "undeclared_endpoint_tracked",
                "self_loops_tracked",
            )
        )
        stream_reports = {
            name: _replay(parsed, scope, vertices, initial, blocked)
            for name, (parsed, scope) in streams.items()
        }
    rows = [
        count_row("archive", "query_members", len(queries), "files"),
        count_row("archive", "stream_members", len(stream_reports), "files"),
        count_row("G0/whole_file", "vertex_records", counts["vertex_records"]),
        count_row("G0/whole_file", "edge_records", counts["edge_records"]),
    ]
    for metric in (
        "lines_checked",
        "invalid_syntax",
        "self_loops",
        "repeated_pairs",
        "undeclared_endpoint_edges",
    ):
        rows.append(count_row(f"G0/{g0['scope']}", metric, g0[metric]))
    for name, report in stream_reports.items():
        rows.append(
            count_row(f"{name}/{report['scope']}", "lines_checked", report["lines_checked"])
        )
        rows.append(
            count_row(f"{name}/{report['scope']}", "syntax_errors", report["syntax_errors"])
        )
        rows.append(
            count_row(f"{name}/{report['scope']}", "replay_applied", report["replay_applied"])
        )
    return {
        "members": inventory,
        "g0": g0,
        "g0_streaming_scan": counts,
        "streams": stream_reports,
        "queries_checked": verified_queries,
        "query_files_legacy_format_from_team_manifest": legacy_queries,
        "stream_members_not_found": sorted(STREAM_NAMES - named.keys()),
        "update_time": "record_order_only",
    }, rows
