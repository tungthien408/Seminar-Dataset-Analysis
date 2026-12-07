"""Deterministic experiment membership, ownership and pair order."""

from itertools import product
from pathlib import Path

from .artifacts import identity, read_json, write_csv, write_json


def read_config(root: Path) -> dict:
    config = {
        name: read_json(root / f"{name}.json")
        for name in ("gate_d3", "experiments", "resource_policy", "engine_registry")
    }
    gate, policy = config["gate_d3"], config["resource_policy"]
    if gate["core_suite"] not in ("CORE12", "APX35") or gate["core_size"] != 12:
        raise ValueError("Expected CORE12 or APX35 for EXP01/EXP04")
    if not (0 < policy["checkpoint_seconds"] < policy["safe_stop_seconds"]):
        raise ValueError("Invalid checkpoint/safe-stop schedule")
    if not (0 < policy["sample_seconds"] and 0 < policy["memory_bytes"]):
        raise ValueError("Invalid memory monitoring policy")
    if set(gate["optional_enabled"]) - {"EXP06", "EXP07", "EXP08"}:
        raise ValueError("Unexpected optional experiment")
    return config


def make_plan(config: dict, manifests: Path) -> dict:
    input_data = read_json(manifests / "input_manifest.json")
    queries = read_json(manifests / "query_suites.json")
    streams = read_json(manifests / "common_stream_manifest.json")
    design = config["experiments"]
    gate = config["gate_d3"]
    cases, members, ownership = {}, {}, {}

    def register(graph, name, k, stream, count, *, native=False):
        stream_id = f"{graph}/{stream}/{count}" if native else f"{stream}/{count}"
        family = "native" if native else "common"
        source = streams[family][stream_id]
        query = queries["queries"][name]
        dataset = input_data["graphs"][graph]
        origins = {
            "graph_sha256": dataset["sha256"],
            "query_sha256": query["sha256"],
            "query_id": name,
            "k": k,
            "stream_sha256": source["sha256"],
            "indices_sha256": source["indices_sha256"],
            "semantics": gate["semantics"],
            "namespace": input_data["namespace"],
            "source_sha256": input_data["d2_raw_source"]["sha256"],
        }
        key = identity(origins)
        cases.setdefault(
            key,
            {
                **origins,
                "workload_id": key,
                "graph": graph,
                "stream": stream,
                "stream_id": stream_id,
                "stream_type": ("NATIVE_RETAINED_STREAM" if native else "COMMON_STREAM"),
                "updates": count,
                "graph_file": dataset["graph_file"],
                "query_file": query["path"],
                "coordinates": query["coordinates"],
                "source": source["source"],
                "replay_status": source["replay"][graph]["replay_status"],
                "insertions": source["insertions"],
                "deletions": source["deletions"],
                "insertion_share": source["insertion_share"],
                "deletion_share": source["deletion_share"],
                "edge_labels_by_operation": source["edge_labels_by_operation"],
            },
        )
        return key

    for exp in design["ownership_order"]:
        spec = design["experiments"][exp]
        suite = gate["core_suite"] if spec["suite"] == "CONFIGURED_CORE" else spec["suite"]
        graphs = design["graphs"] if spec["graphs"] == "ALL" else spec["graphs"]
        names = design["streams"] if spec["streams"] == "ALL" else spec["streams"]
        native = spec.get("native", False)
        count = design["native_updates"] if native else design["common_updates"]
        ids = []
        for graph, query, stream in product(graphs, queries["suites"][suite], names):
            allowed = queries["queries"][query]["eligible_k"]
            for k in allowed if spec["k"] == "ALL" else spec["k"]:
                if k in allowed:
                    key = register(graph, query, k, stream, count, native=native)
                    ownership.setdefault(key, exp)
                    ids.append(key)
        members[exp] = ids

    pilot = design["experiments"]["PILOT_D4"]
    pilot_queries = sorted(
        queries["suites"][pilot["suite"]], key=lambda name: identity([gate["seed"], name])
    )
    pilot_ids = []
    for graph, (index, query) in product(pilot["graphs"], enumerate(pilot_queries)):
        for k in pilot["k"]:
            if k in queries["queries"][query]["eligible_k"]:
                name = pilot["streams"][(index + k) % len(pilot["streams"])]
                pilot_ids.append(register(graph, query, k, name, pilot["updates"]))
    large_ids = []
    large_queries = [q for q in pilot_queries if 1 in queries["queries"][q]["eligible_k"]]
    for graph, query, (index, count) in product(
        pilot["large"]["graphs"],
        large_queries[: pilot["large"]["queries"]],
        enumerate(pilot["large"]["updates"]),
    ):
        large_ids.append(register(graph, query, 1, pilot["streams"][index], count))
    for key in pilot_ids + large_ids:
        ownership.setdefault(key, "PILOT_D4")
    members["PILOT_D4"] = pilot_ids + (large_ids if gate["pilot_large_enabled"] else [])
    for exp, spec in design["experiments"].items():
        if spec["kind"] == "ANALYSIS":
            members[exp] = list(
                dict.fromkeys(key for dep in spec["required"] for key in members[dep])
            )

    definition = {
        "version": 1,
        "cases": cases,
        "members": members,
        "ownership": ownership,
        "pilot_large_candidates": large_ids,
        "config_sha256": identity(config),
        "input_sha256": identity(input_data),
        "queries_sha256": identity(queries),
        "streams_sha256": identity(streams),
    }
    return {**definition, "plan_id": identity(definition)}


