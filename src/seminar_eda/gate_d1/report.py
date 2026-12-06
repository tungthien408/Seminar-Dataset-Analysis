"""Render auditable match-availability tables and figures from case summaries."""

from collections import Counter
from pathlib import Path
from statistics import median

from seminar_eda.gate_c.report import Report, _csv, _plot

from .workload import DELETION, INSERTION, LABELS

CASE_COLUMNS = [
    "stream",
    "query_id",
    "selection_index",
    "edge_label",
    "vertices",
    "edges",
    "topology",
    "edge_connectivity",
    "k",
    "engine",
    "engine_source_commit",
    "engine_binary_sha256",
    "expected_updates",
    "status",
    "reason",
    "processed_updates",
    "aggregate_result_count",
    "entered_events",
    "exited_events",
    "changed_updates",
    "has_events",
    "elapsed_seconds",
    "peak_rss_kib",
    "exit_code",
    "evidence",
    "e2_effective_mode",
    "case_evidence",
    "reused_from_run",
]
COVERAGE_COLUMNS = [
    "stream",
    "scope",
    "query_id",
    "edge_label",
    "first_update",
    "last_update",
    "updates",
    "compatible_updates",
    "compatible_insertions",
    "compatible_deletions",
    "method",
]
QUERY_COLUMNS = [
    "selection_index",
    "query_id",
    "path",
    "member_sha256",
    "edge_label",
    "vertices",
    "edges",
    "topology",
    "edge_connectivity",
    "k_max",
    "matched_stratum",
    "vertex_label_histogram",
    "edge_label_histogram",
]
STATUS_FIELDS = ("TIMEOUT", "FAILED", "BLOCKED", "SKIPPED", "NOT_APPLICABLE")


def group_summary(rows: list[dict], dimension: str) -> list[dict]:
    result = []
    keys = sorted({(r["stream"], r["k"], r[dimension]) for r in rows})
    for stream, k, group in keys:
        members = [
            row for row in rows if (row["stream"], row["k"], row[dimension]) == (stream, k, group)
        ]
        complete = [r for r in members if r["status"] == "SUCCESS"]
        statuses = Counter(row["status"] for row in members)
        available = sum(row["has_events"] for row in complete)
        metric = "aggregate_result_count" if k == 0 else "entered_plus_exited_events"
        values = [
            r["aggregate_result_count"] if k == 0 else r["entered_events"] + r["exited_events"]
            for r in complete
        ]
        result.append(
            {
                "stream": stream,
                "k": k,
                "group_by": dimension,
                "group": group,
                "planned_queries": len(members),
                "completed_queries": len(complete),
                "with_events": available,
                "zero_match": len(complete) - available,
                "fraction_with_events_among_completed": available / len(complete)
                if complete
                else None,
                **{status.lower(): statuses[status] for status in STATUS_FIELDS},
                "count_metric": metric,
                "count_min": min(values) if values else None,
                "count_median": median(values) if values else None,
                "count_max": max(values) if values else None,
            }
        )
    return result


def pair_cases(rows: list[dict]) -> list[dict]:
    exact = {(row["stream"], row["query_id"]): row for row in rows if row["k"] == 0}
    pairs = []
    for approximate in rows:
        if approximate["k"] != 1 or approximate["edge_connectivity"] <= 1:
            continue
        baseline = exact[approximate["stream"], approximate["query_id"]]
        k0, k1 = baseline.get("entered_events"), approximate.get("entered_events")
        paired = (
            baseline["status"] == approximate["status"] == "SUCCESS"
            and approximate["stream"] == INSERTION
        )
        pairs.append(
            {
                "stream": approximate["stream"],
                "query_id": approximate["query_id"],
                "edge_label": approximate["edge_label"],
                "vertices": approximate["vertices"],
                "edges": approximate["edges"],
                "topology": approximate["topology"],
                "k0_status": baseline["status"],
                "k1_status": approximate["status"],
                "k0_entered_events": k0,
                "k1_entered_events": k1,
                "paired_k1_minus_k0": k1 - k0 if paired else None,
                "pair_status": "COMPLETE"
                if paired
                else (
                    "NOT_APPLICABLE_MIXED_RF_AGGREGATE"
                    if approximate["stream"] == DELETION
                    else "INCOMPLETE"
                ),
            }
        )
    return pairs


