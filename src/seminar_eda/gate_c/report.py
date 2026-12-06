"""Offline HTML/Markdown reports, source tables and figures from this run's evidence."""

import csv
import json
from collections import Counter
from html import escape
from pathlib import Path

from seminar_eda.checkpoint import sha256_file, write_json

from .suitability import DATASETS, NETFLOW, PROCESSED, SNAP, SNB, evaluate

NAMES = {
    NETFLOW: "NetFlow NewSP",
    SNB: "LDBC SNB SF0.1",
    SNAP: "LiveJournal SNAP",
    PROCESSED: "LiveJournal RapidFlow",
}
COLORS = {NETFLOW: "#A65B22", SNB: "#007F86", SNAP: "#245BC5", PROCESSED: "#8191A5"}


def _csv(path: Path, rows: list[dict], columns: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    names = columns or list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as stream:
        if not names:
            return
        writer = csv.DictWriter(stream, fieldnames=names)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: json.dumps(value, ensure_ascii=False, sort_keys=True)
                    if isinstance(value, (list, dict))
                    else value
                    for key, value in row.items()
                }
            )


class Report:
    """Render offline views from the same verified summaries and CSVs."""

    def __init__(
        self,
        output: Path,
        run: Path,
        *,
        title: str = "Gate C · Mức độ phù hợp của dataset",
        file_stem: str = "DATASET_SUITABILITY_REPORT",
    ) -> None:
        self.output = output
        self.run = run
        self.title = title
        self.file_stem = file_stem
        self.markdown = [f"# {title}\n"]
        self.html = [f"<h1>{escape(title)}</h1>"]

    def heading(self, title: str) -> None:
        self.markdown.append(f"\n## {title}\n")
        self.html.append(f"<h2>{escape(title)}</h2>")

    def paragraph(self, text: str) -> None:
        self.markdown.append(text + "\n")
        self.html.append(f"<p>{escape(text)}</p>")

    def link(self, label: str, path: str) -> None:
        self.markdown.append(f"[{label}]({path})\n")
        self.html.append(f'<p><a href="{escape(path, quote=True)}">{escape(label)}</a></p>')

    def table(self, headers: list[str], rows: list[list]) -> None:
        def display(value) -> str:
            return "—" if value is None else str(value)

        def cell(value) -> str:
            return display(value).replace("|", "\\|").replace("\n", " ")

        self.markdown.extend(
            [
                "| " + " | ".join(map(cell, headers)) + " |",
                "| " + " | ".join("---" for _ in headers) + " |",
            ]
        )
        self.markdown.extend("| " + " | ".join(map(cell, row)) + " |" for row in rows)
        self.markdown.append("")
        self.html.append(
            "<div class='table'><table><thead><tr>"
            + "".join(f"<th>{escape(x)}</th>" for x in headers)
            + "</tr></thead><tbody>"
        )
        self.html.extend(
            "<tr>" + "".join(f"<td>{escape(display(x))}</td>" for x in row) + "</tr>"
            for row in rows
        )
        self.html.append("</tbody></table></div>")

    def figure(self, name: str, caption: str) -> None:
        path = f"figures/{name}"
        self.markdown.extend([f"![{caption}]({path}.png)", f"[CSV nguồn]({path}.csv)\n"])
        self.html.append(
            f'<figure><img src="{path}.svg" alt="{escape(caption)}"><figcaption>'
            f'{escape(caption)} · <a href="{path}.csv">CSV nguồn</a></figcaption></figure>'
        )

    def save(self) -> None:
        (self.output / f"{self.file_stem}.md").write_text(
            "\n".join(self.markdown), encoding="utf-8"
        )
        style = """
        body{margin:0 auto;max-width:1060px;padding:32px;color:#172334;background:#fff;
        font:16px/1.55 "DejaVu Sans",sans-serif}h1{font-size:2.1rem}h2{margin:2.4rem 0 .5rem;
        border-top:1px solid #DCE3EB;padding-top:.8rem}a{color:#245BC5}
        figure{margin:1.2rem 0}img{max-width:100%;height:auto}figcaption{color:#526174}
        .table{overflow:auto}table{border-collapse:collapse;width:100%;text-align:left}
        th,td{padding:.45rem .7rem;border-bottom:1px solid #DCE3EB;vertical-align:top}
        """
        (self.output / f"{self.file_stem}.html").write_text(
            '<!doctype html><html lang="vi"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{escape(self.title)} · {escape(self.run.name)}</title><style>{style}</style>"
            "<body>" + "\n".join(self.html) + "</body></html>",
            encoding="utf-8",
        )


