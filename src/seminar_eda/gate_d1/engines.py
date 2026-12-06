"""Run pinned engines in separate processes and validate their evidence envelopes."""

import json
import os
import re
import shutil
import signal
import subprocess
from contextlib import suppress
from pathlib import Path
from time import perf_counter, sleep

from seminar_eda.checkpoint import sha256_file
from seminar_eda.gate_b import newsp
from seminar_eda.gate_c.pilot import RF_COMMIT, RF_REMOTE

from .workload import INSERTION

APX_COMMIT = "a9d248183d11d0cb2baf29d49492b54c6a436614"
APX_REMOTE = "https://github.com/iamqthanq/Seminar_RapidFlow.git"
APX_FLAGS = [
    "--engine",
    "m2",
    "--anchor-mode",
    "dm-b",
    "--frontier-order",
    "legacy",
    "--candidate-validation",
    "legacy",
    "--neighbor-mode",
    "legacy",
    "--nlf-mode",
    "none",
    "--execution-purpose",
    "performance",
    "--resource-policy",
    "full",
    "--if3-digest",
]


def run_measured(
    command: list[str],
    log: Path,
    timeout: int,
    ram_bytes: int,
    file_bytes: int,
    cwd: Path,
) -> dict:
    argv = ["prlimit", f"--as={ram_bytes}", f"--fsize={file_bytes}", "--", *command]
    start = perf_counter()
    with log.open("xb") as output:
        output.write((json.dumps(argv) + "\n").encode())
        output.flush()
        with subprocess.Popen(
            argv, cwd=cwd, stdout=output, stderr=subprocess.STDOUT, start_new_session=True
        ) as process:
            deadline = start + timeout
            timed_out = False
            while True:
                pid, status, usage = os.wait4(process.pid, os.WNOHANG)
                if pid:
                    break
                if perf_counter() >= deadline:
                    timed_out = True
                    with suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                    _, status, usage = os.wait4(process.pid, 0)
                    break
                sleep(0.05)
            process.returncode = os.waitstatus_to_exitcode(status)
    return {
        "command": argv,
        "timeout_seconds": timeout,
        "ram_limit_bytes": ram_bytes,
        "file_limit_bytes": file_bytes,
        "exit_code": process.returncode,
        "timed_out": timed_out,
        "elapsed_seconds": round(perf_counter() - start, 6),
        "peak_rss_kib": usage.ru_maxrss,
    }


def _check_checkout(source: Path, commit: str) -> None:
    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", "-C", str(source), *args], text=True, stderr=subprocess.STDOUT, timeout=15
        ).strip()

    if Path(git("rev-parse", "--show-toplevel")).resolve() != source.resolve():
        raise ValueError(f"Expected an independent Git checkout: {source}")
    if git("rev-parse", "HEAD") != commit or git("status", "--porcelain"):
        raise ValueError(f"Expected a clean Git checkout at {commit}: {source}")


