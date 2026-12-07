"""Exercise the real E2 candidate through D3 on a small subset of PILOT8."""

import argparse
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from seminar_eda.gate_d3.artifacts import digest, encode, identity, read_json, write_json  # noqa: E402
from seminar_eda.gate_d3.engines import (  # noqa: E402
    adapter,
    adapter_argv,
    jsonl,
    validate_result,
)
from seminar_eda.gate_d3.journal import Checkpoints  # noqa: E402
from seminar_eda.gate_d3.plan import make_plan, read_config, slots  # noqa: E402
from seminar_eda.gate_d3.runner import (  # noqa: E402
    _active,
    _prepare,
    _stage_engine,
    preflight,
    runner_identity,
    utc,
)
from seminar_eda.gate_d3.supervisor import environment  # noqa: E402

EXPERIMENT = "PILOT_D4"
QUERIES = {"Nquery180_6/Q_87", "Nquery150_8/Q_31"}
EXPECTED_CASES = 8
EXPECTED_CONTROLS = 30


def reject(results: list, name: str, want: str, action) -> None:
    """Capture the actual reason and require the targeted rejection."""
    try:
        action()
    except (ValueError, OSError) as error:
        if want not in str(error):
            raise AssertionError(f"{name}: unexpected failure: {error}") from error
        results.append({"control": name, "status": "REJECTED", "reason": str(error)})
    else:
        raise AssertionError(f"{name}: false acceptance")