def _plot(
    report: Report,
    name: str,
    rows: list[dict],
    statement: str,
    identity: dict,
    draw,
) -> None:
    if not rows:
        return
    import matplotlib.pyplot as plt

    base = report.output / "figures" / name
    _csv(base.with_suffix(".csv"), rows)
    with plt.rc_context(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "text.color": "#172334",
            "axes.labelcolor": "#172334",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.axisbelow": True,
            "grid.color": "#DCE3EB",
            "svg.fonttype": "path",
            "savefig.facecolor": "white",
        }
    ):
        figure, axes = plt.subplots(figsize=(8, 4.5), layout="constrained")
        try:
            axes.set_title(statement, loc="left", fontsize=15)
            draw(axes)
            figure.savefig(base.with_suffix(".svg"))
            figure.savefig(base.with_suffix(".png"), dpi=300)
        finally:
            plt.close(figure)
    write_json(
        base.with_suffix(".meta.json"),
        {
            "figure_id": name,
            "question": statement,
            "source_table": base.with_suffix(".csv").name,
            "source_table_sha256": sha256_file(base.with_suffix(".csv")),
            "source": identity,
            "scope": "Exactly the rows and scope columns in the figure CSV",
            "units": "Defined by CSV column names and chart axes",
            "plot_method": "Matplotlib, DejaVu Sans, SVG paths; zeros retained in source tables",
            "seed": identity.get("selection_seed"),
            "visual_review": "PENDING_REVIEWER",
            "svg": base.with_suffix(".svg").name,
            "png": base.with_suffix(".png").name,
        },
    )
    report.figure(name, statement)


def _bars(ax, labels: list, values: list, axis: str, colors="#245BC5") -> None:
    ax.barh(labels, values, color=colors)
    ax.set_xlabel(axis)
    ax.invert_yaxis()


