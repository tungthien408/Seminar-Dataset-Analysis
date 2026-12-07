"""Export observed Gate D2 tables and offline Markdown/HTML evidence."""

from collections import Counter
from pathlib import Path

from seminar_eda.gate_c.report import Report, _csv, _plot

from .graphs import METHODS
from .queries import STRATUM

QUALITY = [
    "variant",
    "method",
    "seed",
    "target_vertices",
    "vertices",
    "edges",
    "density",
    "degree_mean",
    "degree_min",
    "degree_median",
    "degree_max",
    "P50",
    "P90",
    "P95",
    "P99",
    "isolates",
    "isolate_rate",
    "components",
    "largest_component",
    "largest_component_share",
    "edge_labels",
    "vertex_labels",
    "degree_histogram",
    "full_top_1pct_vertices",
    "retained_full_top_1pct_vertices",
    "hub_retention_rate",
    "edge_label_tv",
    "degree_tv",
]
RETENTION = [
    "variant",
    "stream",
    "operation",
    "edge_label",
    "original_updates",
    "retained_updates",
    "retention_rate",
    "retained_delete_share",
    "participating_vertices",
]
MATCHING = [
    "engine",
    "case_id",
    "query_id",
    "variant",
    "stream",
    "k",
    "eligible",
    "prefix_updates",
    "status",
    "reason",
    "processed_updates",
    "entered_events",
    "exited_events",
    "changed_updates",
    "max_events_per_update",
    "event_volume_warning",
    "elapsed_seconds",
    "peak_rss_kib",
    "ram_limit_bytes",
    "file_limit_bytes",
    "timeout_seconds",
    "exit_code",
    "timed_out",
    "command",
    "evidence",
    "native_load_ns",
    "native_init_ns",
    "native_stream_ns",
]


def subset(rows: list[dict], columns: list[str]) -> list[dict]:
    return [{col: row.get(col) for col in columns} for row in rows]


def stratum_tables(profiles: list[dict], main: set[str], pilot: set[str]) -> list[dict]:
    groups = {}
    for row in profiles:
        key = tuple(row.get(field) for field in STRATUM)
        key = (*key, row["schema"])
        groups.setdefault(key, Counter()).update(
            {
                "corpus": 1,
                "eligible_before_dedup": row["status"] in {"ELIGIBLE", "LABELED_ISOMORPH"},
                "unique_eligible": row["status"] == "ELIGIBLE",
                "main": row["query_id"] in main,
                "pilot": row["query_id"] in pilot,
            }
        )
    return [
        {
            **dict(zip((*STRATUM, "schema"), key)),
            **count,
            "coverage": "OUTSIDE_CONTRACT"
            if not count["eligible_before_dedup"]
            else ("PRESENT" if count["main"] else "ELIGIBLE_NOT_SELECTED"),
        }
        for key, count in sorted(groups.items(), key=lambda item: str(item[0]))
    ]


def quality_rows(data: dict) -> list[dict]:
    rows = []
    if data["full"]:
        full = data["full"]["graph"]
        rows.append(
            {
                **full,
                "variant": "full",
                "method": "source",
                "hub_retention_rate": 1,
                "edge_label_tv": 0,
                "degree_tv": 0,
            }
        )
    rows.extend(data["graphs"].values())
    return rows


