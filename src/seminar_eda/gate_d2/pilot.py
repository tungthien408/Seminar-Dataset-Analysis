"""Bounded RF69 IF-3 diagnostics with original NewSP IDs."""

import json
import re
import shutil
import signal
from pathlib import Path

from seminar_eda.checkpoint import sha256_file
from seminar_eda.gate_d1.engines import APX_FLAGS, approximate_summary, run_measured


def failure_status(measured: dict, log: str) -> str:
    if measured["timed_out"]:
        return "TIMEOUT"
    if measured["exit_code"] in {-signal.SIGXFSZ, -signal.SIGXCPU} or re.search(
        r"MemoryError|bad_alloc|cannot allocate memory|File too large|"
        r"RESOURCE_LIMIT|\bOOM\b|\bENOSPC\b|No space left",
        log,
        re.I,
    ):
        return "RESOURCE_LIMIT"
    return "FAILED"


def run_case(
    target: Path,
    binary: Path,
    g0: Path,
    query: Path,
    stream: Path,
    rows: list,
    case: dict,
    limits: dict,
) -> dict:
    # RF69 IF-4 rejects a finite address-space limit. The IF-3 route retains native tuples,
    # so both the update prefix and each native output file are bounded.
    native = target / "engine.json"
    log = target / "engine.log"
    command = [
        str(binary),
        *APX_FLAGS,
        "-d",
        str(g0),
        "-q",
        str(query),
        "-u",
        str(stream),
        "-k",
        str(case["k"]),
        "--max-updates",
        str(len(rows)),
        "--output",
        str(native),
    ]
    byte_limit = limits["max_case_file_mib"] * 2**20
    if shutil.disk_usage(target).free < limits["disk_reserve_mib"] * 2**20 + 2 * byte_limit:
        return {"status": "BLOCKED", "reason": "Insufficient pilot scratch disk"}
    measured = {}
    try:
        measured = run_measured(
            command,
            log,
            limits["pilot_timeout_seconds"],
            limits["ram_limit_bytes"],
            byte_limit,
            target,
        )
        captured = log.read_text(encoding="utf-8", errors="replace")
        if measured["timed_out"]:
            return {**measured, "status": "TIMEOUT", "reason": "Whole-process wall timeout"}
        body = {}
        if native.is_file():
            try:
                body = json.loads(native.read_bytes())
            except ValueError:
                if not measured["exit_code"]:
                    raise
        if measured["exit_code"]:
            native_reason = body.get("error_category", "")
            last_line = next(
                (line for line in reversed(captured.splitlines()[1:]) if line.strip()), ""
            )
            reason = last_line or native_reason or f"Engine exit {measured['exit_code']}"
            return {
                **measured,
                "status": failure_status(measured, captured + native_reason),
                "reason": reason[:500],
                "processed_updates": body.get("execution", {}).get("committed_steps"),
            }
        provenance = {
            "data_graph_sha256": sha256_file(g0),
            "query_graph_sha256": sha256_file(query),
            "stream_sha256": sha256_file(stream),
        }
        records = [(row.operation, (row.u, row.v, row.label)) for row in rows]
        result, counts = approximate_summary(body, records, provenance, case, k=case["k"])
        if result["status"] != "SUCCESS":
            return {**measured, **result}
        peak_events = max(row["entered_events"] + row["exited_events"] for row in counts)
        return {
            **measured,
            **result,
            "status": "SUCCESS_WITH_EVENTS" if result["has_events"] else "SUCCESS_WITHOUT_EVENTS",
            "max_events_per_update": peak_events,
            "event_volume_warning": peak_events >= 10_000,
            "evidence": "RF69 shared IF-3 digest and bounded native tuples",
        }
    except (OSError, ValueError, KeyError, TypeError, MemoryError) as error:
        failed = measured or {"timed_out": False, "exit_code": 1}
        return {
            **measured,
            "status": failure_status(failed, type(error).__name__ + str(error)),
            "reason": str(error),
        }
