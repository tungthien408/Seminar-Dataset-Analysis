"""Infrastructure-only engine/verifier double. No graph matching is performed."""

import hashlib
import json
from pathlib import Path
import sys
import time

mode, request_path = sys.argv[1:]
request = json.loads(Path(request_path).read_text())
root = Path(request["report_dir"])
raw = root / f"{request['run_id']}.run.jsonl"
package = json.loads((Path(request["package_root"]) / "engine_manifest.json").read_text())
if mode == "run":
    steps = []
    for index, line in enumerate(Path(request["input_paths"]["stream"]).read_bytes().splitlines()):
        steps.append(
            {
                "type": "step",
                "step_index": index,
                "op": "-" if line[0] == 45 else "+",
                "n_entered": 0,
                "n_exited": 0,
                "t_step_ns": 10 + index,
                "digest": {"count": 0, "sum_h1": "0" * 16, "xor_h2": "0" * 16},
            }
        )
    if package.get("hang_on_attempt") == request["attempt"]:
        raw.write_text("in-flight partial")
        time.sleep(10)
    if package.get("corrupt_digest") and steps:
        steps[0]["digest"]["xor_h2"] = "0000000000000001"
    summary = {
        "type": "summary",
        "schema": "if4-v2",
        "status": "PASS",
        "run_id": request["run_id"],
        "case_id": request["case_id"],
        "engine": request["engine"],
        "steps_total": len(steps),
        "steps_done": len(steps),
        "t_stream_ns": sum(s["t_step_ns"] for s in steps),
        "t_load_ns": 1,
        "t_init_ns": 2,
        "peak_rss_bytes": 1024,
        "steps_with_entered": 0,
        "steps_with_exited": 0,
        "limits": package["effective_limits"]["if4"],
    }
    raw.write_text("".join(json.dumps(row) + "\n" for row in [*steps, summary]))
elif mode == "verify":
    summary = json.loads(raw.read_text().splitlines()[-1])
    keys = (
        "steps_total",
        "steps_done",
        "t_load_ns",
        "t_init_ns",
        "t_stream_ns",
        "peak_rss_bytes",
        "steps_with_entered",
        "steps_with_exited",
        "limits",
        "status",
    )
    ledger = {k: summary[k] for k in keys}
    ledger.update(
        {
            k: request[k]
            for k in (
                "run_id",
                "case_id",
                "session_id",
                "engine",
                "repetition",
                "experiment_id",
                "attempt",
            )
        }
    )
    ledger.update(
        record="run",
        result_file=raw.name,
        result_sha256=hashlib.sha256(raw.read_bytes()).hexdigest(),
        source_commit=package["source_commit"],
        binary_sha256=package["files"][package["binary"]],
        exit_code=0,
    )
    ledger.update(
        slot_key=f"{request['case_id']}_rep{request['repetition']}_{request['engine']}",
        order_position=(request["repetition"] - 1) * 2 + request["order_in_pair"],
        kaggle_account="fixture",
        timestamp="2026-12-07T00:00:00Z",
        note="Fixture resume attempt",
    )
    (root / "if5_run.jsonl").write_text(json.dumps(ledger) + "\n")
    obs = {
        k: request[k]
        for k in (
            "input_sha256",
            "coordinates",
            "namespace",
            "semantics",
            "k",
            "run_id",
            "case_id",
            "engine",
            "workload_id",
            "digest_version",
        )
    }
    obs.update(
        {
            k: package[k]
            for k in ("requested_mode", "effective_limits", "timing_contract", "measurement_mode")
        }
    )
    obs.update(effective_mode=package["requested_mode"], if4_check="PASS", if5_check="PASS")
    (root / "observation.json").write_text(json.dumps(obs))
