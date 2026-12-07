"""Run and paired repetition metrics with explicit unavailable values."""

from statistics import mean, median, stdev, variance


def percentile(values: list[int | float], probability: float) -> float | None:
    """Linear interpolation at (n - 1) × probability."""
    if not values:
        return None
    ordered = sorted(values)
    location = (len(ordered) - 1) * probability
    low = int(location)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (location - low)


def describe(values: list[int | float], expected: int) -> dict:
    if not values:
        return {
            "n_valid": 0,
            "n_expected": expected,
            "mean": None,
            "median": None,
            "sample_variance": None,
            "sample_stddev": None,
            "cv_percent": None,
            "min": None,
            "max": None,
            "iqr": None,
            "values": [],
        }
    avg = mean(values)
    std = stdev(values) if len(values) > 1 else None
    return {
        "n_valid": len(values),
        "n_expected": expected,
        "mean": avg,
        "median": median(values),
        "sample_variance": variance(values) if len(values) > 1 else None,
        "sample_stddev": std,
        "cv_percent": 100 * std / avg if std is not None and avg else None,
        "min": min(values),
        "max": max(values),
        "iqr": percentile(values, 0.75) - percentile(values, 0.25),
        "values": values,
    }


def event_signature(steps: list[dict]) -> tuple[list, list]:
    return ([(s["n_entered"], s["n_exited"]) for s in steps], [s["digest"] for s in steps])


def run_metrics(row: dict, steps: list[dict], summary: dict) -> dict:
    measured = row["measurement"]
    latency = [s["t_step_ns"] for s in steps]
    inserts = [s["t_step_ns"] for s in steps if s["op"] == "+"]
    deletes = [s["t_step_ns"] for s in steps if s["op"] == "-"]
    stream = summary["t_stream_ns"]
    return {
        "loading_ns": summary.get("t_load_ns"),
        "initialization_ns": summary.get("t_init_ns"),
        "stream_processing_ns": stream,
        "end_to_end_ns": measured["outer_wall_ns"],
        "reporting_ns": row["outcome"]["observation"].get("reporting_ns"),
        "latency_p50_ns": percentile(latency, 0.50),
        "latency_p95_ns": percentile(latency, 0.95),
        "latency_p99_ns": percentile(latency, 0.99),
        "insertion_latency_p50_ns": percentile(inserts, 0.50),
        "insertion_latency_p95_ns": percentile(inserts, 0.95),
        "insertion_latency_p99_ns": percentile(inserts, 0.99),
        "deletion_latency_p50_ns": percentile(deletes, 0.50),
        "deletion_latency_p95_ns": percentile(deletes, 0.95),
        "deletion_latency_p99_ns": percentile(deletes, 0.99),
        "throughput_updates_s": len(steps) * 1e9 / stream if stream else None,
        "sampled_peak_tree_rss_bytes": measured["sampled_peak_tree_rss_bytes"],
        "if4_reported_peak_rss_bytes": summary.get("peak_rss_bytes"),
        "if4_peak_max_process_rss_bytes": summary.get("peak_rss_max_process_bytes"),
        "max_sampled_processes": measured.get("sampled_max_processes"),
        "max_sampled_threads": measured.get("sampled_max_threads"),
        "entered": sum(s["n_entered"] for s in steps),
        "exited": sum(s["n_exited"] for s in steps),
        "event_volume": sum(s["n_entered"] + s["n_exited"] for s in steps),
    }
