"""Owner-supplied launch and verification adapters for the existing IF interfaces."""

import re
import sys
from pathlib import Path

from .artifacts import decode, digest, identity, member, read_json

IF4 = "if4-v2"
HEX64 = re.compile(r"[0-9a-f]{16}")
SHA256 = re.compile(r"[0-9a-f]{64}")


def adapter(root: Path, pin: str, engine: str, *, fixtures: bool = False) -> dict:
    root = root.resolve()
    manifest = root / "engine_manifest.json"
    if digest(manifest) != pin:
        raise ValueError(f"{engine} package manifest SHA-256 differs from registry")
    body = read_json(manifest)
    if (
        body["schema_version"] != 1
        or body["engine"] != engine
        or body["scope"] != ("fixture" if fixtures else "engine-owner")
        or not re.fullmatch(r"[0-9a-f]{40}", body["source_commit"])
        or not re.fullmatch(r"[0-9a-f]{40}", body["source_tree"])
        or not body["requested_mode"]
        or not body["effective_modes"]
    ):
        raise ValueError(f"{engine} package identity is incomplete")
    for field in ("binary", "launcher", "verifier"):
        if body[field] not in body["files"]:
            raise ValueError(f"{engine} unpinned package {field}")
    for name, expected in body["files"].items():
        if digest(member(root, name)) != expected:
            raise ValueError(f"{engine} package member mismatch: {name}")
    if not fixtures:
        for field in ("if4_checker", "if5_ledger"):
            if body[field] not in body["files"]:
                raise ValueError(f"{engine} missing pinned {field}")
    return {
        **body,
        "root": str(root),
        "manifest_sha256": pin,
        "binary_sha256": body["files"][body["binary"]],
    }


def adapter_identity(package: dict) -> dict:
    return {
        key: package[key]
        for key in (
            "manifest_sha256",
            "scope",
            "source_commit",
            "source_tree",
            "binary_sha256",
            "requested_mode",
            "effective_modes",
            "timing_contract",
            "measurement_mode",
            "effective_limits",
            "build",
        )
    }


def adapter_argv(package: dict, stage: str, request: Path) -> list[str]:
    return [sys.executable, "-B", str(member(Path(package["root"]), package[stage])), str(request)]


def verify_package(package: dict) -> None:
    root = Path(package["root"])
    if digest(root / "engine_manifest.json") != package["manifest_sha256"] or any(
        digest(member(root, name)) != want for name, want in package["files"].items()
    ):
        raise ValueError("Verified engine package changed")


def natural(value: object) -> bool:
    return type(value) is int and value >= 0


def jsonl(path: Path) -> list[dict]:
    raw = path.read_bytes()
    if not raw or not raw.endswith(b"\n"):
        raise ValueError(f"Empty or incomplete JSONL: {path.name}")
    rows = [decode(line) for line in raw.splitlines()]
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError("Expected JSONL objects")
    return rows


def parse_if4(
    path: Path, run_id: str, case_id: str, engine: str, operations: list[str]
) -> tuple[list[dict], dict]:
    """Read the handoff's IF-4 v2 fields after external checker admission."""
    *steps, summary = jsonl(path)
    envelope = (summary["schema"], summary["run_id"], summary["case_id"], summary["engine"])
    if summary.get("type") != "summary" or envelope != (IF4, run_id, case_id, engine):
        raise ValueError("IF-4 schema or case/run/engine mismatch")
    for field in (
        "steps_total",
        "steps_done",
        "t_stream_ns",
        "steps_with_entered",
        "steps_with_exited",
    ):
        if not natural(summary[field]):
            raise ValueError(f"Invalid IF-4 summary {field}")
    for field in ("t_load_ns", "t_init_ns", "peak_rss_bytes", "peak_rss_max_process_bytes"):
        if summary.get(field) is not None and not natural(summary[field]):
            raise ValueError(f"Invalid IF-4 summary {field}")
    if (
        summary["steps_total"] != len(operations)
        or summary["steps_done"] != len(steps)
        or len(steps) > len(operations)
        or (summary["status"] == "PASS") != (len(steps) == len(operations))
    ):
        raise ValueError("IF-4 completion disagrees with expected stream length")
    for index, (step, op) in enumerate(zip(steps, operations)):
        if (
            step.get("type") != "step"
            or not natural(step["step_index"])
            or step["step_index"] != index
            or step["op"] != op
            or any(not natural(step[key]) for key in ("n_entered", "n_exited", "t_step_ns"))
        ):
            raise ValueError(f"Invalid IF-4 update identity or measurement at {index}")
        actual = step["digest"]
        if (
            set(actual) != {"count", "sum_h1", "xor_h2"}
            or not natural(actual["count"])
            or actual["count"] != step["n_entered"] + step["n_exited"]
            or actual["count"] >= 1 << 64
            or not all(HEX64.fullmatch(actual[key]) for key in ("sum_h1", "xor_h2"))
        ):
            raise ValueError(f"Invalid IF-3 digest at {index}")
    if summary["t_stream_ns"] != sum(step["t_step_ns"] for step in steps) or any(
        summary[f"steps_with_{kind}"] != sum(s[f"n_{kind}"] > 0 for s in steps)
        for kind in ("entered", "exited")
    ):
        raise ValueError("IF-4 summary differs from individual updates")
    return steps, summary