def build_engine(
    engine: str,
    work: Path,
    logs: Path,
    source: Path | None,
    rf_source: Path | None,
    ram_bytes: int,
    file_bytes: int,
) -> tuple[Path, dict]:
    """Preserve pristine upstream and build E2 as a separately identified source candidate."""
    commit, remote = (RF_COMMIT, RF_REMOTE) if engine == "rapidflow" else (APX_COMMIT, APX_REMOTE)
    index = 0
    build_steps = []

    def command(args: list[str], timeout: int = 180) -> None:
        nonlocal index
        index += 1
        log = logs / f"{engine}-build-{index:02}.log"
        measured = run_measured(args, log, timeout, ram_bytes, file_bytes, work)
        build_steps.append({**measured, "log": f"logs/{log.name}"})
        if measured["timed_out"] or measured["exit_code"]:
            raise ValueError(f"{engine} build step failed or timed out: {log.name}")

    def checkout(dest: Path, url: str, target: str) -> None:
        command(["git", "init", str(dest)])
        command(["git", "-C", str(dest), "fetch", "--depth", "1", url, target])
        command(["git", "-C", str(dest), "checkout", "--detach", "FETCH_HEAD"])
        _check_checkout(dest, target)

    if ram_bytes < 512 * 2**20:
        raise ValueError("Insufficient available RAM for native build")
    if source is None:
        source = work / f"{engine}-source"
        checkout(source, remote, commit)
    else:
        _check_checkout(source, commit)
    if engine == "e2":
        pinned_upstream = source / "baselines/rapidflow/source"
        if not pinned_upstream.exists():
            # Populate only a scratch clone, even when a local source checkout was supplied.
            if source != work / "e2-source":
                clone = work / "e2-source"
                command(["git", "clone", "--no-hardlinks", str(source), str(clone)])
                command(["git", "-C", str(clone), "checkout", "--detach", commit])
                source = clone
                pinned_upstream = source / "baselines/rapidflow/source"
            if rf_source is not None:
                _check_checkout(rf_source, RF_COMMIT)
                pinned_upstream.symlink_to(rf_source.resolve(), target_is_directory=True)
            else:
                checkout(pinned_upstream, RF_REMOTE, RF_COMMIT)
        _check_checkout(pinned_upstream, RF_COMMIT)
        source = source / "tests/native/rapidflow_apx_engines"
    build = work / f"{engine}-build"
    flags = (
        ["-DCMAKE_POLICY_VERSION_MINIMUM=3.5"]
        if engine == "rapidflow"
        else ["-DCMAKE_BUILD_TYPE=Release"]
    )
    command(["cmake", "-S", str(source), "-B", str(build), *flags])
    target = [] if engine == "rapidflow" else ["--target", "rapidflow_apx_native"]
    command(["cmake", "--build", str(build), "--parallel", "1", *target], 600)
    binary = build / (
        "streaming/RapidFlow.out" if engine == "rapidflow" else "rapidflow_apx_native"
    )
    compiler = subprocess.check_output(["c++", "--version"], text=True, timeout=10).splitlines()[0]
    return binary, {
        "status": "SUCCESS",
        "source_commit": commit,
        "source_url": remote,
        "upstream_commit": RF_COMMIT,
        "binary_sha256": sha256_file(binary),
        "compiler": compiler,
        "build_steps": build_steps,
    }


def exact_summary(log: Path, measured: dict, expected: int, stream: str) -> dict:
    captured = log.read_text(encoding="utf-8", errors="replace")

    def number(label: str) -> int | None:
        matches = re.findall(rf"^{label}:[ \t]*(\d{{1,20}})\s*$", captured, re.M)
        return int(matches[0]) if len(matches) == 1 else None

    processed = number("Edge process count")
    result = {"processed_updates": processed}
    if measured["timed_out"] or "Time out..." in captured.splitlines():
        return {**result, "status": "TIMEOUT", "reason": "RapidFlow wall or internal timeout"}
    if measured["exit_code"]:
        return {**result, "status": "FAILED", "reason": f"RapidFlow exit {measured['exit_code']}"}
    count, changed = number("Result count"), number("Positive update count")
    if (
        processed != expected
        or number("Updates num") != expected
        or count is None
        or changed is None
        or not 0 <= changed <= min(processed, count)
        or bool(changed) != bool(count)
        or "Done." not in captured.splitlines()
    ):
        return {
            **result,
            "status": "FAILED",
            "reason": "Incomplete or inconsistent RapidFlow metrics",
        }
    return {
        **result,
        "status": "SUCCESS",
        "aggregate_result_count": count,
        "entered_events": count if stream == INSERTION else None,
        "changed_updates": changed,
        "has_events": bool(count),
        "evidence": "rapidflow_reported",
    }


