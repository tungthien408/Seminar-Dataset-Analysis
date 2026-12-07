"""Single contained Gate D2 work unit."""

import sys
from pathlib import Path

import numpy as np

from seminar_eda.checkpoint import write_json
from seminar_eda.gate_c.workflow import json_data

from . import pilot, stages, streams


def execute(request: dict) -> tuple[dict, bool]:
    target, cache = Path(request["target"]), Path(request["cache"])
    config = request["config"]
    task, args = request["task"], request["args"]
    if task == "source":
        return stages.prepare(Path(args["archive"]), cache, args["spec"]), True
    if task == "pilot":
        files = args["files"]
        g0, q, stream = (Path(files[key]) for key in ("graph", "query", "stream"))
        source = stream.read_bytes()
        parsed, errors = streams.parse_updates(source)
        if errors:
            raise ValueError("Invalid pilot input stream")
        rows = parsed[: config["pilot_prefix_updates"]]
        case = args["case"]
        prefix = target / "prefix.graph"
        prefix.write_bytes(b"".join(row.raw for row in rows))
        result = pilot.run_case(target, Path(args["binary"]), g0, q, prefix, rows, case, config)
        return {**case, "prefix_updates": len(rows), **result}, result["status"].startswith(
            "SUCCESS"
        )
    full = json_data(Path(request["full"]))
    if task == "queries":
        inventory = Path(args["inventory"]) if args.get("inventory") else None
        data = stages.lock_queries(Path(args["archive"]), cache, full, target, config, inventory)
        return data, bool(data["main"]) and data["gate_c_inventory"]["status"] != "FAILED"
    if task == "screen":
        return stages.screen(cache, full, config, args["method"], args["seed"]), True
    if task == "order":
        order = stages.selection_order(
            cache,
            args["method"],
            config["seed"],
            max(config["sizes"].values()),
            stages.read_streams(cache),
        )
        np.save(cache / "final_order.npy", order)
        actual = {
            key: stages.mask_digest(np.sort(order[: config["sizes"][key]]))
            for key in config["sizes"]
        }
        for key, expected in args["screen_hashes"].items():
            if actual[key] != expected:
                raise ValueError(f"Final ordering changed from screened prefix for {key}")
        return {
            "prefix_hashes": actual,
            "vertices": len(order),
            "nesting": "common order prefixes",
        }, True
    if task == "graph":
        data = stages.export_graph(cache, full, config, target, args["variant"], args["method"])
        if data["membership_sha256_le_u32"] != args["membership_sha256_le_u32"]:
            raise ValueError("Graph membership differs from locked order")
        return data, True
    if task == "stream":
        data = stages.export_streams(cache, target, Path(args["graph_dir"]), args["variant"])
        return data, all(row["validation"] == "PASS" for row in data.values())
    raise ValueError(f"Unknown stage {task}")


if __name__ == "__main__":
    request = json_data(Path(sys.argv[1]))
    body, passed = execute(request)
    write_json(Path(request["target"]) / "result.json", {"passed": passed, "data": body})
