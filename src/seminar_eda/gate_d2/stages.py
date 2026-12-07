"""Data-stage entry points for the contained Gate D2 runner."""

from hashlib import file_digest, sha256
from pathlib import Path
from time import perf_counter
from zipfile import ZipFile

import numpy as np

from seminar_eda.checkpoint import sha256_file, write_json
from seminar_eda.gate_b import newsp
from seminar_eda.gate_c.workflow import json_data

from . import graphs, queries, streams

NAMES = sorted(newsp.STREAM_NAMES)


def prepare(archive_path: Path, cache: Path, spec: dict) -> dict:
    with ZipFile(archive_path) as archive:
        _, names, query_paths = newsp._inventory(archive, spec["max_expanded_bytes"])
        if set(names) != {newsp.INIT_NAME, *NAMES}:
            raise ValueError("All six source streams are required")
        graph_meta = member_info(archive, names[newsp.INIT_NAME])
        if (
            any(
                member_info(archive, names[name])["sha256"] != digest
                for name, digest in spec["member_sha256"].items()
                if name != newsp.INIT_NAME
            )
            or spec["member_sha256"].get(newsp.INIT_NAME, graph_meta["sha256"])
            != graph_meta["sha256"]
        ):
            raise ValueError("Gate B member checksum mismatch")
        with archive.open(graph_meta["member"]) as stream:
            labels, edges = graphs.read_graph(stream)
        graphs.build_index(cache, labels, edges)
        ids = np.arange(len(labels), dtype=np.uint32)
        offsets = np.load(cache / "offsets.npy", mmap_mode="r")
        degree = np.diff(offsets)
        hub_count = max(1, (len(ids) + 99) // 100)
        hubs = np.sort(np.argsort(-degree, kind="stable")[:hub_count].astype(np.uint32))
        np.save(cache / "hubs.npy", hubs)
        graph_meta.update(graphs.profile(labels, ids, edges, hubs))
        mask = np.ones(len(labels), dtype=bool)
        stream_meta = {}
        for name in NAMES:
            entry = member_info(archive, names[name])
            raw = archive.read(names[name])
            (cache / name).write_bytes(raw)
            updates, errors = streams.parse_updates(raw)
            initial = streams.initial_pairs(cache, updates)
            final, replay_errors = streams.replay(initial, updates, mask)
            errors.extend(replay_errors)
            if len(updates) != 10_000:
                errors.append({"source_index": None, "reason": "Expected 10000 NewSP updates"})
            if name == "Ninsertion.graph" and any(row.operation != b"e" for row in updates):
                errors.append(
                    {"source_index": None, "reason": "Insertion stream contains deletion"}
                )
            state = {
                "initial": encode_pairs(initial),
                "final": encode_pairs(final),
                "errors": sorted(errors, key=lambda row: row["source_index"] or 0),
            }
            write_json(cache / f"{name}.json", state)
            stream_meta[name] = {
                **entry,
                "records": len(updates),
                "physical_records": len(raw.splitlines()),
                "status": "FAILED" if errors else "PASS",
                "errors": state["errors"],
                "final_edge_count": (
                    len(edges) + len(final) - len(initial) if not errors else None
                ),
                "retention": streams.retention_rows("full", name, updates, updates)
                if not errors
                else [],
            }
    return {"graph": graph_meta, "streams": stream_meta, "query_paths": query_paths}


def member_info(archive: ZipFile, name: str) -> dict:
    with archive.open(name) as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"member": name, "bytes": archive.getinfo(name).file_size, "sha256": digest}


def encode_pairs(state: dict) -> list[list[int]]:
    return [[u, v, label] for (u, v), label in sorted(state.items())]


def decode_pairs(rows: list[list[int]]) -> dict:
    return {(u, v): label for u, v, label in rows}


def read_streams(cache: Path) -> dict:
    output = {}
    for name in NAMES:
        state = json_data(cache / f"{name}.json")
        if state["errors"]:
            raise ValueError(f"Source replay failed: {name}; details in source inventory")
        output[name] = streams.parse_updates((cache / name).read_bytes())[0]
    return output


