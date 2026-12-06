"""Read SNB SF0.1 snapshot tables and the versioned Interactive v1 wire payloads."""

import tarfile
from array import array
from collections import Counter, defaultdict
from hashlib import file_digest, sha256
from pathlib import Path, PurePosixPath
from typing import BinaryIO

import numpy as np
import zstandard

from seminar_eda.gate_b.records import lines
from seminar_eda.gate_b.snb import STREAM_NAME, TABLE_SUFFIX, LimitedReader

from .graph import GraphScan

OPERATIONS = {
    1: ("AddPerson", 14, (0, 4, 5, 8), (11,), (12, 13)),
    2: ("AddPostLike", 3, (0, 1, 2), (), ()),
    3: ("AddCommentLike", 3, (0, 1, 2), (), ()),
    4: ("AddForum", 5, (0, 2, 3), (4,), ()),
    5: ("AddForumMembership", 3, (0, 1, 2), (), ()),
    6: ("AddPost", 12, (0, 2, 7, 8, 9, 10), (11,), ()),
    7: ("AddComment", 11, (0, 1, 5, 6, 7), (10,), ()),
    8: ("AddFriendship", 3, (0, 1, 2), (), ()),
}
PAIR_WIRE_TYPES = {
    2: ("Person", "Post"),
    3: ("Person", "Comment"),
    5: ("Forum", "Person"),
    8: ("Person", "Person"),
}
CREATION_TIME_POSITION = {1: 5, 2: 2, 3: 2, 4: 2, 5: 2, 6: 2, 7: 1, 8: 2}
GENERATOR = (
    "https://github.com/ldbc/ldbc_snb_datagen_hadoop/blob/v1.0.0/src/main/java/ldbc/snb/datagen/"
)


def _number(text: bytes) -> bool:
    return bool(text.isdigit() and len(text) <= 19 and int(text) < 2**63)


def _list(text: bytes) -> list[bytes]:
    return text.split(b";") if text else []


def _payload_valid(op: int, payload: list[bytes]) -> bool:
    _, arity, numeric, lists, pair_lists = OPERATIONS[op]
    if len(payload) != arity or not all(_number(payload[i]) for i in numeric):
        return False
    if any(not _number(token) for i in lists for token in _list(payload[i])):
        return False
    for i in pair_lists:
        for token in _list(payload[i]):
            fields = token.split(b",")
            if len(fields) != 2 or not all(map(_number, fields)) or len(fields[1]) != 4:
                return False
    if op == 7:
        left, right = payload[8:10]
        return (left == b"-1" and _number(right)) or (_number(left) and right == b"-1")
    return True


def updates(stream: BinaryIO, role: str) -> dict:
    digest = sha256()
    counts = Counter()
    edges = Counter()
    pair_records = Counter()
    issues = Counter()
    examples = defaultdict(list)
    event_min = event_max = dep_min = dep_max = previous = None
    rows = dep_zero = ties = after = descents = 0
    for rows, line in enumerate(lines(stream), 1):
        digest.update(line)
        fields = line.rstrip(b"\r\n").split(b"|")
        try:
            line.decode("utf-8")
        except UnicodeDecodeError:
            reason = "non_utf8"
        else:
            reason = None
            if len(fields) < 4 or not all(map(_number, fields[:3])):
                reason = "wire_header"
            else:
                event, dependency, op = map(int, fields[:3])
                event_min = event if event_min is None else min(event, event_min)
                event_max = event if event_max is None else max(event, event_max)
                dep_min = dependency if dep_min is None else min(dependency, dep_min)
                dep_max = dependency if dep_max is None else max(dependency, dep_max)
                descents += previous is not None and event < previous
                ties += previous == event
                dep_zero += dependency == 0
                after += dependency > event
                previous = event
                if op not in ({1} if role == "person" else range(2, 9)):
                    reason = "opcode_or_partition"
                else:
                    counts[OPERATIONS[op][0]] += 1
                    payload = fields[3:]
                    if not _payload_valid(op, payload):
                        reason = "payload_schema_" + OPERATIONS[op][0]
                    elif event != int(payload[CREATION_TIME_POSITION[op]]):
                        reason = "payload_event_time_mismatch"
                    else:
                        proposed_edges = {1: 1, 4: 1, 6: 3, 7: 3}.get(op, 1)
                        if op == 1:
                            proposed_edges += sum(len(_list(payload[i])) for i in (11, 12, 13))
                        elif op in (4, 6, 7):
                            proposed_edges += len(_list(payload[-1]))
                        edges[(OPERATIONS[op][0], proposed_edges)] += 1
                        if op in PAIR_WIRE_TYPES:
                            pair_records[(op, int(payload[0]), int(payload[1]))] += 1
        if reason:
            issues[reason] += 1
            if len(examples[reason]) < 5:
                examples[reason].append(rows)
    typed_endpoints = set()
    for op, first, second in pair_records:
        kind_a, kind_b = PAIR_WIRE_TYPES[op]
        typed_endpoints.update(((kind_a, first), (kind_b, second)))
    return {
        "physical_rows": rows,
        "operation_counts": dict(counts),
        "issues": dict(issues),
        "issue_line_examples": dict(examples),
        "wire_event_order_descents": descents,
        "adjacent_event_ties": ties,
        "event_ms_min": event_min,
        "event_ms_max": event_max,
        "dependency_ms_min": dep_min,
        "dependency_ms_max": dep_max,
        "dependency_zero_records": dep_zero,
        "dependency_after_event_records": after,
        "sha256": digest.hexdigest(),
        "valid_schema_rows": rows - sum(issues.values()),
        "proposed_edge_counts_per_operation": [
            {"operation": op, "edge_changes": n, "records": value}
            for (op, n), value in sorted(edges.items())
        ],
        "explicit_pair_operations": {
            "scope": "Valid AddPostLike, AddCommentLike, AddForumMembership and AddFriendship payloads only",
            "unique_typed_endpoint_ids": len(typed_endpoints),
            "unique_opcode_endpoint_pairs": len(pair_records),
            "repeated_opcode_endpoint_pairs": sum(records > 1 for records in pair_records.values()),
            "endpoint_degree_status": "UNAVAILABLE_UNTIL_TRANSACTION_REPLAY",
        },
        "graph_replay_status": "BLOCKED",
    }


