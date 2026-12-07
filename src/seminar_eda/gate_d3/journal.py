"""Durable attempt journal, pair selection and asynchronous evidence snapshots."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time

from .artifacts import archive_files, encode, identity, member, read_json, verify_zip, write_json
from .engines import jsonl, verify_if5

ARCHIVE_MANIFEST = "archive_manifest.json"
SINGLE_ENGINE_EVIDENCE = "D3_SINGLE_ENGINE_PILOT"
TERMINAL = {"SUCCESS", "FAILED", "TIMEOUT", "RESOURCE_LIMIT", "BLOCKED"}


def evidence_kind(lock: dict) -> str:
    return SINGLE_ENGINE_EVIDENCE if "single_engine" in lock else "D3_EVIDENCE"


def _checkpoint_meta(path: Path, experiment: str, lock: dict) -> dict:
    verified = verify_zip(path, ARCHIVE_MANIFEST, "files")
    for key, expected in (
        ("kind", evidence_kind(lock)),
        ("experiment", experiment),
        ("compatibility_id", lock["compatibility_id"]),
    ):
        if verified.get(key) != expected:
            raise ValueError(f"Resume identity mismatch: {key}")
    return verified


def _attempt_rows(run: Path) -> list[dict]:
    ledger = run / "run_ledger.jsonl"
    return jsonl(ledger) if ledger.stat().st_size else []


def _pair_selection(rows: list[dict], assigned: list[dict], *, partial: bool = False) -> dict:
    """Select completed pairs, or the newest single-session partial attempt for each pair."""
    pairs = {}
    for row in rows:
        if row["status"] == "SESSION_INTERRUPTED":
            continue
        key = (row["workload_id"], row["repetition"])
        attempts = pairs.setdefault(key, {})
        attempts.setdefault(row["session_id"], {})[row["engine"]] = row
    selected = {}
    for row in assigned:
        attempts = pairs.get((row["workload_id"], row["repetition"]), {})
        complete = next((group for group in attempts.values() if len(group) == 2), None)
        group = complete or (next(reversed(attempts.values()), {}) if partial else {})
        if row["engine"] in group:
            selected[row["slot_id"]] = group[row["engine"]]
    return selected


def completed_slots(rows: list[dict], assigned: list[dict], single_engine: str | None) -> dict:
    if single_engine is None:
        return _pair_selection(rows, assigned)
    return {
        row["slot_id"]: row
        for row in rows
        if row["engine"] == single_engine and row["status"] in TERMINAL
    }


def _append(run: Path, row: dict) -> None:
    with (run / "run_ledger.jsonl").open("ab") as out:
        out.write(encode(row) + b"\n")
        out.flush()
        os.fsync(out.fileno())


def _progress(
    run: Path,
    rows: list[dict],
    assigned: list[dict],
    reused: list[dict],
    session_id: str,
    active: dict | None = None,
    *,
    single_engine: str | None = None,
) -> dict:
    selected = completed_slots(rows, assigned, single_engine)
    outcomes = Counter(row["status"] for row in selected.values())
    partial = [row for row in rows if row["slot_id"] not in selected]
    result = {
        "session_id": session_id,
        "assigned": len(assigned),
        "completed": len(selected),
        "terminal_attempts_recorded": sum(row["status"] in TERMINAL for row in rows),
        "pending": len(assigned) - len(selected),
        "statuses": dict(outcomes),
        "reused_executions": len(reused),
        "dependency_status": "MISSING_DEPENDENCY" if reused else "NOT_APPLICABLE",
        "historical_partial_attempts": len(partial),
        "in_flight": active,
    }
    write_json(run / "progress.json", result)
    return result


class Checkpoints:
    """Freeze immutable completed files and write archives on a background worker."""

    def __init__(self, run: Path, output: Path, start: float, policy: dict, meta: dict):
        self.run, self.output, self.start = run, output, start
        self.policy, self.meta = policy, meta
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.mid = None
        self.mid_attempted = False
        self.archives = {}
        self.errors = {}

    def tick(self) -> None:
        if (
            not self.mid_attempted
            and time.monotonic() - self.start >= self.policy["checkpoint_seconds"]
        ):
            self.mid_attempted = True
            try:
                self.mid = self.submit("checkpoint_11h")
            except (OSError, ValueError) as error:
                self.errors["checkpoint_11h"] = str(error)

    def submit(self, label: str):
        temp = TemporaryDirectory(dir=self.run.parent, prefix=".d3-snapshot-")
        snapshot = Path(temp.name)
        mutable = {"progress.json", "run_ledger.jsonl"}
        try:
            for path in self.run.rglob("*"):
                if not path.is_file() or path.relative_to(self.run).parts[0] == ".active":
                    continue
                rel = path.relative_to(self.run)
                target = snapshot / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                if rel.as_posix() in mutable:
                    shutil.copyfile(path, target)
                else:
                    os.link(path, target)
        except BaseException:
            temp.cleanup()
            raise

        def archive():
            try:
                prefix = self.meta["experiment"]
                if self.meta.get("kind") == SINGLE_ENGINE_EVIDENCE:
                    prefix += f"_single_{self.meta['single_engine']}"
                name = f"{prefix}_{label}_{self.meta['session_id']}.zip"
                target = self.output / name
                checksum = archive_files(
                    target,
                    snapshot,
                    [p for p in snapshot.rglob("*") if p.is_file()],
                    {**self.meta, "archive_role": label},
                    self.policy["disk_reserve_bytes"],
                )
                return {"path": str(target), "sha256": checksum}
            finally:
                temp.cleanup()

        return self.executor.submit(archive)

    def finish(self, pending: int) -> None:
        label = "checkpoint_latest" if pending else "evidence_final"
        try:
            try:
                final = self.submit(label)
            except (OSError, ValueError) as error:
                final = None
                self.errors[label] = str(error)
            for key, task in (("checkpoint_11h", self.mid), (label, final)):
                if task is not None:
                    try:
                        self.archives[key] = task.result()
                    except (OSError, ValueError) as error:
                        self.errors[key] = str(error)
        finally:
            self.executor.shutdown()


def _verified_history(run: Path, assigned: list[dict], lock: dict) -> list[dict]:
    rows = _attempt_rows(run)
    expected = {slot["slot_id"]: slot for slot in assigned}
    seen = set()
    for row in rows:
        slot = expected[row["slot_id"]]
        slot_lock = identity([lock["compatibility_id"], slot["slot_id"]])
        attempt_file = member(run, row["artifact_dir"]) / "attempt.json"
        if (
            row["run_id"] in seen
            or row["execution_lock"] != slot_lock
            or row["execution_id"] != identity([slot_lock, row["effective_mode"]])
            or any(row.get(key) != value for key, value in slot.items())
            or read_json(attempt_file) != row
        ):
            raise ValueError("Invalid, duplicate or incompatible restored attempt")
        if row["status"] == "SUCCESS":
            folder = attempt_file.parent
            raw_report = member(folder, row["outcome"]["report"])
            request = read_json(folder / "request.json")
            verify_if5(
                folder / "if5_run.jsonl",
                row["outcome"]["summary"],
                raw_report,
                request,
                lock["engines"][row["engine"]],
            )
        seen.add(row["run_id"])
    if seen != {p.name for p in (run / "attempts").iterdir()}:
        raise ValueError("Attempt directory inventory differs from the ledger")
    return rows
