"""Bounded k=0 smoke using pristine RapidFlow on a checked NewSP workload."""

import json
import os
import re
import shutil
import signal
import subprocess
from contextlib import suppress
from hashlib import sha256
from itertools import islice
from pathlib import Path
from time import perf_counter, sleep
from zipfile import ZipFile

from seminar_eda.checkpoint import sha256_file
from seminar_eda.gate_b import newsp
from seminar_eda.gate_b.records import lines

RF_COMMIT = "2ea4f4c35bcee95940a5e6c17a74a2a111afc2c1"
RF_REMOTE = "https://github.com/shixuansun/RapidFlow.git"
STREAM_NAME = "Ninsertion.graph"


def prefix_bytes(stream, limit: int) -> bytes:
    """Retain the source's first records and original ordering from G0."""
    return b"".join(islice(lines(stream), limit))


def choose_queries(query_rows: list[dict], limit: int) -> list[dict]:
    candidates = [
        row
        for row in query_rows
        if row.get("e2_query_structure") == "PASS_K0" and row["dense_zero_based_ids"]
    ]
    first = {}
    for row in sorted(candidates, key=lambda r: (r["vertices"], r["path"])):
        first.setdefault((row["topology"], row["vertices"]), row)
    by_topology = {}
    for row in first.values():
        by_topology.setdefault(row["topology"], row)
    primary = list(by_topology.values())
    return (primary + [row for row in first.values() if row not in primary])[:limit]


def _build(work: Path, source: Path | None, log: Path) -> Path:
    def command(argv: list[str], timeout: int = 140) -> None:
        with log.open("ab") as output:
            output.write((json.dumps(argv) + "\n").encode())
            output.flush()
            subprocess.run(
                argv, stdout=output, stderr=subprocess.STDOUT, check=True, timeout=timeout
            )

    if source is None:
        source = work / "rapidflow"
        command(["git", "init", str(source)])
        command(["git", "-C", str(source), "fetch", "--depth", "1", RF_REMOTE, RF_COMMIT])
        command(["git", "-C", str(source), "checkout", "--detach", "FETCH_HEAD"])
    current = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True)
    status = subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"], text=True)
    if current.strip() != RF_COMMIT or status.strip():
        raise ValueError("RapidFlow source must be clean at the audited commit")
    build = work / "build"
    command(["cmake", "-S", str(source), "-B", str(build), "-DCMAKE_POLICY_VERSION_MINIMUM=3.5"])
    command(["cmake", "--build", str(build), "--parallel", "2"])
    return build / "streaming/RapidFlow.out"


def _run_measured(command: list[str], log: Path, timeout: int) -> tuple:
    """Reap the Linux child directly for its own peak RSS and bounded wall time."""
    started = perf_counter()
    with (
        log.open("wb") as captured,
        subprocess.Popen(
            command,
            stdout=captured,
            stderr=subprocess.STDOUT,
        ) as process,
    ):
        while True:
            pid, status, usage = os.wait4(process.pid, os.WNOHANG)
            if pid:
                process.returncode = os.waitstatus_to_exitcode(status)
                return process.returncode, perf_counter() - started, usage.ru_maxrss
            if perf_counter() - started >= timeout:
                with suppress(ProcessLookupError):
                    os.kill(process.pid, signal.SIGKILL)
                _, status, usage = os.wait4(process.pid, 0)
                process.returncode = os.waitstatus_to_exitcode(status)
                return None, perf_counter() - started, usage.ru_maxrss
            sleep(0.05)


