"""Export a Gate B figure from the verified summary table."""

import csv
from collections import Counter
from pathlib import Path

from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from seminar_eda.checkpoint import sha256_file, write_json

FIGURE_FILES = (
    "snb_update_operations.svg",
    "snb_update_operations.png",
    "snb_update_operations.meta.json",
)


def plot_snb_updates(summary: Path, provenance: dict) -> tuple[str, ...]:
    counts = Counter()
    scopes = set()
    with summary.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["scope"].startswith("updates/") and row["metric"].startswith("operation_"):
                counts[int(row["metric"].removeprefix("operation_"))] += int(row["value"])
                scopes.add(row["scope"])
    if not counts:
        return ()
    sizes = sorted(counts)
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
        bars = axes.bar(sizes, [counts[operation] for operation in sizes], color="#245BC5")
        axes.bar_label(bars, padding=3)
        axes.set_ylim(0, max(counts.values()) * 1.16)
        axes.set_xticks(sizes)
        axes.set_xlabel("Mã thao tác Interactive v1")
        axes.set_ylabel("Số dòng có prefix hợp lệ")
        axes.set_title("Thao tác SNB SF0.1 trong phần đã kiểm tra", loc="left", fontsize=14)
        axes.grid(axis="y")
        axes.set_axisbelow(True)
        figure.savefig(summary.parent / FIGURE_FILES[0], facecolor="#FFFFFF")
        figure.savefig(summary.parent / FIGURE_FILES[1], dpi=300, facecolor="#FFFFFF")
        figure.clear()
    write_json(
        summary.parent / FIGURE_FILES[2],
        {
            **provenance,
            "figure_id": "snb_update_operations",
            "question": "Các mã thao tác xuất hiện bao nhiêu lần trong phần đã kiểm tra?",
            "method": "exact counts of accepted operation prefixes from companion archive",
            "unit": "records",
            "source_table": summary.name,
            "source_table_sha256": sha256_file(summary),
            "scopes": sorted(scopes),
            "limitations": "No extrapolation. Snapshot copies of the streams excluded.",
            "figure_paths": list(FIGURE_FILES[:2]),
            "font": "DejaVu Sans",
        },
    )
    return FIGURE_FILES
