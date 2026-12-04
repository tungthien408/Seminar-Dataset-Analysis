"""Inspect SNB Interactive v1 CSV tables and operation files without extracting tar members."""

import re
import tarfile
from collections import Counter
from hashlib import sha256
from itertools import islice
from pathlib import Path, PurePosixPath
from typing import BinaryIO

import zstandard

from .records import count_row, lines

STREAM_NAME = re.compile(r"updateStream_\d+_\d+_(person|forum)\.csv")
TABLE_SUFFIX = re.compile(r"_\d+_\d+\.csv$")
META_KEYS = {
    "ldbc.snb.datagen.generator.scaleFactor",
    "ldbc.snb.datagen.serializer.numUpdatePartitions",
    "ldbc.snb.datagen.serializer.dynamicActivitySerializer",
    "ldbc.snb.datagen.serializer.dynamicPersonSerializer",
    "ldbc.snb.datagen.serializer.staticSerializer",
    "ldbc.snb.interactive.num_events",
}


class LimitedReader:
    """Enforce a byte budget on the decompressed tar stream."""

    def __init__(self, stream: BinaryIO, maximum: int) -> None:
        self.stream = stream
        self.remaining = maximum

    def read(self, size: int) -> bytes:
        data = self.stream.read(min(size, self.remaining + 1))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise ValueError("SNB decompressed archive exceeds byte budget")
        return data


def inspect_table(stream: BinaryIO, limit: int) -> dict:
    records = lines(stream)
    header = next(records, b"")
    columns = header.decode("utf-8").rstrip("\r\n").split("|") if header else []
    id_columns = [index for index, col in enumerate(columns) if col == "id" or col.endswith(".id")]
    counts = dict(
        rows_checked=0, wrong_field_count=0, non_utf8_rows=0, invalid_id_rows=0, empty_field_rows=0
    )
    for line in islice(records, limit):
        counts["rows_checked"] += 1
        try:
            fields = line.decode("utf-8").rstrip("\r\n").split("|")
        except UnicodeDecodeError:
            counts["non_utf8_rows"] += 1
            continue
        if len(fields) != len(columns):
            counts["wrong_field_count"] += 1
            continue
        counts["empty_field_rows"] += "" in fields
        counts["invalid_id_rows"] += any(
            not (fields[index].isascii() and fields[index].isdecimal()) for index in id_columns
        )
    role = "unclassified"
    if columns and columns[0] == "id":
        role = "entity"
    elif len(id_columns) >= 2:
        role = "relationship"
    elif len(id_columns) == 1:
        role = "attribute"
    return {
        **counts,
        "columns": columns,
        "role": role,
        "scope": "prefix" if stream.read(1) else "complete_file",
    }


def inspect_updates(stream: BinaryIO, limit: int, role: str) -> dict:
    digest = sha256()
    ops = Counter()
    checked = total = invalid = descents = 0
    previous = None
    for line in lines(stream):
        digest.update(line)
        total += 1
        if checked >= limit:
            continue
        checked += 1
        fields = line.rstrip(b"\r\n").split(b"|", 3)
        if (
            len(fields) != 4
            or not fields[3]
            or any(not field.isdigit() or len(field) > 20 for field in fields[:3])
        ):
            invalid += 1
            continue
        timestamp, _dependency, operation = map(int, fields[:3])
        if operation != 1 if role == "person" else not 2 <= operation <= 8:
            invalid += 1
            continue
        ops[operation] += 1
        descents += previous is not None and timestamp < previous
        previous = timestamp
    return {
        "rows_checked": checked,
        "total_physical_rows": total,
        "invalid_prefix_rows": invalid,
        "operation_counts": dict(sorted(ops.items())),
        "event_time_descents": descents,
        "scope": "prefix" if total > checked else "complete_file",
        "member_sha256": digest.hexdigest(),
    }


