"""Enumerate common workload inputs and data-level checks without matching."""

from pathlib import Path

import numpy as np

from seminar_eda.checkpoint import sha256_file, write_json
from seminar_eda.gate_c.report import _csv
from seminar_eda.gate_c.workflow import verify_files

from .stages import NAMES

MANIFEST_COLUMNS = [
    "variant",
    "stream",
    "query_id",
    "k",
    "missing_edge_fraction",
    "edge_connectivity",
    "graph_file",
    "graph_sha256",
    "stream_file",
    "stream_sha256",
    "index_file",
    "index_sha256",
    "query_file",
    "query_sha256",
    "original_ids",
    "full_retained_updates",
    "common_prefix_updates",
    "eligible",
    "status",
    "reason",
    "missing_vertex_labels",
    "missing_temporal_edge_labels",
    "semantics_version",
]
VALIDATION_COLUMNS = ["scope", "variant", "stream", "query_id", "k", "status", "reason"]


def validation_tables(run: Path, data: dict, states: dict, config: dict) -> dict:
    graphs, streams, query = data["graphs"], data["streams"], data["query"]
    previous = None
    records, workloads = [], []
    full = data["full"]
    graph_manifest = {"full_reference": full.get("graph"), "variants": {}}
    stream_manifest = {"source_streams": full.get("streams", {}), "variants": {}}
    stream_common = {
        name: min(streams[v][name]["updates"] for v in graphs)
        for name in NAMES
        if len(graphs) == len(config["sizes"])
        and all(streams.get(v, {}).get(name, {}).get("validation") == "PASS" for v in graphs)
    }
    locked = tuple(query.get("main", ()))
    profiles = {row["query_id"]: row for row in query.get("queries", [])}
    budget = {(row["query_id"], row["k"]): row for row in query.get("budget", [])}
    query_files = {}
    for query_id in locked:
        profile = profiles[query_id]
        suites = query["exports"][query_id]
        query_files[query_id] = {
            "paths": {key: f"queries/{path}" for key, path in suites.items()},
            "source_member": profile["path"],
            "sha256": profile["member_sha256"],
            "vertices": profile["vertices"],
            "edges": profile["edges"],
            "vertex_labels": profile["vertex_labels"],
            "edge_labels": profile["edge_labels"],
            "edge_connectivity": profile["edge_connectivity"],
            "eligible_k": [k for k in range(4) if budget[query_id, k]["eligible"]],
        }
    records.append(
        {
            "scope": "query_lock",
            "status": (
                "PASS"
                if len(locked) >= config["main_queries"]
                and states.get("queries", {}).get("status") == "PASS"
                else "BLOCKED"
            ),
            "reason": f"{len(locked)} main and {len(query.get('pilot', []))} pilot queries locked",
        }
    )
    for variant in sorted(config["sizes"], key=config["sizes"].get):
        graph_scope = {"variant": variant, "scope": "graph"}
        if variant not in graphs:
            records.append(
                {**graph_scope, "status": "BLOCKED", "reason": "Missing validated graph"}
            )
            continue
        graph = graphs[variant]
        base = f"datasets/netflow-{variant}"
        ids_path = f"{base}/graph/{graph['ids_file']}"
        graph_path = f"{base}/graph/{graph['graph_file']}"
        verify_files(run, {graph_path: graph["sha256"], ids_path: graph["ids_sha256"]})
        ids = np.load(run / ids_path, allow_pickle=False)
        nested = previous is None or len(np.intersect1d(previous, ids, assume_unique=True)) == len(
            previous
        )
        previous = ids
        records.append(
            {
                **graph_scope,
                "status": "PASS" if nested and graph["target_met"] else "FAILED",
                "reason": "Induced source equality, original IDs and nesting verified"
                if nested and graph["target_met"]
                else "Target size or nesting mismatch",
            }
        )
        graph_manifest["variants"][variant] = {
            **graph,
            "graph_file": graph_path,
            "ids_file": ids_path,
        }
        stream_manifest["variants"][variant] = {}
        for name in NAMES:
            scope = {"variant": variant, "stream": name, "scope": "stream"}
            stream = streams.get(variant, {}).get(name)
            if not stream:
                records.append({**scope, "status": "BLOCKED", "reason": "Missing validated stream"})
                continue
            source_equal = stream["original_sha256"] == full["streams"][name]["sha256"]
            stream_path = f"{base}/streams/{stream['stream_file']}"
            index_path = f"{base}/streams/{stream['index_file']}"
            verify_files(run, {stream_path: stream["sha256"], index_path: stream["index_sha256"]})
            passed = stream["validation"] == "PASS" and source_equal
            records.append(
                {
                    **scope,
                    "status": "PASS" if passed else "FAILED",
                    "reason": "Original index, operation and labels; independent replay and projection"
                    if passed
                    else "Replay or source member checksum failed",
                }
            )
            stream_manifest["variants"][variant][name] = {
                **stream,
                "stream_file": stream_path,
                "index_file": index_path,
                "common_prefix_updates": stream_common.get(name),
            }
            temporal_labels = set(graph["edge_labels"]) | {
                row["edge_label"]
                for row in stream["retention"]
                if row["operation"] == "all"
                and row["edge_label"] != "all"
                and row["retained_updates"]
            }
            temporal_labels = set(map(int, temporal_labels))
            for query_id in locked:
                q = query_files[query_id]
                for k in range(4):
                    b = budget[query_id, k]
                    eligible = b["eligible"] and 0 <= k < q["edge_connectivity"]
                    result = (
                        ("BLOCKED", "Graph, stream or query validation incomplete")
                        if not (
                            passed
                            and nested
                            and graph["target_met"]
                            and states.get("queries", {}).get("status") == "PASS"
                        )
                        else ("NOT_APPLICABLE", "k outside D-R admissible range")
                        if not eligible
                        else (
                            "PASS",
                            "Structurally valid; stream empty"
                            if not stream["updates"]
                            else "Structurally valid",
                        )
                    )
                    common = {
                        "variant": variant,
                        "stream": name,
                        "query_id": query_id,
                        "k": k,
                        "status": result[0],
                        "reason": result[1],
                    }
                    records.append({"scope": "workload", **common})
                    workloads.append(
                        {
                            **common,
                            "eligible": eligible,
                            "missing_edge_fraction": b["missing_edge_fraction"],
                            "edge_connectivity": q["edge_connectivity"],
                            "semantics_version": "D-R-1.0",
                            "graph_file": graph_path,
                            "graph_sha256": graph["sha256"],
                            "stream_file": stream_path,
                            "stream_sha256": stream["sha256"],
                            "index_file": index_path,
                            "index_sha256": stream["index_sha256"],
                            "query_file": q["paths"]["main"],
                            "query_sha256": q["sha256"],
                            "original_ids": True,
                            "full_retained_updates": stream["updates"],
                            "common_prefix_updates": stream_common.get(name),
                            "missing_vertex_labels": sorted(
                                set(map(int, q["vertex_labels"]))
                                - set(map(int, graph["vertex_labels"]))
                            ),
                            "missing_temporal_edge_labels": sorted(
                                set(map(int, q["edge_labels"])) - temporal_labels
                            ),
                        }
                    )
    for query_id, q in query_files.items():
        verify_files(run, dict.fromkeys(q["paths"].values(), q["sha256"]))
        records.append(
            {
                "scope": "query",
                "query_id": query_id,
                "status": "PASS",
                "reason": "Original query bytes and D-R minimum cut checked",
            }
        )
    required = len(config["sizes"]) * len(NAMES) * len(locked) * 4
    status = (
        "PASS"
        if (
            workloads
            and len(workloads) == required
            and all(row["status"] in {"PASS", "NOT_APPLICABLE"} for row in records)
        )
        else "BLOCKED"
    )
    graph_manifest["namespace"] = "Original unsigned NewSP vertex IDs, no relabeling"
    stream_manifest["common_prefix"] = (
        "Min retained count across the five validated variants per source stream; prefix starts at G0"
    )
    stream_manifest["index_base"] = 1
    _csv(run / "workload_manifest.csv", workloads, MANIFEST_COLUMNS)
    _csv(run / "workload_validation.csv", records, VALIDATION_COLUMNS)
    write_json(run / "graph_manifest.json", graph_manifest)
    write_json(run / "stream_manifest.json", stream_manifest)
    write_json(
        run / "query_manifest.json",
        {
            "status": states.get("queries", {}).get("status", "BLOCKED"),
            "main": locked,
            "pilot": query.get("pilot", []),
            "supplemental": [],
            "queries": query_files,
            "inventory_status": query.get("gate_c_inventory"),
            "policy": query.get("policy"),
            "lock_sha256": (
                sha256_file(run / "queries/result.json")
                if (run / "queries/result.json").is_file()
                else None
            ),
        },
    )
    return {
        "status": status,
        "workloads": len(workloads),
        "checks": len(records),
        "common_prefix": stream_common,
    }
