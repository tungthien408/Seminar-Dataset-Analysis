"""Preserve source-order updates and check independent replay and projection."""

import csv
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np

from seminar_eda.gate_b.newsp import record


@dataclass(frozen=True)
class Update:
    index: int
    operation: bytes
    u: int
    v: int
    label: int
    raw: bytes

    @property
    def pair(self) -> tuple[int, int]:
        return min(self.u, self.v), max(self.u, self.v)


def parse_updates(raw: bytes) -> tuple[list[Update], list[dict]]:
    updates, errors = [], []
    for index, line in enumerate(raw.splitlines(keepends=True), 1):
        item = record(line, static=False)
        if item is None or item[0] not in {b"e", b"-e"}:
            errors.append({"source_index": index, "reason": "invalid grammar or vertex operation"})
        else:
            updates.append(Update(index, item[0], *item[1], line))
    return updates, errors


def initial_pairs(cache: Path, updates: list[Update]) -> dict[tuple[int, int], int]:
    keys = np.load(cache / "keys.npy", mmap_mode="r")
    labels = np.load(cache / "key_labels.npy", mmap_mode="r")
    pairs = sorted({row.pair for row in updates})
    packed = np.fromiter(((u << 32) | v for u, v in pairs), dtype=np.uint64)
    positions = np.searchsorted(keys, packed)
    return {
        pair: int(labels[pos])
        for pair, key, pos in zip(pairs, packed, positions)
        if pos < len(keys) and keys[pos] == key
    }


def included(mask: np.ndarray, u: int, v: int) -> bool:
    return max(u, v) < len(mask) and bool(mask[u] and mask[v])


def replay(
    initial: dict[tuple[int, int], int], updates: list[Update], mask: np.ndarray
) -> tuple[dict, list[dict]]:
    """Record every detected error, continuing along the last valid state for diagnostics."""
    state = initial.copy()
    errors = []
    for row in updates:
        pair = row.pair
        current = state.get(pair)
        if not included(mask, row.u, row.v):
            reason = "endpoint outside fixed vertex universe"
        elif row.u == row.v:
            reason = "self-loop"
        elif row.operation == b"e" and current is not None:
            reason = "insert existing pair"
        elif row.operation == b"-e" and current is None:
            reason = "delete absent pair"
        elif row.operation == b"-e" and current != row.label:
            reason = "delete label mismatch"
        else:
            if row.operation == b"e":
                state[pair] = row.label
            else:
                del state[pair]
            continue
        errors.append({"source_index": row.index, "reason": reason})
    return state, errors


def select_updates(updates: list[Update], mask: np.ndarray) -> list[Update]:
    return [row for row in updates if included(mask, row.u, row.v)]


def retention_rows(
    variant: str, name: str, original: list[Update], retained: list[Update]
) -> list[dict]:
    def counts(rows: list[Update]) -> Counter:
        result = Counter()
        for row in rows:
            op = "insert" if row.operation == b"e" else "delete"
            result.update([(op, row.label), (op, "all"), ("all", row.label), ("all", "all")])
        return result

    total, kept = counts(original), counts(retained)
    keys = {*total, ("all", "all"), ("insert", "all"), ("delete", "all")}
    participants = len({v for row in retained for v in row.pair})
    return [
        {
            "variant": variant,
            "stream": name,
            "operation": op,
            "edge_label": label,
            "original_updates": total[op, label],
            "retained_updates": kept[op, label],
            "retention_rate": kept[op, label] / total[op, label] if total[op, label] else None,
            "retained_delete_share": kept["delete", "all"] / len(retained) if retained else None,
            "participating_vertices": participants,
        }
        for op, label in sorted(keys, key=lambda item: (item[0], str(item[1])))
    ]


def update_pairs(streams: dict[str, list[Update]], seed: int) -> list[tuple[int, int]]:
    """Seed a deterministic round-robin across all source stream/op/label strata."""
    groups = defaultdict(list)
    for name, updates in sorted(streams.items()):
        for row in updates:
            groups[name, row.operation, row.label].append(row)
    queues = []
    for key, rows in sorted(groups.items()):
        ordered = sorted(
            rows, key=lambda row: sha256(f"{seed}:{key!r}:{row.index}".encode()).digest()
        )
        queues.append(deque(row.pair for row in ordered))
    pairs = []
    while queues:
        pairs.extend(queue.popleft() for queue in queues)
        queues = [queue for queue in queues if queue]
    return list(dict.fromkeys(pairs))


def write_stream(path: Path, mapping: Path, retained: list[Update]) -> None:
    with path.open("xb") as output, mapping.open("x", newline="", encoding="utf-8") as index:
        writer = csv.writer(index)
        writer.writerow(["sample_update_index", "source_update_index"])
        for sample_idx, row in enumerate(retained, 1):
            output.write(row.raw)
            writer.writerow([sample_idx, row.index])


def validate_stream(
    path: Path,
    mapping: Path,
    retained: list[Update],
    sample_initial: dict,
    full_final: dict,
    mask: np.ndarray,
) -> tuple[dict, list[dict]]:
    raw = path.read_bytes()
    parsed, errors = parse_updates(raw)
    if raw.splitlines(keepends=True) != [row.raw for row in retained]:
        raise ValueError("Exported stream differs from source-order retained records")
    with mapping.open(newline="", encoding="utf-8") as index:
        expected = [["sample_update_index", "source_update_index"]]
        expected.extend([str(i), str(row.index)] for i, row in enumerate(retained, 1))
        if list(csv.reader(index)) != expected:
            raise ValueError("Original update index mapping mismatch")
    final, replay_errors = replay(sample_initial, parsed, mask)
    for item in replay_errors:
        item["source_index"] = retained[item["source_index"] - 1].index
    errors.extend(replay_errors)
    projected = {pair: label for pair, label in full_final.items() if included(mask, *pair)}
    if projected != final:
        errors.append({"source_index": None, "reason": "final induced replay projection differs"})
    return final, errors
