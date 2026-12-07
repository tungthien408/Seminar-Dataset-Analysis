"""Linux CPU-session budget and sampled whole-engine RSS monitoring."""

from collections import namedtuple
from contextlib import suppress
import importlib.metadata
import os
import platform
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

Process = namedtuple("Process", "pid parent group start rss threads state")


def _memory() -> dict:
    info = {
        line.split(":")[0]: int(line.split()[1]) * 1024
        for line in Path("/proc/meminfo").read_text().splitlines()
        if line.startswith(("MemTotal:", "MemAvailable:"))
    }
    limits = []
    for line in Path("/proc/self/cgroup").read_text().splitlines():
        _, controllers, path = line.split(":", 2)
        if controllers not in ("", "memory") and "memory" not in controllers.split(","):
            continue
        mount = Path("/sys/fs/cgroup") if not controllers else Path("/sys/fs/cgroup/memory")
        for folder in [mount / path.lstrip("/"), *(mount / path.lstrip("/")).parents]:
            if not folder.is_relative_to(mount):
                break
            files = (
                ("memory.max", "memory.current")
                if not controllers
                else ("memory.limit_in_bytes", "memory.usage_in_bytes")
            )
            try:
                limit, used = [(folder / name).read_text().strip() for name in files]
            except OSError:
                continue
            if limit.isdigit() and int(limit) < 1 << 60:
                limits.append((int(limit), int(used)))
    return {
        "host_ram_bytes": info["MemTotal"],
        "host_available_bytes": info["MemAvailable"],
        "cgroup_ram_bytes": min((limit for limit, _ in limits), default=None),
        "available_bytes": min([info["MemAvailable"], *(limit - used for limit, used in limits)]),
        "cgroup_writable": os.access("/sys/fs/cgroup/cgroup.subtree_control", os.W_OK),
    }


def environment() -> tuple[dict, dict]:
    cpu = Path("/proc/cpuinfo").read_text().splitlines()

    def field(key):
        return sorted(
            {row.split(":", 1)[1].strip() for row in cpu if row.split(":", 1)[0].strip() == key}
        )

    memory = _memory()
    compatible = {
        "os": platform.platform(),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "python": sys.version,
        "libc": platform.libc_ver(),
        "cpu_model": field("model name"),
        "cpu_features": field("flags"),
        "affinity_cpu_count": len(os.sched_getaffinity(0)),
        "cpu_count": os.cpu_count(),
        "host_ram_bytes": memory["host_ram_bytes"],
        "cgroup_ram_bytes": memory["cgroup_ram_bytes"],
        "python_packages": sorted(
            [dist.metadata["Name"], dist.version]
            for dist in importlib.metadata.distributions()
            if dist.metadata["Name"]
        ),
        "cpu_quota": (
            Path("/sys/fs/cgroup/cpu.max").read_text().strip()
            if Path("/sys/fs/cgroup/cpu.max").is_file()
            else None
        ),
        "thread_runtime_environment": {
            key: os.environ[key]
            for key in (
                "OMP_NUM_THREADS",
                "OMP_DYNAMIC",
                "OPENBLAS_NUM_THREADS",
                "MKL_NUM_THREADS",
                "MALLOC_ARENA_MAX",
                "LD_PRELOAD",
                "LD_LIBRARY_PATH",
            )
            if key in os.environ
        },
    }
    return compatible, memory


def _proc_stat(path: Path, page_size: int) -> Process:
    text = path.read_bytes()
    fields = text[text.rfind(b")") + 2 :].split()
    return Process(
        int(path.parent.name),
        int(fields[1]),
        int(fields[2]),
        int(fields[19]),
        max(0, int(fields[21])) * page_size,
        int(fields[17]),
        fields[0],
    )