def _coverage_plot(report: Report, rows: list[dict], identity: dict) -> None:
    # Each Q in a single-label group has the same coverage under this predicate.
    bins = {
        (r["edge_label"], r["first_update"]): {
            key: r[key]
            for key in ("edge_label", "first_update", "last_update", "compatible_updates")
        }
        for r in rows
        if r["stream"] == INSERTION and r["scope"] == "bin"
    }

    def draw(axes) -> None:
        for label, marker, color in zip(LABELS, ("o", "s", "^"), ("#245BC5", "#007F86", "#A65B22")):
            values = [r for (group, _), r in sorted(bins.items()) if group == label]
            if values:
                axes.plot(
                    [r["last_update"] for r in values],
                    [r["compatible_updates"] for r in values],
                    marker=marker,
                    color=color,
                    label=f"Nhãn {label}",
                )
        axes.set_xlabel("Chỉ số bản ghi cuối khoảng")
        axes.set_ylabel("Số cập nhật tương thích nhãn")
        axes.set_ylim(bottom=0)
        axes.legend()

    _plot(
        report,
        "insertion_label_coverage",
        list(bins.values()),
        "Độ phủ nhãn cạnh qua luồng chèn",
        identity,
        draw,
    )


def _event_plot(report: Report, pairs: list[dict], identity: dict) -> None:
    data = [
        {
            "query_id": pair["query_id"],
            "k": k,
            "edge_label": pair["edge_label"],
            "events": pair[f"k{k}_entered_events"],
        }
        for pair in pairs
        for k in (0, 1)
    ]

    def draw(axes) -> None:
        for k, marker, offset, color in ((0, "o", -0.13, "#8191A5"), (1, "^", 0.13, "#245BC5")):
            positions, counts = [], []
            for label in LABELS:
                points = [r["events"] for r in data if r["edge_label"] == label and r["k"] == k]
                for i, value in enumerate(points):
                    positions.append(label + offset + (i - (len(points) - 1) / 2) * 0.019)
                    counts.append(value)
            if counts:
                axes.scatter(positions, counts, marker=marker, color=color, label=f"k = {k}")
        logarithmic = any(r["events"] > 100 for r in data)
        if logarithmic:
            axes.set_yscale("symlog", linthresh=1)
        axes.set_xticks(LABELS)
        axes.set_xlabel("Nhãn cạnh duy nhất của Q")
        unit = "Số sự kiện ENTERED"
        axes.set_ylabel(f"{unit} (symlog, giữ 0)" if logarithmic else unit)
        axes.legend()

    _plot(
        report,
        "insertion_events_by_label",
        data,
        "Số nghiệm mới trên các cặp hoàn tất",
        identity,
        draw,
    )