def approximate_summary(
    body: dict, expected_records: list, provenance: dict, query: dict, *, k: int = 1
) -> tuple[dict, list[dict]]:
    expected = len(expected_records)
    execution = body["execution"]
    step_fields = {
        "total_steps": expected,
        "attempted_steps": expected,
        "committed_steps": expected,
        "delivered_steps": expected,
        "completed_steps": expected,
        "failed_steps": 0,
        "unattempted_steps": 0,
    }
    if (
        body["status"] != "SUCCESS"
        or body["engine"] != "m2"
        or body["input_format"] != "raw_text"
        or body["ordering_policy"] != "input"
        or body["semantics_version"] != "D-R-1.0"
        or body["computed_lambda"] != query["edge_connectivity"]
        or body["query_info"]["k"] != k
        or body["if3_digest_version"] != "if3-siphash24-le-v1"
        or any(body["input_provenance"].get(key) != value for key, value in provenance.items())
        or any(execution.get(key) != value for key, value in step_fields.items())
        or len(body["steps"]) != expected
    ):
        raise ValueError("E2 report provenance, query contract or stream completeness mismatch")
    if body["dm_b"]["effective_mode"] != "dm-b":
        return {
            "status": "BLOCKED",
            "reason": "E2 DM-B did not activate",
            "processed_updates": expected,
            "e2_effective_mode": body["dm_b"]["effective_mode"],
        }, []

    counts = []
    for index, (step, (op, (u, v, label))) in enumerate(zip(body["steps"], expected_records)):
        if [step["step_index"], step["status"], step["commit_status"]] != [
            index,
            "SUCCESS",
            "COMMITTED",
        ] or [step["op"], step["u"], step["v"], step["label"]] != [
            "+" if op == b"e" else "-",
            u,
            v,
            label,
        ]:
            raise ValueError(f"E2 step identity or commit mismatch at {index + 1}")
        digest = step["if3"]
        entered, exited = digest["n_entered"], digest["n_exited"]
        if (
            type(entered) is not int
            or type(exited) is not int
            or (entered, exited) != (len(step["entered_tuples"]), len(step["exited_tuples"]))
            or digest["digest"]["count"] != entered + exited
            or (exited if op == b"e" else entered)
        ):
            raise ValueError(
                f"E2 tuple counts, digest count or transition direction mismatch at {index + 1}"
            )
        counts.append(
            {"update_index": index + 1, "entered_events": entered, "exited_events": exited}
        )
    entered = sum(row["entered_events"] for row in counts)
    exited = sum(row["exited_events"] for row in counts)
    return {
        "status": "SUCCESS",
        "processed_updates": expected,
        "entered_events": entered,
        "exited_events": exited,
        "changed_updates": sum(
            bool(row["entered_events"] or row["exited_events"]) for row in counts
        ),
        "has_events": bool(entered or exited),
        "evidence": "e2_reported_no_full_data_reference",
        "e2_effective_mode": "dm-b",
    }, counts


def run_case(
    binary: Path,
    k: int,
    query: dict,
    stream: str,
    work: Path,
    case: Path,
    workload: dict,
    limits: dict,
) -> tuple[dict, list[dict]]:
    g0 = work / newsp.INIT_NAME
    q = work / f"q-{query['selection_index']:02}.graph"
    s = work / stream
    inputs = ["-d", str(g0), "-q", str(q), "-u", str(s)]
    native = case / "engine.json"
    timeout = limits["timeout_seconds"]
    if k == 0:
        command = [str(binary), *inputs, "-num", "MAX", "-time_limit", str(timeout)]
    else:
        command = [
            str(binary),
            *APX_FLAGS,
            *inputs,
            "-k",
            str(k),
            "--output",
            str(native),
            "--max-input-bytes",
            str(512 * 2**20),
            "--max-updates",
            str(workload["streams"][stream]["records"]),
        ]
    counts = []
    log = case / "engine.log"
    file_bytes = limits["max_case_file_mib"] * 2**20
    try:
        if shutil.disk_usage(case).free < limits["disk_reserve_mib"] * 2**20 + 2 * file_bytes:
            return {
                "status": "BLOCKED",
                "reason": "Insufficient scratch disk for case evidence",
            }, []
        measured = run_measured(command, log, timeout, limits["ram_limit_bytes"], file_bytes, case)
    except OSError as error:
        return {"status": "FAILED", "reason": f"Engine launch: {error}"}, []
    try:
        expected = workload["streams"][stream]["records"]
        if k == 0:
            result = exact_summary(log, measured, expected, stream)
        elif measured["timed_out"]:
            result = {"status": "TIMEOUT", "reason": "E2 whole-process wall limit reached"}
        else:
            body = json.loads(native.read_bytes()) if native.is_file() else {}
            processed = body.get("execution", {}).get("committed_steps")
            if measured["exit_code"] != 0:
                result = {
                    "status": "FAILED",
                    "processed_updates": processed,
                    "reason": f"E2 exit {measured['exit_code']}: {body.get('error_category', 'see engine.log')}",
                }
            else:
                records = [newsp.record(line, static=False) for line in s.read_bytes().splitlines()]
                provenance = {
                    "data_graph_sha256": workload["g0"]["sha256"],
                    "query_graph_sha256": query["member_sha256"],
                    "stream_sha256": workload["streams"][stream]["sha256"],
                }
                result, counts = approximate_summary(body, records, provenance, query, k=k)
    except (KeyError, ValueError, OSError, TypeError, MemoryError) as error:
        result = {"status": "FAILED", "reason": f"Invalid engine evidence: {error}"}
    return {**measured, **result}, counts