def slots(plan: dict, config: dict, experiment: str) -> list[dict]:
    design = config["experiments"]
    spec = design["experiments"][experiment]
    if spec["kind"] == "ANALYSIS":
        return []
    repetitions = spec.get("repetitions", design["official_repetitions"])
    engines = design["engines"]
    return [
        {
            "slot_id": identity([key, repetition, engine]),
            "workload_id": key,
            "owner": experiment if spec["kind"] == "PILOT" else plan["ownership"][key],
            "repetition": repetition,
            "engine": engine,
            "order_in_pair": order,
        }
        for key in plan["members"][experiment]
        for repetition in range(1, repetitions + 1)
        for order, engine in enumerate(engines if repetition % 2 else engines[::-1], 1)
    ]


def export_plan(path: Path, plan: dict, config: dict) -> None:
    write_csv(
        path / "workload_plan.csv",
        [
            {**plan["cases"][key], "experiment": exp, "owner": plan["ownership"][key]}
            for exp, members in plan["members"].items()
            for key in members
            if config["experiments"]["experiments"][exp]["kind"] != "ANALYSIS"
        ],
    )
    write_csv(
        path / "execution_plan.csv",
        [
            {"experiment": exp, **slot}
            for exp in plan["members"]
            for slot in slots(plan, config, exp)
        ],
    )
    write_csv(
        path / "pilot_plan.csv",
        [
            {
                **plan["cases"][key],
                "phase": "large" if key in plan["pilot_large_candidates"] else "base",
                "enabled": key in plan["members"]["PILOT_D4"],
            }
            for key in dict.fromkeys(plan["members"]["PILOT_D4"] + plan["pilot_large_candidates"])
        ],
    )
    write_json(
        path / "manifest.json",
        {
            "schema_version": 1,
            "plan_id": plan["plan_id"],
            "config_sha256": identity(config),
            "input_sha256": plan["input_sha256"],
            "queries_sha256": plan["queries_sha256"],
            "streams_sha256": plan["streams_sha256"],
            "experiments": {
                exp: {
                    "logical": len(plan["members"][exp]),
                    "owned": sum(
                        row["owner"] == exp
                        for row in slots(plan, config, exp)
                        if row["repetition"] == 1 and row["order_in_pair"] == 1
                    ),
                    "executions": len(slots(plan, config, exp)),
                }
                for exp in plan["members"]
            },
        },
    )