def generate(run: Path, workload: dict, rows: list[dict], identity: dict, stages: dict) -> None:
    queries = workload["queries"]
    coverage = workload.get("coverage", [])
    _csv(run / "query_selection.csv", queries, QUERY_COLUMNS)
    _csv(run / "update_label_coverage.csv", coverage, COVERAGE_COLUMNS)
    for k, name in enumerate(("exact", "approximate")):
        _csv(run / f"{name}_match_availability.csv", [r for r in rows if r["k"] == k], CASE_COLUMNS)
    breakdown = [
        summary
        for dimension in ("k", "edge_label", "vertices", "edges", "topology")
        for summary in group_summary(rows, dimension)
    ]
    _csv(
        run / "availability_breakdown.csv",
        breakdown,
        [
            "stream",
            "k",
            "group_by",
            "group",
            "planned_queries",
            "completed_queries",
            "with_events",
            "zero_match",
            "fraction_with_events_among_completed",
            *(status.lower() for status in STATUS_FIELDS),
            "count_metric",
            "count_min",
            "count_median",
            "count_max",
        ],
    )
    pairs = pair_cases(rows)
    _csv(
        run / "paired_k0_k1.csv",
        pairs,
        [
            "stream",
            "query_id",
            "edge_label",
            "vertices",
            "edges",
            "topology",
            "k0_status",
            "k1_status",
            "k0_entered_events",
            "k1_entered_events",
            "paired_k1_minus_k0",
            "pair_status",
        ],
    )
    (run / "figures").mkdir()
    report = Report(
        run,
        run,
        title="Gate D1 · Khả năng phát sinh nghiệm trên NetFlow",
        file_stem="MATCH_AVAILABILITY_REPORT",
    )
    report.paragraph(
        f"Lượt chạy {run.name}. Nguồn NetFlow NewSP, G₀ nguyên bản, Q từ corpus tác giả."
    )
    report.table(
        ["Phần", "Trạng thái", "Ghi chú"],
        [[name, value["status"], value.get("reason")] for name, value in stages.items()],
    )
    report.heading("Q đã khóa và độ phủ cập nhật")
    g0 = workload["g0"]
    if g0.get("status") == "SUCCESS":
        report.paragraph(f"G₀ gồm {g0['vertices']:,} đỉnh và {g0['edges']:,} cạnh vô hướng đơn.")
        report.table(
            ["Nhãn cạnh G₀", "Số cạnh", "Tỷ lệ cạnh G₀"],
            [
                [label, count, f"{count / g0['edges']:.2%}"]
                for label, count in sorted(g0["edge_labels"].items())
            ],
        )
    selection = workload["selection"]
    if queries:
        report.paragraph(
            f"Khóa {len(queries)} Q với seed {selection['seed']} và "
            f"{selection['matched_triplets']} bộ ba cân bằng theo số đỉnh, cạnh, loại cấu trúc và min-cut. "
            "Cấu trúc chi tiết và phân bố nhãn đỉnh có thể khác nhau giữa các nhóm."
        )
        report.table(
            ["Nhãn cạnh", "Q đủ chuẩn trong corpus", "Q đã chọn", "Q đủ điều kiện k=1"],
            [
                [
                    label,
                    selection["eligible_by_label"][label],
                    sum(q["edge_label"] == label for q in queries),
                    sum(q["edge_label"] == label and q["k_max"] >= 1 for q in queries),
                ]
                for label in LABELS
            ],
        )
        if selection["matched_triplets"] < selection["target_per_label"]:
            report.paragraph("Số Q trong các tầng chung chưa đủ để ghép tất cả các nhóm.")
    report.link("Danh sách Q, min-cut và SHA-256 theo member", "query_selection.csv")
    report.paragraph(
        "Một cập nhật tương thích nếu nhãn cạnh có trong Q. Độ phủ này đo cơ hội theo nhãn "
        "và chưa xét nhãn đỉnh, cấu trúc lân cận hay sự thay đổi tập nghiệm."
    )
    streams = workload["streams"]
    report.table(
        ["Luồng", "Bản ghi", "Replay", "Thao tác", "Nhãn", "Số cập nhật", "Tỷ lệ trong luồng"],
        [
            [
                stream,
                meta["records"],
                meta["status"],
                label["operation"],
                label["edge_label"],
                label["updates"],
                f"{label['updates'] / meta['records']:.2%}",
            ]
            for stream, meta in streams.items()
            for label in meta.get("label_operations", [])
        ],
    )
    report.link("Độ phủ theo Q, toàn stream và từng khoảng chỉ số", "update_label_coverage.csv")
    _coverage_plot(report, coverage, identity)

    report.heading("Khả năng phát sinh nghiệm")
    totals = [r for r in breakdown if r["group_by"] == "k"]
    report.table(
        [
            "Luồng",
            "k",
            "Q dự kiến",
            "Hoàn tất",
            "Có sự kiện",
            "Tỷ lệ trong Q hoàn tất",
            "Zero-match",
            "Timeout",
            "Failed",
            "Blocked",
            "Ngoài miền",
            "Skipped",
        ],
        [
            [
                r["stream"],
                r["k"],
                r["planned_queries"],
                r["completed_queries"],
                r["with_events"],
                f"{r['fraction_with_events_among_completed']:.1%}"
                if r["completed_queries"]
                else None,
                r["zero_match"],
                r["timeout"],
                r["failed"],
                r["blocked"],
                r["not_applicable"],
                r["skipped"],
            ]
            for r in totals
        ],
    )
    report.paragraph(
        "Zero-match là Q đã xử lý đủ stream và trả về 0 sự kiện. Q có thể đã có nghiệm trong G₀. "
        "RapidFlow gốc công bố tổng nghiệm gia tăng hoặc mất đi và bộ đếm Positive update count. "
        "Số riêng ENTERED/EXITED của RapidFlow trong luồng hỗn hợp để trống."
    )
    for dimension, label in (
        ("edge_label", "nhãn cạnh"),
        ("vertices", "số đỉnh"),
        ("edges", "số cạnh"),
        ("topology", "loại cấu trúc"),
    ):
        report.table(
            ["Luồng", "k", label, "Q hoàn tất", "Q có sự kiện", "Min", "Median", "Max"],
            [
                [
                    r[key]
                    for key in (
                        "stream",
                        "k",
                        "group",
                        "completed_queries",
                        "with_events",
                        "count_min",
                        "count_median",
                        "count_max",
                    )
                ]
                for r in breakdown
                if r["group_by"] == dimension
            ],
        )
    report.paragraph(
        "Min, median và max dùng số sự kiện mỗi Q hoàn tất. RapidFlow dùng tổng engine báo cáo. "
        "E2 ghi riêng ENTERED và EXITED rồi cộng hai loại cho bảng phân bố."
    )
    report.link("Kết quả từng Q của RapidFlow gốc", "exact_match_availability.csv")
    report.link("Kết quả từng Q của E2", "approximate_match_availability.csv")
    report.link("Phân bố và trạng thái theo từng nhóm", "availability_breakdown.csv")
    report.table(
        [
            "Luồng",
            "Q",
            "Nhãn",
            "k",
            "Trạng thái",
            "Update đã xử lý",
            "Tổng RapidFlow",
            "ENTERED",
            "EXITED",
            "Update đổi tập nghiệm",
        ],
        [
            [
                row[key]
                for key in (
                    "stream",
                    "query_id",
                    "edge_label",
                    "k",
                    "status",
                    "processed_updates",
                    "aggregate_result_count",
                    "entered_events",
                    "exited_events",
                    "changed_updates",
                )
            ]
            for row in rows
        ],
    )

    report.heading("So sánh k = 0 và k = 1")
    paired = [r for r in pairs if r["pair_status"] == "COMPLETE"]
    report.paragraph(
        f"Có {len(paired)} cặp hoàn tất trên luồng chèn trong {sum(r['stream'] == INSERTION for r in pairs)} Q "
        "đủ điều kiện k=1. Chênh lệch lấy số ENTERED của E2 trừ tổng nghiệm RapidFlow trên cùng Q và "
        "stream chèn. Khả năng phát sinh sự kiện ở hai ngưỡng có thể khác vì tập nghiệm trước cập nhật khác nhau."
    )
    if paired:
        _event_plot(report, paired, identity)
        report.table(
            [
                "Nhãn cạnh",
                "Cặp hoàn tất",
                "k=1 nhiều hơn",
                "Bằng nhau",
                "k=1 ít hơn",
                "Median chênh lệch",
            ],
            [
                [
                    label,
                    len(values),
                    sum(v > 0 for v in values),
                    values.count(0),
                    sum(v < 0 for v in values),
                    median(values) if values else None,
                ]
                for label in LABELS
                for values in [
                    [r["paired_k1_minus_k0"] for r in paired if r["edge_label"] == label]
                ]
            ],
        )
    report.link("Bảng cặp cùng workload và trạng thái hai lượt", "paired_k0_k1.csv")
    report.heading("Giới hạn và đề xuất workload")
    report.paragraph(
        "E1 tích hợp và oracle độc lập toàn NetFlow chưa khả dụng. Số E2 là kết quả engine báo cáo. "
        "Đối chiếu fixture chỉ có phạm vi graph nhỏ. Thời gian và RSS ghi để quản lý tài nguyên."
    )
    if paired and len(paired) == sum(q["k_max"] >= 1 for q in queries):
        k1_zero = any(not r["k1_entered_events"] for r in paired)
        k1_positive = any(r["k1_entered_events"] for r in paired)
        recommendation = (
            "Giữ bộ Q gốc cho khảo sát approximate trên luồng chèn vì có cả Q tạo sự kiện và Q zero-match."
            if k1_zero and k1_positive
            else "Xem xét đề xuất bổ sung Q chuyên biệt sau khi review tập hợp lệ. Các Q đã ghép hiện chỉ có "
            "một loại kết quả về khả năng phát sinh sự kiện k=1."
        )
    else:
        recommendation = (
            "Giữ danh sách Q đã khóa cho lượt chạy kế tiếp. Quyết định có cần Q chuyên biệt "
            "chờ kết quả đầy đủ trên các Q đủ điều kiện k=1."
        )
    report.paragraph(recommendation)
    report.paragraph(
        "Nếu cần đo EXITED, bật lượt chạy bổ sung Ndeletion50.graph. Luồng hỗn hợp khởi tạo lại từ G₀ "
        "và giữ nguyên thứ tự nguồn."
    )
    report.link("Manifest và checksum đầu ra", "manifest.json")
    report.link("Log điều phối", "execution.log")
    report.save()