def _archive(path: Path, maximum: int, *, read_graph: bool, read_updates: bool) -> dict:
    tables = {}
    event_files = {}
    metadata = {}
    members = set()
    with (
        path.open("rb") as raw,
        zstandard.ZstdDecompressor(max_window_size=128 * 1024 * 1024).stream_reader(raw) as stream,
        tarfile.open(fileobj=LimitedReader(stream, maximum), mode="r|") as tar,
    ):
        for member in tar:
            name = PurePosixPath(member.name)
            if (
                name.is_absolute()
                or ".." in name.parts
                or name in members
                or len(members) >= 4096
                or not (member.isfile() or member.isdir())
            ):
                raise ValueError("Unsafe, duplicate or excessive SNB members")
            members.add(name)
            if not member.isfile():
                continue
            event_file = STREAM_NAME.fullmatch(name.name)
            if event_file or name.name == "updateStream.properties":
                with tar.extractfile(member) as file:
                    if event_file:
                        if name.name in event_files:
                            raise ValueError("Ambiguous SNB stream name")
                        event_files[name.name] = (
                            updates(file, event_file[1])
                            if read_updates
                            else {"sha256": file_digest(file, "sha256").hexdigest()}
                        )
                    else:
                        if member.size > 65536 or metadata:
                            raise ValueError("Ambiguous SNB stream metadata")
                        metadata = dict(
                            line.decode().rstrip().split(":", 1)
                            for line in lines(file)
                            if b":" in line
                        )
            elif (
                read_graph
                and name.parent.name in {"static", "dynamic"}
                and TABLE_SUFFIX.search(name.name)
            ):
                with tar.extractfile(member) as file:
                    tables[str(name)] = _table(file, TABLE_SUFFIX.sub("", name.name))
    return {"tables": tables, "streams": event_files, "metadata": metadata}


def _table(file: BinaryIO, table: str) -> dict:
    columns = file.readline(65537).decode().rstrip("\r\n").split("|")
    id_columns = [i for i, col in enumerate(columns) if col == "id" or col.endswith(".id")]
    role = (
        "entity"
        if id_columns and columns[0] == "id"
        else ({1: "attribute", 2: "relationship"}.get(len(id_columns), "unsupported"))
    )
    id_columns = id_columns[:2]
    ids = [array("q") for _ in id_columns]
    malformed = 0
    rows = 0
    for rows, line in enumerate(lines(file), 1):
        values = line.rstrip(b"\r\n").split(b"|")
        try:
            line.decode()
        except UnicodeDecodeError:
            malformed += 1
            continue
        if len(values) != len(columns) or not all(_number(values[i]) for i in id_columns):
            malformed += 1
            continue
        for output, i in zip(ids, id_columns):
            output.append(int(values[i]))
    return {
        "table": table,
        "columns": columns,
        "role": role,
        "rows": rows,
        "malformed_rows": malformed,
        "ids": ids,
        "endpoint_types": [columns[i].removesuffix(".id").lower() for i in id_columns],
    }