def run_pilot(
    archive_path: Path,
    dataset: dict,
    dynamics: dict,
    query_data: dict,
    config: dict,
    work: Path,
    output: Path,
    rf_source: Path | None,
) -> dict:
    selected = choose_queries(
        [
            row
            for row in query_data["queries"]
            if row.get("valid_simple")
            and row["edge_labels"].keys() <= (dataset.get("edge_label_records") or {}).keys()
            and row["vertex_labels"].keys() <= (dataset.get("vertex_label_records") or {}).keys()
        ],
        config["pilot_query_limit"],
    )
    stream = dynamics["streams"].get(STREAM_NAME, {})
    if (
        dataset["scope"] != "complete_file"
        or dataset["data_quality"] != "PASS_IN_SCOPE"
        or stream.get("replay_status") != "success"
        or stream.get("scope") != "complete_file"
        or not selected
    ):
        return {
            "status": "BLOCKED",
            "reason": "Requires full G0 QC, valid complete insertion replay and Q",
        }
    with ZipFile(archive_path) as archive:
        _, named, _ = newsp._inventory(archive, 536870912)
        with archive.open(named[newsp.INIT_NAME]) as g0:
            # RF's CSR builder indexes directly by source vertex IDs.
            index = 0
            for line in lines(g0):
                if not line.startswith(b"v "):
                    break
                item = newsp.record(line, static=True)
                if not item or item[1][0] != index:
                    return {"status": "BLOCKED", "reason": "RF requires ordered dense vertex IDs"}
                index += 1
            if index != dataset["vertex_records"]:
                return {"status": "BLOCKED", "reason": "RF requires vertices before edges"}
        reserve = config["disk_reserve_mib"] * 1024**2
        expanded = archive.getinfo(named[newsp.INIT_NAME]).file_size
        if shutil.disk_usage(work).free < reserve + expanded:
            return {"status": "BLOCKED", "reason": "Insufficient disk to stage expanded NetFlow G0"}
        g_path = work / "G0.graph"
        with archive.open(named[newsp.INIT_NAME]) as source, g_path.open("xb") as target:
            shutil.copyfileobj(source, target)
        s_path = work / "S.graph"
        with archive.open(named[STREAM_NAME]) as source:
            s_path.write_bytes(prefix_bytes(source, config["pilot_update_prefix"]))
        input_meta = {
            "source_commit": RF_COMMIT,
            "g0_sha256": sha256_file(g_path),
            "stream_prefix_sha256": sha256_file(s_path),
            "stream_member": named[STREAM_NAME],
            "prefix_records": len(s_path.read_bytes().splitlines()),
            "selected_queries": [row["path"] for row in selected],
            "k": 0,
        }
        try:
            binary = _build(work, rf_source, output / "rapidflow_build.log")
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            return {**input_meta, "status": "BLOCKED", "reason": f"RapidFlow build: {error}"}
        compiler = subprocess.check_output(["c++", "--version"], text=True).splitlines()[0]
        cases = []
        for index, row in enumerate(selected):
            with archive.open(row["path"]) as source:
                raw = source.read()
            q_path = work / "Q.graph"
            # Match the query adapter's documented EOF handling. Retain both digests.
            q_path.write_bytes(
                b"\n".join(raw.splitlines()[: row["lines"] - row["trailing_blank_lines"]]) + b"\n"
            )
            command = [
                str(binary),
                "-d",
                str(g_path),
                "-q",
                str(q_path),
                "-u",
                str(s_path),
                "-num",
                "MAX",
                "-time_limit",
                "25",
            ]
            case_log = output / f"rapidflow_case_{index}.log"
            exit_code, elapsed, rss = _run_measured(command, case_log, 38)
            captured_text = case_log.read_text(errors="replace")
            matches = re.findall(r"^Result count:[ \t]*(\d+)$", captured_text, re.M)
            processed = re.findall(r"^Edge process count:[ \t]*(\d+)$", captured_text, re.M)
            complete = processed == [str(input_meta["prefix_records"])]
            internal_timeout = exit_code is None or (
                len(processed) == 1 and (not complete or elapsed >= 25)
            )
            count = (
                int(matches[0])
                if exit_code == 0 and len(matches) == 1 and complete and not internal_timeout
                else None
            )
            cases.append(
                {
                    "query": row["path"],
                    "query_source_sha256": sha256(raw).hexdigest(),
                    "query_pilot_sha256": sha256_file(q_path),
                    "topology": row["topology"],
                    "command_arguments": command,
                    "status": "SUCCESS"
                    if count is not None
                    else "PARTIAL"
                    if internal_timeout
                    else "FAILED",
                    "exit_code": exit_code,
                    "elapsed_seconds": elapsed,
                    "peak_rss_kib": rss,
                    "processed_updates": int(processed[0]) if len(processed) == 1 else None,
                    "aggregate_result_count": count,
                    "has_events": bool(count) if count is not None else None,
                    "output_semantics": "RapidFlow scalar aggregate; no per-update tuple verification",
                }
            )
    success = all(case["status"] == "SUCCESS" for case in cases)
    return {
        **input_meta,
        "binary_sha256": sha256_file(binary),
        "compiler": compiler,
        "status": "SUCCESS" if success else "PARTIAL",
        "cases": cases,
        "reason": "Full G0, original insertion prefix, k=0"
        if success
        else "Pilot has censored or failed cases",
    }