def _profiles(report: Report, graphs: dict, identity: dict) -> dict:
    rows = []
    degree = []
    labels = []
    by_graph_degree = []
    for dataset, graph in graphs.items():
        if not graph:
            continue
        rows.append(
            {
                "dataset": dataset,
                "scope": graph["scope"],
                "direction": graph["direction"],
                "vertices_count": graph["endpoint_or_declared_vertices"],
                "edge_record_count": graph["edge_records"],
                "unique_endpoint_pairs": graph["unique_endpoint_pairs"],
                "isolate_count": graph["isolates"],
                "loops": graph["self_loop_records"],
                "repeated_pairs": graph["repeated_pair_records"],
                "quality": graph["data_quality"],
                "density": graph["density_unique_nonloop_pairs"],
            }
        )
        for direction, values in graph["degree"].items():
            histogram = {int(k): v for k, v in values["histogram"].items()}
            running = total = sum(histogram.values())
            for n, count in sorted(histogram.items()):
                degree.append(
                    {
                        "dataset": dataset,
                        "scope": graph["scope"],
                        "direction": direction,
                        "degree": n,
                        "vertices_at_degree": count,
                        "vertices_total": total,
                        "ccdf_fraction": running / total,
                    }
                )
                running -= count
            by_graph_degree.append(
                [
                    NAMES[dataset],
                    direction,
                    *[round(values["mean"], 3) if values["mean"] is not None else None],
                    values["min"],
                    values["max"],
                    values["median"],
                    *values["percentiles"].values(),
                ]
            )
        for kind in ("vertex", "edge"):
            distribution = graph.get(f"{kind}_label_records") or {}
            total = sum(distribution.values())
            labels.extend(
                {
                    "dataset": dataset,
                    "scope": graph["scope"],
                    "field": kind,
                    "label": label,
                    "record_count": count,
                    "fraction": count / total,
                }
                for label, count in distribution.items()
                if total
            )
    _csv(report.output / "dataset_comparison/graph_profiles.csv", rows)
    _csv(report.output / "dataset_comparison/label_profiles.csv", labels)
    report.table(
        [
            "Dataset",
            "Phạm vi",
            "Đỉnh thấy/khai báo",
            "Bản ghi cạnh dùng được",
            "Cặp duy nhất",
            "Cô lập",
            "Loops",
            "Cặp lặp",
            "QC",
        ],
        [
            [
                NAMES[r["dataset"]],
                r["scope"],
                r["vertices_count"],
                r["edge_record_count"],
                r["unique_endpoint_pairs"],
                r["isolate_count"],
                r["loops"],
                r["repeated_pairs"],
                r["quality"],
            ]
            for r in rows
        ],
    )
    report.table(
        ["Dataset", "Bậc", "TB", "Min", "Max", "Median", "P50", "P90", "P95", "P99"],
        by_graph_degree,
    )
    report.paragraph(
        "SNB dùng incidence theo cột của bảng quan hệ đã xác minh endpoint. SNAP chỉ cung cấp danh "
        "sách cạnh. Quy mô tiền tố mô tả phạm vi đã đọc. Histogram lưu cả degree 0; CCDF log dùng degree > 0."
    )

    def draw_degree(ax) -> None:
        for dataset in DATASETS:
            for direction, marker in (("incidence", "o"), ("in", "s"), ("out", "^")):
                series = [
                    r
                    for r in degree
                    if r["dataset"] == dataset and r["direction"] == direction and r["degree"]
                ]
                if series:
                    ax.step(
                        [r["degree"] for r in series],
                        [r["ccdf_fraction"] for r in series],
                        where="pre",
                        label=f"{NAMES[dataset]} · {direction} · {series[0]['scope']}",
                        color=COLORS[dataset],
                        linestyle="--" if direction == "out" else "-",
                        marker=marker,
                        markevery=max(1, len(series) // 8),
                        markersize=3,
                    )
        ax.set(xscale="log", yscale="log", xlabel="Bậc (log)", ylabel="P(D ≥ bậc) · log")
        ax.legend(fontsize=8)

    _plot(report, "degree_ccdf", degree, "Đuôi phân bố bậc dài đến đâu?", identity, draw_degree)

    def size_plot(ax) -> None:
        positions = list(range(len(rows)))
        ax.barh(
            [p - 0.18 for p in positions],
            [r["vertices_count"] for r in rows],
            height=0.32,
            color="#245BC5",
            label="Đỉnh",
        )
        ax.barh(
            [p + 0.18 for p in positions],
            [r["edge_record_count"] for r in rows],
            height=0.32,
            color="#8191A5",
            label="Bản ghi cạnh",
        )
        ax.set_yticks(positions, [f"{NAMES[r['dataset']]} · {r['scope']}" for r in rows])
        ax.set_xlabel("Số bản ghi / đỉnh trong phạm vi đo")
        ax.invert_yaxis()
        ax.legend()

    _plot(report, "dataset_size", rows, "Quy mô đầu vào khảo sát", identity, size_plot)
    net_labels = [r for r in labels if r["dataset"] == NETFLOW and r["field"] == "edge"]
    _plot(
        report,
        "netflow_edge_labels",
        net_labels,
        "Nhãn cạnh nào chiếm phần lớn NetFlow?",
        identity,
        lambda ax: _bars(
            ax,
            [r["label"] for r in net_labels],
            [100 * r["fraction"] for r in net_labels],
            "% bản ghi cạnh",
            COLORS[NETFLOW],
        ),
    )
    return {"graph_rows": len(rows)}


def generate(output: Path, run: Path, states: dict, identity: dict) -> dict:
    from .workflow import json_data

    report = Report(output, run)
    rubric_path = run / "literature_review/rubric.json"
    if not rubric_path.is_file():
        rubric_path = Path(__file__).resolve().parents[3] / "docs/gate_c_literature/rubric.json"
    rubric = json_data(rubric_path)

    def details(dataset: str, stage: str) -> dict:
        return states.get(f"{dataset}.{stage}", {}).get("details", {})

    identity = {
        **identity,
        "input_sha256": {
            dataset: [item["sha256"] for item in details(dataset, "INPUT").get("inputs", [])]
            for dataset in DATASETS
        },
    }
    scoring = evaluate(states, rubric)
    comparison = output / "dataset_comparison"
    comparison.mkdir()
    write_json(comparison / "scores.json", scoring)
    report.heading("Tóm tắt và đề xuất")
    for dataset, row in scoring["datasets"].items():
        report.paragraph(
            f"{NAMES[dataset]} · {row['recommendation']} · {row['benchmark_readiness']}."
        )
    report.paragraph("Gate C khảo sát và chuẩn bị workload. Quyết định dataset chính thuộc Gate D.")
    report.heading("Literature Review và provenance")
    literature = run / "literature_review/literature_evidence.json"
    if literature.is_file():
        entries = json_data(literature)["studies"]
        report.table(
            ["Nghiên cứu", "Năm", "Venue", "Phạm vi và thiết lập"],
            [[r["title"], r["year"], r["venue"], r["summary"]] for r in entries],
        )
        for label, name in [
            ("Tổng quan có nguồn", "literature_review.md"),
            ("Bằng chứng theo claim", "literature_evidence.json"),
            ("Bảng so sánh literature", "literature_comparison.csv"),
            ("Provenance", "dataset_provenance.csv"),
            ("Các đầu mối LiveJournal đã xử lý", "livejournal_artifact_search.md"),
        ]:
            report.link(label, "literature_review/" + name)
    else:
        report.paragraph("BLOCKED · Hồ sơ C1 không có trong run.")
    report.heading("Hồ sơ đồ thị và Graph EDA")
    profiles = _profiles(report, {key: details(key, "C2") for key in DATASETS}, identity)
    for dataset, path in ((SNAP, "livejournal_snap"), (SNB, "snb"), (NETFLOW, "netflow")):
        report.link(f"{NAMES[dataset]} · histograms, labels, hubs, QC", f"datasets/{path}/C2.json")
    report.heading("Luồng cập nhật")
    stream_rows, timeline, episode = _streams(
        report, details(NETFLOW, "C3"), details(SNB, "C3"), identity
    )
    report.heading("Query graph")
    q = details(NETFLOW, "C4")
    queries = q.get("queries", [])
    _csv(comparison / "netflow_queries.csv", queries)
    supported = [r for r in queries if r.get("valid_simple")]
    report.paragraph(
        f"Kiểm kê {len(queries)} file, {len(supported)} graph theo schema đơn có nhãn."
        if queries
        else "BLOCKED · Chưa có kiểm kê query NetFlow."
    )
    if queries:
        report.table(["Nhóm ZIP", "Tệp"], [[k, v] for k, v in q["groups"].items()])
        _query_plots(report, q, identity)
        report.link(
            "Từng Q, cấu trúc, lỗi và k theo min-cut", "dataset_comparison/netflow_queries.csv"
        )
    report.heading("Tương thích, pilot và sampling")
    compat = details("all", "C5")
    _csv(output / "compatibility/matrix.csv", compat.get("matrix", []))
    feasibility = compat.get("query_label_feasibility", {}).get("queries", [])
    _csv(output / "compatibility/query_label_feasibility.csv", feasibility)
    report.table(
        ["Dataset", "Engine", "Tương thích", "Thực thi"],
        [
            [NAMES[r["dataset"]], r["engine"], r["compatibility"], r["execution"]]
            for r in compat.get("matrix", [])
        ],
    )
    if feasibility:
        report.link(
            "Tương hợp chữ ký nhãn Q với từng stream", "compatibility/query_label_feasibility.csv"
        )
    pilot = details(NETFLOW, "C5-RF")
    report.paragraph(
        f"RapidFlow k=0 · {pilot.get('status', 'BLOCKED')} · {pilot.get('reason', 'Xem checkpoint')}."
    )
    report.table(
        ["Q", "Trạng thái", "Tổng count", "Thời gian (s)", "Peak RSS (KiB)"],
        [
            [
                row["query"],
                row["status"],
                row["aggregate_result_count"],
                round(row["elapsed_seconds"], 3),
                row["peak_rss_kib"],
            ]
            for row in pilot.get("cases", [])
        ],
    )
    sampling = compat.get("sampling", {})
    (output / "sampling_validation").mkdir()
    write_json(output / "sampling_validation/decision.json", sampling or {"status": "BLOCKED"})
    report.paragraph(
        f"Sampling · {sampling.get('status', 'BLOCKED')} · {sampling.get('reason', 'Xem checkpoint')}."
    )
    report.heading("Điểm theo rubric và độ nhạy")
    _scores(report, scoring, identity)
    report.heading("Blockers, giới hạn và tái lập")
    report.table(
        ["Task", "Thực thi", "QC", "Lý do"],
        [[key, row["status"], row["data_quality"], row["reason"]] for key, row in states.items()],
    )
    report.paragraph(
        "Component, k-core và triangle toàn graph để ở DEFERRED. Cần xác minh license bản dẫn xuất, "
        "adapter E1, E2 release và parity ENTERED/EXITED trên cùng G₀/S/Q trước benchmark."
    )
    report.paragraph(f"Run {run.name} · source SHA-256 {identity['source_sha256']}.")
    report.link("Manifest, môi trường và checksums", "manifest.json")
    report.link("Các bước thiết kế workload", "EXPERIMENTAL_DESIGN_PROPOSAL.md")
    report.save()
    proposal = (
        Path(__file__).resolve().parents[3] / "docs/gate_c_literature/workload_proposal.md"
    ).read_text()
    (output / "EXPERIMENTAL_DESIGN_PROPOSAL.md").write_text(proposal, encoding="utf-8")
    return {
        **profiles,
        "query_inventory": len(queries) if queries else None,
        "stream_rows": len(stream_rows),
        "trajectory_points": len(timeline),
        "named_operation_rows": len(episode),
        "benchmark_ready": [],
    }


def _streams(report: Report, netflow: dict, snb: dict, identity: dict) -> tuple:
    rows, trajectory, ops = [], [], []
    for name, row in netflow.get("streams", {}).items():
        counts = row["operation_counts"]
        rows.append(
            {
                "stream": name,
                "scope": row["scope"],
                "records": row["lines_checked"],
                "insert_edges": counts.get("e", 0),
                "delete_edges": counts.get("-e", 0),
                "delete_fraction_of_edge_ops": row["edge_deletion_fraction"],
                "replay": row["replay_status"],
                "unique_endpoint_ids": row["unique_endpoints"],
                "unique_pairs": row["unique_pairs"],
                "repeat_pair_count": row["pairs_updated_more_than_once"],
            }
        )
        trajectory.extend({"stream": name, **point} for point in row["edge_count_trajectory"])
    for name, row in snb.get("streams", {}).items():
        ops.extend(
            {"file": name, "operation": op, "record_count": count}
            for op, count in row["operation_counts"].items()
        )
    _csv(report.output / "dataset_comparison/netflow_streams.csv", rows)
    _csv(report.output / "dataset_comparison/snb_operations.csv", ops)
    report.table(
        ["NetFlow stream", "Records", "Insert", "Delete", "Replay", "Cặp", "Cặp lặp"],
        [
            [
                r["stream"],
                r["records"],
                r["insert_edges"],
                r["delete_edges"],
                r["replay"],
                r["unique_pairs"],
                r["repeat_pair_count"],
            ]
            for r in rows
        ],
    )
    if snb:
        report.paragraph(
            f"SNB · {snb['physical_rows']} dòng vật lý và {snb['source_reported_num_events']} "
            f"sự kiện metadata. {snb['metadata_interpretation']}"
        )
        report.table(
            ["SNB file", "Thao tác", "Records"],
            [[r["file"], r["operation"], r["record_count"]] for r in ops],
        )
    report.link("Nhãn update, endpoint degrees và replay NetFlow", "datasets/netflow/C3.json")
    report.link("Schema, lỗi wire và thứ tự riêng của SNB", "datasets/snb/C3.json")

    def draw(ax) -> None:
        for i, row in enumerate(rows):
            name = row["stream"]
            data = [point for point in trajectory if point["stream"] == name]
            if data:
                initial = data[0]["edge_records_after"]
                ax.plot(
                    [p["index"] for p in data],
                    [p["edge_records_after"] - initial for p in data],
                    label=name.removesuffix(".graph"),
                    marker=["o", "s", "^", "d", "x", "+"][i],
                    markevery=8,
                )
        ax.set(
            xlabel="Chỉ số record nguồn (bước lưu mỗi 250)", ylabel="Chênh lệch số cạnh so với G₀"
        )
        ax.legend(fontsize=8)

    _plot(
        report,
        "netflow_update_trajectory",
        trajectory,
        "Các kịch bản NetFlow đổi kích thước ra sao?",
        identity,
        draw,
    )

    def draw_ops(ax) -> None:
        labels = [r["stream"].removesuffix(".graph") for r in rows]
        ins = [r["insert_edges"] for r in rows]
        ax.barh(labels, ins, label="Insert", color="#245BC5")
        ax.barh(
            labels, [r["delete_edges"] for r in rows], left=ins, label="Delete", color="#A65B22"
        )
        ax.set_xlabel("Bản ghi cập nhật cạnh")
        ax.legend()

    _plot(
        report,
        "netflow_update_operations",
        rows,
        "Tỷ lệ chèn/xóa của từng stream NetFlow",
        identity,
        draw_ops,
    )
    _plot(
        report,
        "snb_update_operations",
        ops,
        "Các thao tác nào chiếm phần lớn SNB?",
        identity,
        lambda ax: _bars(
            ax,
            [r["operation"] for r in ops],
            [r["record_count"] for r in ops],
            "Dòng vật lý theo opcode nguồn",
            COLORS[SNB],
        ),
    )
    return rows, trajectory, ops


def _query_plots(report: Report, query: dict, identity: dict) -> None:
    for field, statement in (
        ("topology", "Những hình dạng Q nào có trong NetFlow?"),
        ("vertices", "Số đỉnh của Q NetFlow"),
        ("edges", "Số cạnh của Q NetFlow"),
    ):
        counts = Counter(
            str(r[field]) for r in query["queries"] if field == "topology" or r.get("valid_simple")
        )
        keys = sorted(counts, key=int if field != "topology" else str)
        rows = [{field: key, "files": counts[key], "scope": query["scope"]} for key in keys]
        _plot(
            report,
            f"netflow_query_{field}",
            rows,
            statement,
            identity,
            lambda ax: _bars(ax, keys, [counts[key] for key in keys], "File Q", COLORS[NETFLOW]),
        )


def _scores(report: Report, scoring: dict, identity: dict) -> None:
    rows = [
        {
            "dataset": key,
            **{
                name: value
                for name, value in row.items()
                if name not in ("components", "mandatory")
            },
        }
        for key, row in scoring["datasets"].items()
    ]
    _csv(report.output / "dataset_comparison/scores.csv", rows)
    _csv(
        report.output / "dataset_comparison/score_components.csv",
        [
            {"dataset": key, "criterion": criterion, **part}
            for key, row in scoring["datasets"].items()
            for criterion, part in row["components"].items()
        ],
    )
    report.table(
        ["Dataset", "Điểm min", "Điểm max", "% trọng số có bằng chứng", "Benchmark"],
        [
            [
                NAMES[r["dataset"]],
                r["lower"],
                r["upper"],
                r["evaluated_weight_pct"],
                r["benchmark_readiness"],
            ]
            for r in rows
        ],
    )
    report.paragraph(
        scoring["sensitivity_method"] + ". Chỉ so sánh chắc chắn khi hai khoảng tách nhau."
    )
    report.table(
        ["Tiêu chí cố định ở 3", "Các cặp tách khoảng"],
        [
            [
                key,
                ", ".join(f"{NAMES[a]} > {NAMES[b]}" for a, b in data["strictly_ahead_pairs"])
                or "—",
            ]
            for key, data in scoring["sensitivity"].items()
        ],
    )
    report.link(
        "Điểm, bằng chứng, điều kiện bắt buộc và sensitivity", "dataset_comparison/scores.json"
    )

    def draw(ax) -> None:
        for row in rows:
            label = NAMES[row["dataset"]]
            ax.hlines(label, row["lower"], row["upper"], color=COLORS[row["dataset"]], lw=5)
            ax.plot(
                [row["lower"], row["upper"]], [label, label], "|", color="#172334", markersize=10
            )
        ax.set(xlim=(0, 100), xlabel="Khoảng điểm khả thi trên thang 100")

    _plot(
        report,
        "suitability_intervals",
        rows,
        "Bằng chứng hiện có giới hạn điểm ra sao?",
        identity,
        draw,
    )