def lock_queries(
    source: Path,
    cache: Path,
    summary: dict,
    target: Path,
    config: dict,
    prior_inventory: Path | None,
) -> dict:
    vertex_domain = set(map(int, summary["graph"]["vertex_labels"]))
    edge_domain = set(map(int, summary["graph"]["edge_labels"]))
    for name in NAMES:
        rows, _ = streams.parse_updates((cache / name).read_bytes())
        edge_domain.update(row.label for row in rows)
    with ZipFile(source) as archive:
        profiles, main, pilot = queries.select_queries(
            archive,
            summary["query_paths"],
            config["seed"],
            config["main_queries"],
            config["pilot_queries"],
            vertex_domain,
            edge_domain,
        )
        paths = queries.write_queries(target, archive, main, pilot)
    comparison = {"status": "UNAVAILABLE", "reason": "Gate C C4.json was not supplied"}
    if prior_inventory:
        old = json_data(prior_inventory)
        old = old.get("details", old)
        current = {q["path"]: q["member_sha256"] for q in profiles}
        previous = {q["path"]: q["member_sha256"] for q in old["queries"]}
        changed = sorted(
            key for key in current.keys() & previous.keys() if current[key] != previous[key]
        )
        comparison = {
            "status": "PASS" if current == previous else "FAILED",
            "gate_c_file_sha256": sha256_file(prior_inventory),
            "missing_from_gate_c": sorted(current.keys() - previous.keys()),
            "missing_from_d2": sorted(previous.keys() - current.keys()),
            "changed_members": changed,
        }
    return {
        "queries": profiles,
        "main": [q["query_id"] for q in main],
        "pilot": [q["query_id"] for q in pilot],
        "supplemental": [],
        "exports": paths,
        "budget": queries.query_budgets(main),
        "gate_c_inventory": comparison,
        "vertex_label_domain": sorted(vertex_domain),
        "temporal_edge_label_domain": sorted(edge_domain),
        "policy": "Seeded SHA-256 path priority, exact labeled deduplication, round-robin "
        "label groups and structural strata. Pilot reserves half for k=0/1 pairs.",
    }


def selection_order(cache: Path, method: str, seed: int, count: int, parsed: dict) -> np.ndarray:
    pairs = streams.update_pairs(parsed, seed) if method == "update_aware" else []
    return graphs.sample_order(cache, method, seed, count, pairs)


def mask_digest(ids: np.ndarray) -> str:
    return sha256(ids.astype("<u4", copy=False).tobytes()).hexdigest()


def total_variation(left: dict, right: dict) -> float | None:
    left = {str(key): count for key, count in left.items()}
    right = {str(key): count for key, count in right.items()}
    a, b = sum(left.values()), sum(right.values())
    if not a or not b:
        return None
    return (
        sum(abs(left.get(key, 0) / a - right.get(key, 0) / b) for key in left.keys() | right.keys())
        / 2
    )


def quality(
    cache: Path,
    ids: np.ndarray,
    full: dict,
    variant: str,
    method: str,
    seed: int,
    target: int,
) -> tuple[dict, np.ndarray, np.ndarray, np.ndarray]:
    labels = np.load(cache / "labels.npy", mmap_mode="r")
    edges = np.load(cache / "edges.npy", mmap_mode="r")
    hubs = np.load(cache / "hubs.npy", mmap_mode="r")
    mask = graphs.membership(len(labels), ids)
    sampled = graphs.induced(edges, mask)
    metrics = graphs.profile(labels, ids, sampled, hubs)
    baseline = full["graph"]
    return (
        {
            **metrics,
            "variant": variant,
            "method": method,
            "seed": seed,
            "target_vertices": target,
            "membership_sha256_le_u32": mask_digest(ids),
            "edge_label_tv": total_variation(metrics["edge_labels"], baseline["edge_labels"]),
            "degree_tv": total_variation(metrics["degree_histogram"], baseline["degree_histogram"]),
            "hub_retention_rate": metrics["retained_full_top_1pct_vertices"] / len(hubs),
        },
        sampled,
        labels,
        mask,
    )


def screen(cache: Path, full: dict, config: dict, method: str, seed: int) -> dict:
    start = perf_counter()
    parsed = read_streams(cache)
    sizes = {key: config["sizes"][key] for key in config["screen_sizes"]}
    order = selection_order(cache, method, seed, max(sizes.values()), parsed)
    selection_seconds = perf_counter() - start
    results = []
    for variant, target in sizes.items():
        ids = np.sort(order[:target])
        stats, _, _, mask = quality(cache, ids, full, variant, method, seed, target)
        retained = {name: streams.select_updates(rows, mask) for name, rows in parsed.items()}
        results.append(
            {
                **stats,
                "min_stream_updates": min(map(len, retained.values())),
                "mean_retention_rate": sum(
                    len(rows) / len(parsed[name]) for name, rows in retained.items()
                )
                / len(parsed),
                "streams_meeting_floor": sum(
                    len(rows) >= config["min_updates"] for rows in retained.values()
                ),
                "selection_elapsed_seconds": selection_seconds,
                "retention": [
                    row
                    for name, rows in retained.items()
                    for row in streams.retention_rows(variant, name, parsed[name], rows)
                ],
            }
        )
    return {"rows": results, "description": graphs.METHODS[method]}