def _tree(root: int, known: dict[int, int]) -> list[Process]:
    procs = {}
    page = os.sysconf("SC_PAGE_SIZE")
    for path in Path("/proc").glob("[0-9]*/stat"):
        with suppress(OSError, ValueError, IndexError):
            item = _proc_stat(path, page)
            procs[item.pid] = item
    selected = {
        p.pid
        for p in procs.values()
        if (p.pid == root and known.get(root, p.start) == p.start)
        or p.group == root
        or known.get(p.pid) == p.start
    }
    while True:
        extended = selected | {p.pid for p in procs.values() if p.parent in selected}
        if extended == selected:
            break
        selected = extended
    return [procs[pid] for pid in selected]


def _signal(root: int, processes: list[Process], signum: int) -> None:
    if any(item.group == root for item in processes):
        with suppress(ProcessLookupError):
            os.killpg(root, signum)
    for item in processes:
        if item.group != root:
            with suppress(OSError, ValueError, IndexError):
                current = _proc_stat(Path(f"/proc/{item.pid}/stat"), os.sysconf("SC_PAGE_SIZE"))
                if current.start == item.start:
                    os.kill(item.pid, signum)


def supervise(
    command: list[str],
    cwd: Path,
    log: Path,
    policy: dict,
    deadline: float,
    tick,
    *,
    clock=time.monotonic,
    on_launch=None,
    run_timeout: bool = True,
) -> dict:
    """Run a single process group and enforce a sampled RSS threshold."""
    start = clock()
    peak = procs = threads = samples = 0
    status, reason = "FAILED", None
    exit_code = None
    with log.open("xb") as output:
        try:
            process = subprocess.Popen(
                command, cwd=cwd, stdout=output, stderr=subprocess.STDOUT, start_new_session=True
            )
        except OSError as error:
            reason = str(error)
        else:
            known = {}
            try:
                if on_launch:
                    on_launch(process.pid)
                while True:
                    tick()
                    now = clock()
                    active = _tree(process.pid, known)
                    known.update({item.pid: item.start for item in active})
                    summed = sum(item.rss for item in active)
                    if active:
                        samples += 1
                        peak = max(peak, summed)
                        procs = max(procs, len(active))
                        threads = max(threads, sum(item.threads for item in active))
                    exit_code = process.poll()
                    timeout = policy["execution_timeout_seconds"] if run_timeout else None
                    if summed > policy["memory_bytes"]:
                        status, reason = (
                            "RESOURCE_LIMIT",
                            "sampled aggregate process-tree RSS exceeded",
                        )
                    elif now >= deadline:
                        status, reason = "SESSION_INTERRUPTED", "session safe-stop deadline"
                    elif shutil.disk_usage(cwd).free < policy["disk_reserve_bytes"]:
                        status, reason = "RESOURCE_LIMIT", "available disk below session reserve"
                    elif timeout is not None and now - start >= timeout:
                        status, reason = "TIMEOUT", "configured whole-engine wall timeout"
                    elif exit_code is not None:
                        if active and any(p.pid != process.pid and p.state != b"Z" for p in active):
                            status, reason = "FAILED", "engine exited while workers were still live"
                        elif exit_code:
                            status, reason = "FAILED", f"process exited {exit_code}"
                        else:
                            status = "SUCCESS"
                        break
                    if reason:
                        break
                    time.sleep(min(policy["sample_seconds"], max(0, deadline - now)))
            finally:
                active = _tree(process.pid, known)
                if active:
                    _signal(process.pid, active, signal.SIGTERM)
                    with suppress(subprocess.TimeoutExpired):
                        process.wait(timeout=policy["process_stop_grace_seconds"])
                    _signal(process.pid, _tree(process.pid, known), signal.SIGKILL)
                if process.poll() is None:
                    process.kill()
                exit_code = process.wait()
    return {
        "status": status,
        "reason": reason,
        "exit_code": exit_code,
        "outer_wall_ns": round((clock() - start) * 1e9),
        "sampled_peak_tree_rss_bytes": peak if samples else None,
        "sampled_max_processes": procs if samples else None,
        "sampled_max_threads": threads if samples else None,
        "rss_samples": samples,
        "rss_sample_interval_seconds": policy["sample_seconds"],
        "memory_enforcement": policy["monitor"],
    }