def export_report(
    output: Path,
    data: dict,
    validation: dict,
    states: dict,
    raw: dict,
    status: str,
    identity: dict,
    config: dict,
) -> None:
    lock = data["query"]
    profiles = lock.get("queries", [])
    main_order = {key: index for index, key in enumerate(lock.get("main", []), 1)}
    pilot_order = {key: index for index, key in enumerate(lock.get("pilot", []), 1)}
    qcols = [
        "query_id",
        "path",
        "member_sha256",
        "schema",
        "group",
        "status",
        "duplicate_of",
        "vertices",
        "edges",
        "topology",
        "label_group",
        "vertex_labels",
        "edge_labels",
        "components",
        "self_loops",
        "repeated_pairs",
        "invalid_syntax_lines",
        "trailing_blank_lines",
        "edge_connectivity",
        "main_index",
        "pilot_index",
    ]
    _csv(
        output / "query_selection.csv",
        subset(
            [
                {
                    **q,
                    "main_index": main_order.get(q["query_id"]),
                    "pilot_index": pilot_order.get(q["query_id"]),
                }
                for q in profiles
            ],
            qcols,
        ),
        qcols,
    )
    strata = stratum_tables(profiles, set(main_order), set(pilot_order))
    _csv(
        output / "query_strata_coverage.csv",
        strata,
        [
            *STRATUM,
            "schema",
            "corpus",
            "eligible_before_dedup",
            "unique_eligible",
            "main",
            "pilot",
            "coverage",
        ],
    )
    budgets = lock.get("budget", [])
    _csv(
        output / "query_budget_eligibility.csv",
        budgets,
        [
            "query_id",
            "edge_connectivity",
            "k",
            "eligible",
            "missing_edge_fraction",
        ],
    )
    quality = quality_rows(data)
    _csv(output / "sampling_quality.csv", subset(quality, QUALITY), QUALITY)
    retention = [
        row for stream in data["full"].get("streams", {}).values() for row in stream["retention"]
    ] + [
        row
        for variant in data["streams"].values()
        for stream in variant.values()
        for row in stream["retention"]
    ]
    _csv(output / "update_retention.csv", retention, RETENTION)
    comparisons = []
    rank = {row["method"]: i for i, row in enumerate(data["decision"].get("ranking", []), 1)}
    for candidate in data["candidates"]:
        stage = candidate["stage"]
        measure = stage.get("measurement") or stage.get("resumed_measurement") or {}
        comparisons.extend(
            {
                **row,
                "candidate_status": "PASS",
                "description": candidate["description"],
                "elapsed_seconds": measure.get("elapsed_seconds"),
                "peak_rss_kib": measure.get("peak_rss_kib"),
                "selection_rank": rank.get(row["method"])
                if row["seed"] == config["seed"]
                else None,
                "workload_conditioned": row["method"] == "update_aware",
            }
            for row in candidate["rows"]
        )
    for method in METHODS:
        for seed in (config["seed"], *config["extra_seeds"]):
            state = states.get(f"screen-{method}-{seed}", {})
            if state.get("status") != "PASS":
                comparisons.append(
                    {
                        "method": method,
                        "seed": seed,
                        "description": METHODS[method],
                        "workload_conditioned": method == "update_aware",
                        "candidate_status": state.get("status", "BLOCKED"),
                        "reason": state.get("reason", "Candidate stage did not run"),
                    }
                )
    mcols = QUALITY + [
        "candidate_status",
        "description",
        "workload_conditioned",
        "elapsed_seconds",
        "peak_rss_kib",
        "selection_elapsed_seconds",
        "min_stream_updates",
        "mean_retention_rate",
        "streams_meeting_floor",
        "selection_rank",
        "reason",
    ]
    _csv(output / "sampling_method_comparison.csv", subset(comparisons, mcols), mcols)
    _csv(
        output / "screening_update_retention.csv",
        [
            {"method": row["method"], "seed": row["seed"], **retained}
            for row in comparisons
            for retained in row.get("retention", [])
        ],
        ["method", "seed", *RETENTION],
    )
    matching = data["pilot"]
    _csv(output / "matching_pilot.csv", subset(matching, MATCHING), MATCHING)

    report = Report(
        output,
        output,
        title="Gate D2 · Chuẩn bị và kiểm tra workload NetFlow",
        file_stem="WORKLOAD_PREPARATION_REPORT",
    )
    (output / "figures").mkdir()
    report.paragraph(
        f"Lượt {output.name}. Trạng thái trước đóng gói {status}. "
        f"Kiểm checksum nguồn {raw['status']}. Seed chính {config['seed']}."
    )
    report.link(
        "Đặc tả và artifact NewSP tại commit nguồn",
        "https://github.com/hnuGraph/NewSP/tree/c5c6eb05ce5059be0fa803d7a29d57cc26060a25",
    )
    report.link(
        "Hợp đồng D-R của RF69",
        "https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/docs/dstar_problem_contract_v1.md",
    )
    if raw.get("reason"):
        report.paragraph(raw["reason"])
    report.heading("D2.1 · So sánh phương pháp và quy mô")
    for method, description in METHODS.items():
        report.paragraph(f"{method} — {description}")
    decision = data["decision"]
    if decision:
        report.paragraph(f"Phương pháp được chọn là {decision['selected']}. {decision['policy']}")
    report.table(
        [
            "Phương pháp",
            "Seed",
            "Cỡ",
            "Cạnh",
            "TV bậc",
            "TV nhãn",
            "Update nhỏ nhất",
            "Thời gian stage (s)",
            "Trạng thái",
        ],
        [
            [
                r.get(key)
                for key in (
                    "method",
                    "seed",
                    "variant",
                    "edges",
                    "degree_tv",
                    "edge_label_tv",
                    "min_stream_updates",
                    "elapsed_seconds",
                    "candidate_status",
                )
            ]
            for r in comparisons
        ],
    )
    report.table(
        ["Cỡ", "Đỉnh", "Cạnh", "Đỉnh cô lập", "Thành phần", "Thành phần lớn nhất", "Giữ hub"],
        [
            [
                r.get(key)
                for key in (
                    "variant",
                    "vertices",
                    "edges",
                    "isolates",
                    "components",
                    "largest_component",
                    "hub_retention_rate",
                )
            ]
            for r in quality
        ],
    )
    report.paragraph(
        "TV là khoảng cách total variation. Hub là top 1% bậc nguồn, hòa bậc theo ID. "
        "Bậc, thành phần liên thông và nhãn tính chính xác trên G₀ vô hướng đơn. "
        "Sampling theo cập nhật mang điều kiện workload. Một seed chính chỉ mô tả "
        "lượt lấy mẫu này. Mỗi seed phụ được đưa vào bảng khi đã chạy."
    )
    report.link("So sánh phương pháp và chi phí", "sampling_method_comparison.csv")
    report.link("Chất lượng đồ thị và số liệu full", "sampling_quality.csv")
    report.heading("D2.2 · Sáu stream độc lập")
    report.paragraph(
        "Mỗi stream replay từ cùng G₀ của biến thể. Index CSV bắt đầu từ 1. "
        "Phép so sánh trạng thái cuối kiểm mọi cặp bị update chạm tới. "
        "Các cặp còn lại giữ nguyên theo phép chiếu G₀."
    )
    report.table(
        ["Stream", "Prefix chung qua năm cỡ", "Giữ lại XS", "Giữ lại S"],
        [
            [
                name,
                count,
                *[
                    next(
                        (
                            r["retained_updates"]
                            for r in retention
                            if r["variant"] == variant
                            and r["stream"] == name
                            and r["operation"] == r["edge_label"] == "all"
                        ),
                        None,
                    )
                    for variant in ("xs", "s")
                ],
            ]
            for name, count in validation["common_prefix"].items()
        ],
    )
    complete_sizes = [
        variant.upper()
        for variant, entries in data["streams"].items()
        if entries
        and all(
            r["updates"] == r["source_updates"] and r["validation"] == "PASS"
            for r in entries.values()
        )
    ]
    if complete_sizes:
        report.paragraph(
            f"Các cỡ {', '.join(complete_sizes)} giữ toàn bộ bản ghi của sáu stream. "
            "Các cỡ này có thể dùng cùng chuỗi update khi khảo sát thay đổi quy mô G₀."
        )
    report.link("Retention theo stream, nhãn và thao tác", "update_retention.csv")
    report.link("Retention screening theo phương pháp", "screening_update_retention.csv")
    report.heading("D2.3 · Query gốc đã khóa")
    report.paragraph(
        f"{len(profiles)} member corpus, {len(main_order)} Q chính, "
        f"{len(pilot_order)} Q pilot và {len(lock.get('supplemental', []))} Q bổ sung. "
        f"Đối chiếu inventory Gate C {lock.get('gate_c_inventory', {}).get('status', 'BLOCKED')}."
    )
    report.paragraph(
        "Đếm k hợp lệ theo min-cut chính xác. Khi đối chiếu k, lọc cùng query_id "
        "theo tất cả mức k được yêu cầu. Tầng legacy, nhãn ngoài miền và bản "
        "đẳng cấu được ghi riêng trong bảng kiểm kê."
    )
    report.table(
        ["Tình trạng corpus", "Số Q"], sorted(Counter(q["status"] for q in profiles).items())
    )
    report.table(
        ["k", "Số Q hợp lệ"], sorted(Counter(r["k"] for r in budgets if r["eligible"]).items())
    )
    for name, label in (
        ("query_selection.csv", "Kiểm kê và thứ tự khóa"),
        ("query_strata_coverage.csv", "Độ phủ phân tầng"),
        ("query_budget_eligibility.csv", "Ngân sách k và tỷ lệ cạnh thiếu"),
    ):
        report.link(label, name)
    report.heading("D2.4 · Kiểm tra cấu trúc và pilot")
    report.paragraph(
        f"Cấu trúc {validation['status']} với {validation['workloads']} tổ hợp được "
        f"lập chỉ mục và {validation['checks']} dòng kiểm tra. Pilot dùng prefix tối "
        f"đa {config['pilot_prefix_updates']} update từ G₀, "
        f"wall timeout {config['pilot_timeout_seconds']} giây mỗi case."
    )
    report.table(
        ["Engine", "Trạng thái", "Case"],
        [
            [engine, outcome, count]
            for (engine, outcome), count in sorted(
                Counter((r.get("engine", "—"), r["status"]) for r in matching).items()
            )
        ],
    )
    report.table(
        ["Case chưa hoàn tất", "Trạng thái", "Lý do"],
        [
            [r.get("case_id", r.get("engine", "—")), r["status"], r.get("reason")]
            for r in matching
            if not r["status"].startswith("SUCCESS") and r["status"] != "NOT_APPLICABLE"
        ],
    )
    report.paragraph(
        "Digest IF-3 là bằng chứng chẩn đoán từ E2 trên prefix. Trạng thái không có "
        "sự kiện chỉ áp dụng khi engine xử lý đủ prefix. Pilot giới hạn tài nguyên "
        "ngoài engine. RF69 yêu cầu không giới hạn không gian địa chỉ ở IF-4. D2 dùng IF-3 "
        "và giới hạn byte đầu ra native. Đối chiếu tuple độc lập chỉ có phạm vi fixture. "
        "E1 tích hợp chưa có bằng chứng. Giấy phép riêng cho bản phân phối dẫn xuất chưa xác định."
    )
    completed = [r for r in matching if r["status"].startswith("SUCCESS")]
    if completed:
        peak = max(completed, key=lambda row: row.get("max_events_per_update", 0))
        report.paragraph(
            f"Đỉnh ghi nhận {peak['max_events_per_update']} sự kiện trên một update "
            f"trong {peak['case_id']}. Cảnh báo khối lượng ở ngưỡng 10.000 "
            "sự kiện trên một update của prefix hoàn tất."
        )
    report.link("Trạng thái, số sự kiện và giới hạn từng case", "matching_pilot.csv")
    report.link("Các tổ hợp bàn giao D3", "workload_manifest.csv")
    report.link("Kiểm tra workload", "workload_validation.csv")
    report.heading("Bàn giao D3")
    report.paragraph(
        "Dùng cùng Q chính và k hợp lệ qua năm mức. Dùng workload retained đầy đủ "
        "để đánh giá độ sẵn có, hoặc prefix chung theo từng stream để kiểm soát số "
        "update. Prefix chung có thể khác tỷ lệ xóa giữa các kích thước. Giữ "
        "XS/S cho kiểm tra tích hợp trước khi tăng quy mô. Dùng cột nhãn còn thiếu "
        "và trạng thái pilot để ghi nguy cơ timeout, không có update hoặc result explosion."
    )
    report.table(
        ["Stage thực thi", "Trạng thái", "Đỉnh RSS (KiB)", "Lý do"],
        [
            [
                key,
                val["status"],
                (val.get("measurement") or val.get("resumed_measurement") or {}).get(
                    "peak_rss_kib"
                ),
                val.get("reason"),
            ]
            for key, val in states.items()
        ],
    )
    report.heading("Biểu đồ từ bảng nguồn")
    report.paragraph("CCDF bậc dùng hàm bậc thang. Bảng chất lượng lưu cả đỉnh bậc 0.")
    plot_inputs(
        report,
        quality,
        comparisons,
        retention,
        profiles,
        main_order,
        budgets,
        matching,
        {**identity, "selection_seed": config["seed"]},
    )
    report.save()