def snapshot_profile(path: Path, maximum: int, config: dict) -> dict:
    tables = _archive(path, maximum, read_graph=True, read_updates=False)["tables"]
    ids_by_type = {}
    offsets = {}
    duplicates = 0
    cursor = 0
    graph = GraphScan(True, config["max_graph_edges"], config["max_graph_vertices"])
    for table in tables.values():
        if table["role"] != "entity":
            continue
        ids = np.frombuffer(table["ids"][0], dtype=np.int64)
        vertex_type = table["table"]
        if vertex_type in ids_by_type:
            raise ValueError("Multiple shards require the multi-partition SNB adapter")
        unique = np.unique(ids)
        duplicates += len(ids) - len(unique)
        ids_by_type[vertex_type] = unique
        offsets[vertex_type] = cursor
        for i in range(len(unique)):
            graph.vertex(cursor + i)
        cursor += len(unique)
    if not ids_by_type:
        raise ValueError("No SNB entities found")
    edge_labels = Counter()
    undeclared = 0
    unique_relations = repeated_records = 0
    relation_rows = 0
    for table in tables.values():
        if table["role"] != "relationship":
            continue
        pair_count, missing, unique = _count_relation(graph, table, ids_by_type, offsets)
        edge_labels[table["table"]] += pair_count
        relation_rows += table["rows"]
        table.update(
            valid_endpoint_records=pair_count,
            unresolved_endpoint_records=missing,
            unique_directed_endpoint_pairs=unique,
        )
        undeclared += missing
        unique_relations += unique
        repeated_records += pair_count - unique
    profile = graph.profile(has_vertex_records=True)
    misplaced = any(t["role"] == "unsupported" or t["malformed_rows"] for t in tables.values())
    profile.update(
        scope="complete_snapshot",
        direction="heterogeneous; in/out incidence follows source column order",
        method="Typed IDs, relation rows with resolved endpoints; no symmetrization or coalescing",
        vertex_records=sum(t["rows"] for t in tables.values() if t["role"] == "entity"),
        relationship_records=relation_rows,
        vertex_label_records={key: len(ids) for key, ids in ids_by_type.items()},
        edge_label_records=dict(edge_labels),
        source_record_unique_typed_relations=unique_relations,
        source_record_repeated_typed_relations=repeated_records,
        unresolved_endpoint_records=undeclared,
        duplicate_vertex_records=duplicates,
        data_quality="ISSUES"
        if any((undeclared, duplicates, repeated_records, misplaced))
        else "PASS_IN_SCOPE",
        density_unique_nonloop_pairs=None,
        density_status="NOT_APPLICABLE_MIXED_RELATION_DOMAINS",
        typed_hubs={
            direction: [_typed_hub(row, ids_by_type, offsets) for row in values.pop("hubs")]
            for direction, values in profile["degree"].items()
        },
        tables=[
            {"member": name, **{k: v for k, v in row.items() if k != "ids"}}
            for name, row in tables.items()
        ],
    )
    return profile


def _typed_hub(row: dict, ids_by_type: dict, offsets: dict) -> dict:
    key = row["id"]
    for kind, ids in ids_by_type.items():
        pos = key - offsets[kind]
        if 0 <= pos < len(ids):
            return {"entity": kind, "id": int(ids[pos]), "degree": row["degree"]}
    raise ValueError("Missing typed hub ID")


def _count_relation(graph: GraphScan, table: dict, ids_by_type: dict, offsets: dict) -> tuple:
    matched = []
    keep = np.ones(len(table["ids"][0]), dtype=bool)
    for kind, raw in zip(table["endpoint_types"], table["ids"]):
        domain = ids_by_type.get(kind, np.empty(0, np.int64))
        values = np.frombuffer(raw, dtype=np.int64)
        positions = np.searchsorted(domain, values)
        if len(domain):
            keep &= (positions < len(domain)) & (
                domain[np.minimum(positions, len(domain) - 1)] == values
            )
        else:
            keep[:] = False
        matched.append(positions.astype(np.uint64) + offsets.get(kind, 0))
    left, right = (column[keep] for column in matched)
    for u, v in zip(left.tolist(), right.tolist()):
        graph.edge(u, v)
    unique = len(np.unique((left << 32) | right))
    return len(left), len(keep) - len(left), unique


def stream_profile(snapshot: Path, stream: Path, maximum: int) -> dict:
    graph = _archive(snapshot, maximum, read_graph=False, read_updates=False)
    update = _archive(stream, maximum, read_graph=False, read_updates=True)
    embedded = graph["streams"]
    streams = update["streams"]
    if not {"person", "forum"} <= {STREAM_NAME.fullmatch(name)[1] for name in streams}:
        raise ValueError("Missing SNB source streams")
    matches = {
        name: name in embedded
        and name in streams
        and embedded[name]["sha256"] == streams[name]["sha256"]
        for name in sorted(embedded.keys() | streams.keys())
    }
    declared = update["metadata"].get("ldbc.snb.interactive.num_events")
    declared = int(declared) if declared and declared.isdigit() else None
    physical = sum(row["physical_rows"] for row in streams.values())
    return {
        "streams": streams,
        "embedded_stream_matches": matches,
        "source_reported_num_events": declared,
        "physical_rows": physical,
        "declared_minus_physical": declared - physical if declared is not None else None,
        "metadata_interpretation": (
            "Datagen v1.0.0 counts beginEvent before the end-date filter in writeKeyValue. "
            "This permits a surplus; exact attribution for the shipped files is unverified."
        ),
        "metadata_sources": [
            GENERATOR + "serializer/UpdateEventSerializer.java#L99-L143",
            GENERATOR + "LdbcDatagen.java#L153-L222",
        ],
        "origin": "synthetic LDBC Datagen Interactive v1, insert-only at operation level",
        "order": "per-file only; no cross-file merge or transaction replay",
        "data_quality": "ISSUES"
        if not all(matches.values())
        or any(row["issues"] or row["wire_event_order_descents"] for row in streams.values())
        else "PASS_IN_SCOPE",
    }