def controls(
    scratch: Path, source: Path, pin: str, package: dict, first: Path, operations: list[str]
) -> list:
    """Mutate scratch copies and keep the original successful attempts immutable."""
    results = []
    reject(results, "bad manifest pin", "manifest SHA-256", lambda: adapter(source, "0" * 64, "E2"))
    bad = scratch / "bad-package"
    _stage_engine(adapter(source, pin, "E2"), bad)
    binary = bad / package["binary"]
    binary.chmod(0o755)
    with binary.open("ab") as out:
        out.write(b"damage")
    reject(
        results, "bad binary SHA-256", "package member mismatch", lambda: adapter(bad, pin, "E2")
    )
    shutil.copyfile(source / package["binary"], binary)
    (bad / package["if5_ledger"]).unlink()
    reject(results, "missing package file", "ledger.py", lambda: adapter(bad, pin, "E2"))

    attempt = scratch / "negative-attempt"
    attempt.mkdir()
    path = attempt / "request.json"
    request = read_json(first / "request.json")
    request["report_dir"] = str(attempt)
    write_json(path, request)

    def launch(stage: str) -> None:
        run = subprocess.run(adapter_argv(package, stage, path), capture_output=True, text=True)
        if run.returncode:
            raise ValueError((run.stderr + run.stdout).strip())

    for field, value, reason in (
        ("workload_id", "0" * 64, "Unregistered NetFlow workload_id"),
        ("case_id", "nf_xl__w" + "0" * 64 + "__k1", "mismatch: case_id"),
        ("coordinates", request["coordinates"][::-1], "mismatch: coordinates"),
        ("k", 99, "mismatch: k"),
        ("indices_sha256", "0" * 64, "mismatch: indices_sha256"),
        ("source_sha256", "0" * 64, "mismatch: source_sha256"),
        ("namespace", "fixture:unapproved", "mismatch: namespace"),
        ("run_id", "other-0001", "Run/session ID mismatch"),
        ("digest_version", "unknown", "mismatch: digest_version"),
        ("requested_mode", "m2/legacy/none/legacy", "mismatch: requested_mode"),
    ):
        write_json(path, {**request, field: value})
        reject(results, "request " + field, reason, lambda: launch("launcher"))

    bad_query = scratch / "wrong-query.graph"
    bad_query.write_bytes(Path(request["input_paths"]["query"]).read_bytes() + b"\n")
    write_json(
        path, {**request, "input_paths": {**request["input_paths"], "query": str(bad_query)}}
    )
    reject(results, "substituted query bytes", "Staged query SHA-256", lambda: launch("launcher"))
    wrong_stream = scratch / "stream-reversed.graph"
    stream_lines = Path(request["input_paths"]["stream"]).read_bytes().splitlines(keepends=True)
    wrong_stream.write_bytes(b"".join(reversed(stream_lines)))
    write_json(
        path, {**request, "input_paths": {**request["input_paths"], "stream": str(wrong_stream)}}
    )
    reject(results, "reordered updates", "Staged stream SHA-256", lambda: launch("launcher"))

    write_json(path, request)
    launch("launcher")
    report = attempt / f"{request['run_id']}.run.jsonl"
    raw = report.read_bytes()
    rows = jsonl(report)
    empty_index = next(i for i, step in enumerate(rows[:-1]) if step["digest"]["count"] == 0)
    empty = rows[empty_index]
    wrong_empty = {**empty, "digest": {**empty["digest"], "sum_h1": "0" * 15 + "1"}}
    empty_without_digest = {key: value for key, value in empty.items() if key != "digest"}
    payloads = [
        b"".join(
            encode(row) + b"\n" for row in [*rows[:empty_index], entry, *rows[empty_index + 1 :]]
        )
        for entry in (wrong_empty, empty_without_digest)
    ]
    for name, payload, reason in (
        ("truncated IF-4 output", raw[:-5], "IF-4 checker"),
        ("missing summary", b"".join(encode(row) + b"\n" for row in rows[:-1]), "summary"),
        ("nonzero empty digest", payloads[0], "Invalid IF-3 empty digest"),
        ("missing digest", payloads[1], "IF-4 checker"),
        (
            "incomplete prefix",
            encode(rows[0])
            + b"\n"
            + encode(
                {
                    **rows[-1],
                    "status": "STEP_LIMIT",
                    "steps_done": 1,
                    "steps_with_entered": int(rows[0]["n_entered"] > 0),
                    "steps_with_exited": int(rows[0]["n_exited"] > 0),
                    "t_stream_ns": rows[0]["t_step_ns"],
                    "limits": {**rows[-1]["limits"], "step_limit": 1},
                }
            )
            + b"\n",
            "IF-4 incomplete",
        ),
        (
            "wrong IF-4 run ID",
            b"".join(
                encode(row) + b"\n" for row in [*rows[:-1], {**rows[-1], "run_id": "other-0001"}]
            ),
            "run/engine mismatch",
        ),
    ):
        report.write_bytes(payload)
        reject(results, name, reason, lambda: launch("verifier"))
    report.write_bytes(raw)

    stdout_path = attempt / "native.stdout"
    receipt_path = attempt / "execution_receipt.json"
    raw_stdout, raw_receipt = stdout_path.read_bytes(), receipt_path.read_bytes()
    for field, value in (
        ("effective_mode", "m2/legacy/none/legacy"),
        ("digest_version", "unknown"),
        ("namespace", "fixture:unapproved"),
        ("query_sha256", "0" * 64),
        ("stream_sha256", "0" * 64),
    ):
        observed = read_json(stdout_path)
        write_json(stdout_path, {**observed, field: value})
        # Rehash changed stdout so the test exercises identity rather than the outer hash.
        write_json(receipt_path, {**read_json(receipt_path), "stdout_sha256": digest(stdout_path)})
        reject(
            results, "native " + field, "Native observation mismatch", lambda: launch("verifier")
        )
        stdout_path.write_bytes(raw_stdout)
        receipt_path.write_bytes(raw_receipt)
    write_json(receipt_path, {**read_json(receipt_path), "report_sha256": "0" * 64})
    reject(
        results, "wrong receipt report hash", "mismatch: report_sha256", lambda: launch("verifier")
    )
    receipt_path.write_bytes(raw_receipt)

    observation = attempt / "observation.json"
    write_json(observation, {"if4_check": "PASS", "if5_check": "PASS"})
    reject(
        results,
        "preexisting forged observation",
        "Existing verification artifact",
        lambda: launch("verifier"),
    )
    observation.unlink()
    launch("verifier")
    validate_result(attempt, request, operations, package)
    ledger = attempt / "if5_run.jsonl"
    original_ledger = ledger.read_bytes()
    ledger.write_bytes(encode({**jsonl(ledger)[0], "slot_key": "wrong"}) + b"\n")
    reject(
        results,
        "invalid ledger identity",
        "IF-5 ledger does not reconcile",
        lambda: validate_result(attempt, request, operations, package),
    )
    ledger.write_bytes(original_ledger)
    write_json(observation, {**read_json(observation), "coordinates": []})
    reject(
        results,
        "forged final observation",
        "Verified run observation differs",
        lambda: validate_result(attempt, request, operations, package),
    )
    return results