def verify_if5(path: Path, summary: dict, report: Path, request: dict, package: dict) -> None:
    rows = jsonl(path)
    if len(rows) != 1:
        raise ValueError("Expected exactly one IF-5 run row for this attempt")
    row = rows[0]
    expected = {
        "record": "run",
        "status": summary["status"],
        "run_id": request["run_id"],
        "case_id": request["case_id"],
        "session_id": request["session_id"],
        "engine": request["engine"],
        "repetition": request["repetition"],
        "slot_key": f"{request['case_id']}_rep{request['repetition']}_{request['engine']}",
        "order_position": (request["repetition"] - 1) * 2 + request["order_in_pair"],
        "result_file": report.name,
        "result_sha256": digest(report),
        "source_commit": package["source_commit"],
        "binary_sha256": package["binary_sha256"],
        "experiment_id": request["experiment_id"],
        "attempt": request["attempt"],
        "exit_code": 0,
    }
    for field in (
        "steps_total",
        "steps_done",
        "t_load_ns",
        "t_init_ns",
        "t_stream_ns",
        "peak_rss_bytes",
        "peak_rss_max_process_bytes",
        "n_processes",
        "steps_with_entered",
        "steps_with_exited",
        "limits",
    ):
        if field in summary:
            expected[field] = summary[field]
    if any(
        identity(row.get(key)) != identity(value) or key not in row
        for key, value in expected.items()
    ):
        raise ValueError("IF-5 ledger does not reconcile to the run and IF-4 summary")
    if (
        not isinstance(row.get("kaggle_account"), str)
        or not row["kaggle_account"].strip()
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", row.get("timestamp", ""))
        or (request["attempt"] > 1 and not str(row.get("note", "")).strip())
    ):
        raise ValueError("Invalid IF-5 account/session annotations or missing retry note")


def validate_result(folder: Path, request: dict, operations: list[str], package: dict) -> dict:
    report = folder / f"{request['run_id']}.run.jsonl"
    _, summary = parse_if4(
        report, request["run_id"], request["case_id"], request["engine"], operations
    )
    if summary["status"] != "PASS":
        raise ValueError(
            f"IF-4 incomplete prefix: {summary['steps_done']} steps; {summary['status']}"
        )
    verify_if5(folder / "if5_run.jsonl", summary, report, request, package)
    if summary["limits"] != package["effective_limits"]["if4"]:
        raise ValueError("IF-4 execution limits differ from the admitted package")
    actual = read_json(folder / "observation.json")
    expected = {
        "input_sha256": request["input_sha256"],
        "coordinates": request["coordinates"],
        "namespace": request["namespace"],
        "semantics": request["semantics"],
        "k": request["k"],
        "run_id": request["run_id"],
        "case_id": request["case_id"],
        "engine": request["engine"],
        "workload_id": request["workload_id"],
        "digest_version": request["digest_version"],
        "requested_mode": package["requested_mode"],
        "effective_limits": package["effective_limits"],
        "timing_contract": package["timing_contract"],
        "measurement_mode": package["measurement_mode"],
        "if4_check": "PASS",
        "if5_check": "PASS",
    }
    if any(
        identity(actual.get(key)) != identity(value) or key not in actual
        for key, value in expected.items()
    ):
        raise ValueError("Verified run observation differs from the admitted workload or modes")
    effective = actual["effective_mode"]
    if effective not in package["effective_modes"]:
        raise ValueError(f"Unexpected effective engine mode: {effective}")
    if effective != package["requested_mode"] and not actual.get("fallback_reason"):
        raise ValueError("Effective mode differs without a fallback reason")
    if actual.get("reporting_ns") is not None and not natural(actual["reporting_ns"]):
        raise ValueError("Invalid reporting time")
    return {"summary": summary, "observation": actual, "report": report.name}