def plot_inputs(
    report: Report,
    quality: list[dict],
    comparisons: list[dict],
    retention: list[dict],
    profiles: list[dict],
    main: dict,
    budgets: list[dict],
    matching: list[dict],
    identity: dict,
) -> None:
    def points(name, rows, title, group, x, y, xlabel, ylabel, *, ccdf=False):
        rows = [row for row in rows if row.get(y) is not None]
        groups = list(dict.fromkeys(row[group] for row in rows))

        def draw(ax):
            for i, key in enumerate(groups):
                series = [row for row in rows if row[group] == key]
                if ccdf:
                    series = sorted(series, key=lambda row: row[x])
                ax.plot(
                    [r[x] for r in series],
                    [r[y] for r in series],
                    label=key,
                    marker=("o", "s", "^", "d", "x", "+", "v", "p")[i % 8],
                    markersize=3,
                    markevery=max(1, len(series) // 12),
                    drawstyle="steps-pre" if ccdf else "default",
                    color=(
                        "#245BC5",
                        "#526174",
                        "#007F86",
                        "#A65B22",
                        "#6059A1",
                        "#8191A5",
                        "#172334",
                        "#867c51",
                    )[i % 8],
                )
            ax.set(xlabel=xlabel, ylabel=ylabel)
            if ccdf:
                ax.set_xscale("log")
                ax.set_yscale("log")
            else:
                ax.set_ylim(bottom=0)
            ax.legend(fontsize=8, ncols=2)

        _plot(report, name, rows, title, identity, draw)
        if rows:
            report.figure(name, title)

    sizes = [
        {"variant": r["variant"], "metric": field, "count": r[field]}
        for r in sorted(quality, key=lambda row: row["vertices"])
        for field in ("vertices", "edges")
    ]
    points(
        "graph_size",
        sizes,
        "Số đỉnh và cạnh của G₀",
        "metric",
        "variant",
        "count",
        "Biến thể",
        "Số bản ghi",
    )
    points(
        "method_updates",
        [{**r, "group": f"{r['method']} / {r['seed']}"} for r in comparisons if r.get("variant")],
        "Giữ cập nhật trong screening",
        "group",
        "variant",
        "mean_retention_rate",
        "Biến thể",
        "Tỷ lệ trung bình qua sáu stream",
    )
    ccdf = []
    labels = []
    for r in quality:
        count = 0
        for degree, occurrences in sorted(
            r["degree_histogram"].items(), key=lambda item: -int(item[0])
        ):
            count += occurrences
            ccdf.append(
                {
                    "variant": r["variant"],
                    "degree": int(degree),
                    "ccdf": count / r["vertices"],
                    "occurrences": occurrences,
                    "zero_degree": r["isolates"],
                    "vertex_denominator": r["vertices"],
                }
            )
        for label in sorted({key for row in quality for key in row["edge_labels"]}, key=int):
            labels.append(
                {
                    "variant": r["variant"],
                    "label": label,
                    "edges": r["edges"],
                    "share": r["edge_labels"].get(label, 0) / r["edges"] if r["edges"] else None,
                }
            )
    points(
        "degree_ccdf",
        [r for r in ccdf if r["degree"] > 0],
        "Đuôi phân bố bậc G₀",
        "variant",
        "degree",
        "ccdf",
        "Bậc dương (log), bậc 0 có trong bảng chất lượng",
        "P(D ≥ d), mẫu số gồm bậc 0 (log)",
        ccdf=True,
    )
    points(
        "edge_labels",
        labels,
        "Phân bố nhãn cạnh G₀",
        "variant",
        "label",
        "share",
        "Nhãn cạnh",
        "Tỷ lệ trên số cạnh của biến thể",
    )
    total = [
        r
        for r in retention
        if r["operation"] == r["edge_label"] == "all" and r["variant"] != "full"
    ]
    points(
        "retention_by_size",
        total,
        "Giữ update theo kích thước",
        "stream",
        "variant",
        "retention_rate",
        "Biến thể",
        "Tỷ lệ trên toàn stream gốc",
    )
    points(
        "delete_share",
        total,
        "Tỷ lệ xóa sau khi lọc",
        "stream",
        "variant",
        "retained_delete_share",
        "Biến thể",
        "Số xóa / retained updates",
    )
    counts = Counter()
    denominators = Counter()
    for r in retention:
        if r["edge_label"] != "all" and r["operation"] == "all" and r["variant"] != "full":
            key = r["variant"], r["edge_label"]
            counts[key] += r["retained_updates"]
            denominators[key] += r["original_updates"]
    points(
        "retention_by_label",
        [
            {
                "variant": v,
                "edge_label": label,
                "original_updates": denominators[v, label],
                "retained_updates": count,
                "retention_rate": count / denominators[v, label],
            }
            for (v, label), count in counts.items()
        ],
        "Giữ update theo nhãn cạnh",
        "edge_label",
        "variant",
        "retention_rate",
        "Biến thể",
        "Tỷ lệ trên tổng bản ghi cùng nhãn qua sáu stream",
    )
    if profiles:
        scopes = {"corpus": profiles, "main": [q for q in profiles if q["query_id"] in main]}
        for field, name, title in (
            ("label_group", "query_labels", "Nhóm nhãn của Q"),
            ("topology", "query_topology", "Nhóm cấu trúc của Q"),
        ):
            groups = sorted({row[field] for row in profiles})
            query_rows = []
            for scope, suite in scopes.items():
                counts = Counter(q[field] for q in suite)
                query_rows.extend(
                    {
                        "scope": scope,
                        "group": group,
                        "count": counts[group],
                        "denominator": len(suite),
                        "share": counts[group] / len(suite) if suite else None,
                    }
                    for group in groups
                )

            def draw_groups(ax):
                names = {
                    "unknown_unsupported": "Chưa phân loại",
                    "sparse_cyclic": "Chu trình thưa",
                    "dense_cyclic": "Chu trình dày",
                    "mixed": "Nhãn hỗn hợp",
                }
                for scope, shift, color in (
                    ("corpus", -0.18, "#8191A5"),
                    ("main", 0.18, "#245BC5"),
                ):
                    series = [
                        r for r in query_rows if r["scope"] == scope and r["share"] is not None
                    ]
                    if not series:
                        continue
                    bars = ax.barh(
                        [i + shift for i in range(len(groups))],
                        [r["share"] * 100 for r in series],
                        height=0.32,
                        color=color,
                        label="Corpus" if scope == "corpus" else "Q chính",
                    )
                    ax.bar_label(
                        bars, labels=[str(r["count"]) for r in series], padding=3, fontsize=8
                    )
                ax.set_yticks(range(len(groups)), [names.get(group, group) for group in groups])
                ax.set(
                    xlim=(0, 110),
                    xlabel="Tỷ trọng trong từng bộ Q (%) · giá trị trên thanh là số Q",
                )
                ax.legend(fontsize=9, frameon=False)

            _plot(report, name, query_rows, title, identity, draw_groups)
            report.figure(name, title)
    points(
        "query_k",
        [
            {"scope": "main", "k": k, "count": sum(r["eligible"] for r in budgets if r["k"] == k)}
            for k in range(4)
        ]
        if budgets
        else [],
        "Ngân sách k hợp lệ",
        "scope",
        "k",
        "count",
        "k",
        "Số Q",
    )

    status_counts = Counter(row["status"] for row in matching)
    rows = [{"status": k, "cases": n} for k, n in sorted(status_counts.items())]

    def draw_status(ax):
        ax.barh([row["status"] for row in rows], [row["cases"] for row in rows], color="#245BC5")
        ax.set_xlabel("Số case (E1 blocker ghi một dòng)")

    _plot(report, "pilot_status", rows, "Trạng thái matching pilot", identity, draw_status)
    if rows:
        report.figure("pilot_status", "Trạng thái matching pilot")