def run(workload: Path, source: Path, pin: str, evidence: Path) -> int:
    """Use unchanged D3 planning, input staging and supervised attempt execution."""
    config = read_config(ROOT / "configs")
    plan = make_plan(config, ROOT / "configs/gate_d3_manifests")
    policy = config["resource_policy"]
    selected = [
        slot
        for slot in slots(plan, config, EXPERIMENT)
        if slot["engine"] == "E2" and plan["cases"][slot["workload_id"]]["query_id"] in QUERIES
    ]
    cases = [plan["cases"][slot["workload_id"]] for slot in selected]
    if (
        len(cases) != EXPECTED_CASES
        or {case["graph"] for case in cases} != {"XS", "S"}
        or {case["updates"] for case in cases} != {100}
    ):
        raise ValueError("Expected eight preselected XS/S test workloads of 100 updates each")
    candidate = adapter(source, pin, "E2")
    evidence.mkdir()
    (evidence / "attempts").mkdir()
    (evidence / ".active").mkdir()
    session_id = f"d3_e2_validation_{uuid4().hex[:12]}"
    compatible, memory = environment()
    write_json(
        evidence / "environment.json",
        {
            "runtime": compatible,
            "available": memory,
            "policy": policy,
            "runner": runner_identity(ROOT),
            "workload_sha256": digest(workload),
            "package_manifest_sha256": pin,
            "session_id": session_id,
            "started_utc": utc(),
            "scope": "E2 integration only",
        },
    )
    committed = preflight(config, plan, EXPERIMENT, "PILOT", workload, {"E2": source})
    staged_config = deepcopy(config)
    staged_config["engine_registry"]["engines"]["E2"]["package_manifest_sha256"] = pin
    test_pin = preflight(staged_config, plan, EXPERIMENT, "PILOT", workload, {"E2": source})
    require_absent_e1 = all(
        "E1/engine_manifest.json" in c["missing"] for c in (committed, test_pin)
    )
    if not require_absent_e1 or "E1" in test_pin["packages"] or "E2" not in test_pin["packages"]:
        raise AssertionError("E1 blocks pairing while the E2 test pin loads")
    write_json(
        evidence / "preflight.json", {"committed": committed, "test_pin_in_memory": test_pin}
    )

    start = time.monotonic()
    checkpoint = Checkpoints(evidence, evidence, start, policy, {})
    deadline = start + policy["safe_stop_seconds"]
    try:
        with TemporaryDirectory(prefix="d3-e2-", dir=evidence) as tmp:
            scratch = Path(tmp).resolve()
            readonly = scratch / "mounted-package"
            shutil.copytree(source, readonly)
            (readonly / candidate["binary"]).chmod(0o444)
            staged = _stage_engine(adapter(readonly, pin, "E2"), scratch / "E2")
            if (Path(staged["root"]) / staged["binary"]).stat().st_mode & 0o777 != 0o555:
                raise AssertionError("D3 did not restore native executable permissions")
            paths_by_id = _prepare(workload, scratch / "inputs", config, plan, selected)
            outcomes = []
            for index, slot in enumerate(selected, 1):
                key = slot["workload_id"]
                case = plan["cases"][key]
                attempt = {
                    **slot,
                    "case": case,
                    "experiment_id": EXPERIMENT,
                    "attempt": 1,
                    "run_id": f"{session_id}-{index:04d}",
                    "session_id": session_id,
                    "case_id": f"nf_{case['graph'].lower()}__w{key}__k{case['k']}",
                    "execution_lock": identity(["e2-integration", pin, slot["slot_id"]]),
                    "started_utc": utc(),
                }
                row = _active(
                    evidence,
                    attempt,
                    paths_by_id[key],
                    config,
                    staged,
                    policy,
                    checkpoint,
                    deadline,
                )
                outcome = {k: case[k] for k in ("graph", "query_id", "k", "stream", "updates")}
                outcome.update(
                    {k: row[k] for k in ("run_id", "status", "reason", "effective_mode")}
                )
                if row["status"] == "SUCCESS":
                    folder = evidence / row["artifact_dir"]
                    steps = jsonl(folder / row["outcome"]["report"])[:-1]
                    observation = row["outcome"]["observation"]
                    outcome["verified_updates"] = len(steps)
                    outcome.update({key: observation[key] for key in ("if4_check", "if5_check")})
                    for field in ("n_entered", "n_exited"):
                        outcome[field] = sum(step[field] for step in steps)
                outcomes.append(outcome)
                write_json(evidence / "smoke-summary.json", outcomes)
                print(outcome, flush=True)
            verified = [
                row
                for row in outcomes
                if row["status"] == "SUCCESS"
                and row["verified_updates"] == 100
                and row["if4_check"] == row["if5_check"] == "PASS"
            ]
            results = []
            if verified:
                folder = evidence / "attempts" / verified[0]["run_id"]
                key = read_json(folder / "request.json")["workload_id"]
                results = controls(
                    scratch, source, pin, staged, folder, paths_by_id[key]["operations"]
                )
            write_json(evidence / "negative-controls.json", results)
            print(f"{len(results)} negative controls rejected", flush=True)
            print(f"{len(verified)}/{EXPECTED_CASES} workloads verified", flush=True)
            return 0 if len(verified) == EXPECTED_CASES and len(results) == EXPECTED_CONTROLS else 1
    finally:
        checkpoint.executor.shutdown()


def main() -> int:
    """Read paths and a separately supplied candidate manifest checksum."""
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("--workload", "--package", "--evidence"):
        parser.add_argument(arg, type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args()
    return run(
        args.workload.resolve(),
        args.package.resolve(),
        args.manifest_sha256,
        args.evidence.resolve(),
    )


if __name__ == "__main__":
    raise SystemExit(main())