def _inspect_archive(path: Path, role: str, limit: int, maximum: int) -> dict:
    inventory = []
    tables = {}
    updates = {}
    metadata = {}
    with (
        path.open("rb") as raw,
        zstandard.ZstdDecompressor(max_window_size=128 * 1024 * 1024).stream_reader(raw) as stream,
        tarfile.open(fileobj=LimitedReader(stream, maximum), mode="r|") as archive,
    ):
        for member in archive:
            if len(inventory) >= 4096:
                raise ValueError("SNB archive exceeds member budget")
            posix = PurePosixPath(member.name)
            if (
                posix.is_absolute()
                or ".." in posix.parts
                or not (member.isdir() or member.isfile())
            ):
                raise ValueError("Unexpected SNB archive member")
            inventory.append(
                {"name": member.name, "bytes": member.size, "directory": member.isdir()}
            )
            if not member.isfile():
                continue
            if posix.name in {"params.ini", "updateStream.properties"}:
                if member.size > 64 * 1024 or posix.name in metadata:
                    raise ValueError("Unexpected SNB metadata member size or duplicate name")
                with archive.extractfile(member) as file:
                    pairs = [
                        line.partition(":") for line in file.read().decode("utf-8").splitlines()
                    ]
                metadata[posix.name] = {key: value for key, _, value in pairs if key in META_KEYS}
            update = STREAM_NAME.fullmatch(posix.name)
            table = (
                role == "initial_graph"
                and posix.parent.name in {"static", "dynamic"}
                and TABLE_SUFFIX.search(posix.name)
            )
            if update:
                if posix.name in updates:
                    raise ValueError("Duplicate SNB update filename")
                with archive.extractfile(member) as file:
                    updates[posix.name] = inspect_updates(
                        file, limit if role == "update_stream" else 0, update[1]
                    )
            elif table:
                if member.name in tables:
                    raise ValueError("Duplicate SNB table member")
                with archive.extractfile(member) as file:
                    tables[member.name] = {
                        "section": posix.parent.name,
                        "table": TABLE_SUFFIX.sub("", posix.name),
                        **inspect_table(file, limit),
                    }
    return {"members": inventory, "tables": tables, "updates": updates, "metadata": metadata}


def inspect(snapshot: Path, updates: Path, limit: int, maximum: int) -> tuple[dict, list[dict]]:
    graph = _inspect_archive(snapshot, "initial_graph", limit, maximum)
    streams = _inspect_archive(updates, "update_stream", limit, maximum)
    if not graph["tables"] or not {"person", "forum"} <= {
        STREAM_NAME.fullmatch(name)[1] for name in streams["updates"]
    }:
        raise ValueError("Missing SNB snapshot tables or required person/forum stream")
    embedded = {
        name: entry["member_sha256"] == streams["updates"][name]["member_sha256"]
        for name, entry in graph["updates"].items()
        if name in streams["updates"]
    }

    declared_text = (
        streams["metadata"]
        .get("updateStream.properties", {})
        .get("ldbc.snb.interactive.num_events")
    )
    declared = int(declared_text) if declared_text is not None and declared_text.isdigit() else None
    stream_physical_rows = sum(
        entry["total_physical_rows"] for entry in streams["updates"].values()
    )
    info = {
        "snapshot": graph,
        "streams": streams,
        "embedded_stream_matches": embedded,
        "update_metadata_declared_events": declared,
        "update_physical_rows": stream_physical_rows,
    }
    rows = [
        count_row("snapshot/archive", "csv_tables", len(graph["tables"]), "files"),
        count_row("updates/archive", "physical_rows", stream_physical_rows),
        count_row(
            "snapshot/per_member_limit",
            "rows_checked",
            sum(entry["rows_checked"] for entry in graph["tables"].values()),
        ),
        count_row(
            "updates/per_member_limit",
            "rows_checked",
            sum(entry["rows_checked"] for entry in streams["updates"].values()),
        ),
    ]
    if declared is not None:
        rows.append(
            {
                **count_row("updates/properties", "declared_events", declared),
                "status": "source_reported",
            }
        )
    for name, entry in sorted(graph["tables"].items()):
        for metric in (
            "rows_checked",
            "wrong_field_count",
            "non_utf8_rows",
            "invalid_id_rows",
            "empty_field_rows",
        ):
            rows.append(count_row(f"snapshot/{entry['scope']}/{name}", metric, entry[metric]))
    for name, entry in sorted(streams["updates"].items()):
        for metric in ("rows_checked", "invalid_prefix_rows", "event_time_descents"):
            rows.append(count_row(f"updates/{entry['scope']}/{name}", metric, entry[metric]))
        for operation, count in entry["operation_counts"].items():
            rows.append(
                count_row(f"updates/{entry['scope']}/{name}", f"operation_{operation}", count)
            )
    return info, rows
