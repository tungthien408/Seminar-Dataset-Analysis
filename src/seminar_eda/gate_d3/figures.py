"""Benchmarks charts exported from the saved run and prefix tables."""

import csv
from pathlib import Path
from collections import defaultdict
from statistics import median

from .artifacts import digest, identity, write_csv, write_json


def plot_summary(root: Path, plan: dict, config: dict, selection: list[str]) -> None:
    from matplotlib import rc_context
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    directory = root / "figures"
    directory.mkdir(exist_ok=True)

    def plot(name, title, xlab, ylab, points, source, positions, method):
        if not points:
            return
        table = directory / f"{name}.csv"
        write_csv(table, points)
        groups = defaultdict(list)
        for row in points:
            groups[row["engine"], row["effective_mode"]].append(row)
        with rc_context(
            {
                "font.family": "DejaVu Sans",
                "font.size": 10,
                "text.color": "#172334",
                "axes.labelcolor": "#172334",
                "axes.spines.top": False,
                "axes.spines.right": False,
                "grid.color": "#DCE3EB",
                "svg.fonttype": "none",
            }
        ):
            figure = Figure(figsize=(6.5, 4), layout="constrained", facecolor="#FFFFFF")
            FigureCanvasAgg(figure)
            axes = figure.subplots()
            for (engine, mode), rows in groups.items():
                rows.sort(key=lambda row: list(positions).index(row["x"]))
                values = {row["x"]: row["time_ns"] / 1e9 for row in rows}
                axes.plot(
                    range(len(positions)),
                    [values.get(x, float("nan")) for x in positions],
                    "--o" if engine == "E1" else "-s",
                    color="#8191A5" if engine == "E1" else "#245BC5",
                    label=f"{engine} · {mode}",
                )
            axes.set_xticks(
                range(len(positions)), positions, rotation=25 if len(positions) > 5 else 0
            )
            axes.set(xlabel=xlab, ylabel=ylab)
            axes.set_title(title, loc="left", fontsize=14)
            axes.grid(axis="y")
            axes.legend(loc="best", fontsize=9)
            for extension in ("svg", "png"):
                figure.savefig(directory / f"{name}.{extension}", dpi=300)
            figure.clear()
        write_json(
            directory / f"{name}.meta.json",
            {
                "figure_id": name,
                "question": title,
                "units": "s",
                "method": method,
                "source_table": table.name,
                "source_table_sha256": digest(table),
                "input_table": f"../{source.name}",
                "input_table_sha256": digest(source),
                "code_sha256": digest(Path(__file__)),
                "plan_id": plan["plan_id"],
                "input_sha256": plan["input_sha256"],
                "config_sha256": identity(config),
                "seed": config["gate_d3"]["seed"],
                "visual_review": "PENDING",
                "limitations": "Available successful runs, descriptive medians. See coverage for missing slots.",
            },
        )

    def points(path, column, x, include):
        groups = defaultdict(list)
        with path.open(newline="", encoding="utf-8") as source:
            for row in csv.DictReader(source):
                if row.get(column) and include(row):
                    groups[row["engine"], row["effective_mode"], row[x]].append(int(row[column]))
        return [
            {
                "engine": engine,
                "effective_mode": mode,
                "x": val,
                "n_runs": len(data),
                "time_ns": median(data),
            }
            for (engine, mode, val), data in sorted(groups.items())
        ]

    if "EXP01" in selection:
        source = root / "metrics.csv"
        rows = points(
            source, "stream_processing_ns", "graph", lambda r: '"EXP01"' in r["experiments"]
        )
        plot(
            "EXP01_scalability",
            "Thời gian xử lý theo phiên bản NetFlow",
            "Phiên bản đồ thị",
            "Trung vị thời gian xử lý (s)",
            rows,
            source,
            config["experiments"]["graphs"],
            "Median of available run-level summed IF-4 step times",
        )
    if "EXP02" in selection:
        source = root / "metrics.csv"
        rows = points(source, "stream_processing_ns", "k", lambda r: '"EXP02"' in r["experiments"])
        plot(
            "EXP02_budget",
            "Thời gian xử lý theo ngân sách cạnh thiếu",
            "Ngân sách k",
            "Trung vị thời gian xử lý (s)",
            rows,
            source,
            ["0", "1"],
            "Median of available run times on M, APX35 and common Ninsertion",
        )
    if "EXP04" in selection:
        source = root / "metrics.csv"
        rows = points(
            source, "stream_processing_ns", "stream", lambda r: '"EXP04"' in r["experiments"]
        )
        plot(
            "EXP04_streams",
            "Thời gian xử lý theo luồng cập nhật",
            "Luồng cập nhật",
            "Trung vị thời gian xử lý (s)",
            rows,
            source,
            config["experiments"]["streams"],
            "Median of available run times; streams differ in edge and label mix",
        )
    if "EXP05" in selection:
        source = root / "EXP05_prefix_timing.csv"
        # One controlled stream and one graph keep the prefix trend interpretable.
        rows = points(
            source,
            "cumulative_processing_ns",
            "prefix_updates",
            lambda r: r["graph"] == "M" and r["stream_id"] == "Ninsertion/1000",
        )
        plot(
            "EXP05_cumulative",
            "Thời gian tích lũy trên M · Ninsertion",
            "Số cập nhật trong prefix",
            "Trung vị thời gian tích lũy (s)",
            rows,
            source,
            ["100", "500", "1000"],
            "Median of available per-run prefixes",
        )