def choose(candidates: list[dict], config: dict) -> dict:
    """Rank without engine results. Cost is bounded during candidate screening."""
    scored = []
    for candidate in candidates:
        rows = candidate["rows"]
        if rows[0]["seed"] != config["seed"]:
            continue
        count = sum(row["streams_meeting_floor"] for row in rows)
        label_tv = [row["edge_label_tv"] for row in rows]
        complete_labels = all(value is not None for value in label_tv)
        scored.append(
            {
                "method": rows[0]["method"],
                "stream_cells_meeting_floor": count,
                "mean_edge_label_tv": sum(label_tv) / len(rows) if complete_labels else None,
                "mean_degree_tv": sum(row["degree_tv"] for row in rows) / len(rows),
                "mean_retention_rate": sum(row["mean_retention_rate"] for row in rows) / len(rows),
            }
        )
    ranked = sorted(
        scored,
        key=lambda row: (
            -row["stream_cells_meeting_floor"],
            row["mean_edge_label_tv"] is None,
            row["mean_edge_label_tv"] if row["mean_edge_label_tv"] is not None else 0,
            row["mean_degree_tv"],
            -row["mean_retention_rate"],
            row["method"],
        ),
    )
    return {
        "selected": ranked[0]["method"] if ranked else None,
        "ranking": ranked,
        "selection_seed": config["seed"],
        "minimum_updates_per_cell": config["min_updates"],
        "policy": "Among seed-matched candidates completing resource limits, maximize size/stream "
        "cells meeting the floor, minimize edge-label TV then degree TV, maximize "
        "mean stream retention, then method name. Extra seeds are sensitivity only.",
    }


def export_graph(
    cache: Path,
    full: dict,
    config: dict,
    target: Path,
    variant: str,
    method: str,
) -> dict:
    count = config["sizes"][variant]
    order = np.load(cache / "final_order.npy", mmap_mode="r")
    ids = np.sort(order[:count])
    metrics, edges, labels, _ = quality(cache, ids, full, variant, method, config["seed"], count)
    path = target / newsp.INIT_NAME
    graphs.write_graph(path, ids, labels, edges)
    graphs.validate_graph(path, ids, labels, edges)
    np.save(target / "vertices.npy", ids.astype("<u4", copy=False))
    return {
        **metrics,
        "graph_file": path.name,
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
        "ids_file": "vertices.npy",
        "ids_sha256": sha256_file(target / "vertices.npy"),
        "vertex_namespace": "NewSP original ID",
        "validation": "PASS",
        "target_met": len(ids) == count,
        "nested_prefix": len(ids),
    }


def export_streams(cache: Path, target: Path, graph_dir: Path, variant: str) -> dict:
    labels = np.load(cache / "labels.npy", mmap_mode="r")
    ids = np.load(graph_dir / "vertices.npy", allow_pickle=False)
    mask = graphs.membership(len(labels), ids)
    parsed = read_streams(cache)
    result = {}
    for name, rows in parsed.items():
        state = json_data(cache / f"{name}.json")
        full_initial = decode_pairs(state["initial"])
        full_final = decode_pairs(state["final"])
        initial = {
            pair: label for pair, label in full_initial.items() if streams.included(mask, *pair)
        }
        retained = streams.select_updates(rows, mask)
        path, mapping = target / name, target / f"{Path(name).stem}.indices.csv"
        streams.write_stream(path, mapping, retained)
        final, errors = streams.validate_stream(path, mapping, retained, initial, full_final, mask)
        result[name] = {
            "name": name,
            "stream_file": path.name,
            "sha256": sha256_file(path),
            "index_file": mapping.name,
            "index_sha256": sha256_file(mapping),
            "original_sha256": sha256_file(cache / name),
            "updates": len(retained),
            "source_updates": len(rows),
            "validation": "FAILED" if errors else "PASS",
            "errors": errors,
            "replay_scope": "all ordered updates; projected final labels over "
            "touched pairs; untouched pairs fixed by G0 equality",
            "final_touched_pairs_sha256": sha256(str(encode_pairs(final)).encode()).hexdigest(),
            "retention": streams.retention_rows(variant, name, rows, retained),
        }
    return result
