"""Evidence-driven rubric, compatibility, and fixed-weight uncertainty ranges."""

from collections import Counter

SNAP = "livejournal_snap_undirected"
PROCESSED = "livejournal_rapidflow"
SNB = "snb_interactive_v1"
NETFLOW = "netflow_newsp"
DATASETS = (SNAP, PROCESSED, SNB, NETFLOW)
ALGORITHM_COMMIT = "a2c8bba5592f23a145b4f18ad35097825db0ea5e"
ALGORITHM_URL = f"https://github.com/iamqthanq/Seminar_RapidFlow/blob/{ALGORITHM_COMMIT}/"
RF_URL = "https://github.com/shixuansun/RapidFlow/tree/2ea4f4c35bcee95940a5e6c17a74a2a111afc2c1"


def weighted_scores(components: dict, rubric: dict) -> dict:
    if set(components) != set(rubric) or sum(v["weight"] for v in rubric.values()) != 100:
        raise ValueError("Rubric requires all approved criteria and 100% total weight")
    score = evaluated = 0
    for key, info in rubric.items():
        value = components[key]["score"]
        if value is not None:
            if type(value) is not int or not 0 <= value <= 5:
                raise ValueError(f"Invalid score for {key}")
            score += info["weight"] * value / 5
            evaluated += info["weight"]
    return {
        "weighted_score": score if evaluated == 100 else None,
        "lower": score,
        "upper": score + 100 - evaluated,
        "evaluated_weight_pct": evaluated,
    }


def _entry(score: int | None, reason: str, ref: str, scope: str, blocker: str = "") -> dict:
    return {
        "score": score,
        "reason": reason,
        "evidence": ref,
        "scope": scope,
        "confidence": "UNASSESSED" if score is None else "BOUNDED_TO_SCOPE",
        "assumptions": "Áp dụng rubric Gate C cho đúng biến thể và phạm vi bằng chứng.",
        "blocker": blocker,
    }


def _find(result: dict, dataset: str, name: str) -> dict:
    return result.get(f"{dataset}.{name}", {}).get("details") or {}


def _label_context(q: dict, graph: dict, streams: dict) -> dict:
    if graph.get("scope") != "complete_file":
        return {"status": "BLOCKED", "reason": "Requires complete G0 label counts"}
    labels = graph.get("edge_label_records", {})
    vertex_labels = graph.get("vertex_label_records", {})
    edge_counts = sum(labels.values())
    rows = []
    for query in q.get("queries", []):
        if not query.get("valid_simple"):
            continue
        q_labels = set(query["edge_labels"])
        coverage = {}
        for name, stream in streams.items():
            signatures = stream["update_label_signatures"]
            # NewSP declares one vertex label in this G0. Require the actual domain to confirm it.
            if len(vertex_labels) == 1 and vertex_labels.keys() == query["vertex_labels"].keys():
                only_label = next(iter(vertex_labels))
                coverage[name] = sum(
                    n
                    for key, n in signatures.items()
                    if key in {f"{only_label}:{only_label}:{label}" for label in q_labels}
                )
            else:
                coverage[name] = None
        rows.append(
            {
                "path": query["path"],
                "topology": query["topology"],
                "vertices": query["vertices"],
                "absent_g0_edge_labels": sorted(q_labels - labels.keys(), key=int),
                "absent_g0_vertex_labels": sorted(
                    query["vertex_labels"].keys() - vertex_labels.keys(), key=int
                ),
                "minimum_g0_edge_label_fraction": (
                    min(labels.get(label, 0) for label in q_labels) / edge_counts
                    if q_labels and edge_counts
                    else None
                ),
                "per_stream_updates_with_compatible_label_signature": coverage,
                "k": 0,
                "scope": "Label filter only; no inference of matches",
            }
        )
    return {"status": "SUCCESS", "queries": rows}


def compatibility(result: dict) -> dict:
    rows = []
    details = {
        SNAP: (
            "SNAP edge list vô hướng; không có nhãn nguồn, G0/Q dạng parser hay stream",
            "Bổ sung nhãn hoặc stream cần biến thể và phê duyệt",
        ),
        PROCESSED: (
            "Paper mô tả workload CSM có nhãn; bytes/schema chưa truy cập",
            "Cần G0/S/Q, điều khoản, checksum và contract",
        ),
        SNB: (
            "CSV dị thể có hướng theo schema; thao tác thêm đỉnh và nhiều cạnh nguyên tử",
            "ID ghép, hướng, quan hệ và giao dịch cần chính sách semantics được duyệt",
        ),
        NETFLOW: (
            "G0/S/Q NewSP có nhãn số và cạnh vô hướng; subset Q chuẩn, legacy riêng",
            "Chỉ Q kiểm đủ cấu trúc/nhãn; xóa whitespace cuối file khi cần, giữ source",
        ),
    }
    for dataset in DATASETS:
        for engine in ("RapidFlow", "E1", "E2"):
            status = (
                "UNVERIFIED"
                if dataset == PROCESSED or engine == "E1"
                else "REQUIRES_SEMANTIC_TRANSFORMATION"
                if dataset in (SNAP, SNB)
                else "COMPATIBLE_AFTER_FORMAT_CONVERSION"
            )
            execution = (
                "BLOCKED — E1 tích hợp và parity chưa khóa"
                if engine == "E1"
                else "BLOCKED — release/CLI E2 cho G0 đầy đủ chưa được xác minh"
                if engine == "E2"
                else "Xem C5-RF"
                if dataset == NETFLOW
                else "BLOCKED — thiếu workload tương thích"
            )
            rows.append(
                {
                    "dataset": dataset,
                    "engine": engine,
                    "compatibility": status,
                    "input_scope": details[dataset][0],
                    "conditions": details[dataset][1],
                    "vertex_updates": "Không dùng trong so sánh RF-02/D-R",
                    "edge_updates": "e/-e",
                    "mapping": "Injective, non-induced" if engine != "E1" else "UNVERIFIED",
                    "budget": {"RapidFlow": "k=0", "E1": "UNVERIFIED", "E2": "0≤k<λ(Q)"}[engine],
                    "output": {
                        "RapidFlow": "Scalar aggregate of update delta counts; no tuple parity claim",
                        "E1": "UNVERIFIED",
                        "E2": "ENTERED/EXITED threshold crossings per committed edge update",
                    }[engine],
                    "execution": execution,
                    "source": RF_URL
                    if engine == "RapidFlow"
                    else ALGORITHM_URL + "docs/rapidflow_apx_contract.md",
                }
            )
    labels = _label_context(
        _find(result, NETFLOW, "C4"),
        _find(result, NETFLOW, "C2"),
        _find(result, NETFLOW, "C3").get("streams", {}),
    )
    rf = _find(result, NETFLOW, "C5-RF")
    return {
        "matrix": rows,
        "query_label_feasibility": labels,
        "pilot": {"RapidFlow": rf or {"status": "BLOCKED"}, "E1": "BLOCKED", "E2": "BLOCKED"},
        "sampling": {
            "status": "NOT_REQUIRED" if rf.get("status") == "SUCCESS" else "BLOCKED",
            "scope": "Gate C NetFlow pilot only; sample design for E1/E2 remains proposed",
            "reason": (
                "Full G0 and a source-order prefix passed resource and input smoke."
                if rf.get("status") == "SUCCESS"
                else "Need bounded, validated engine path before deciding graph sampling is required."
            ),
            "sequence": [
                "Reduce Q count",
                "Reduce S to a prefix",
                "Use independent S",
                "Sample G0 if needed",
            ],
            "conditional_methods": [
                "uniform induced vertex sample",
                "seeded BFS induced vertex sample",
            ],
            "validation": (
                "Keep source IDs and all induced G0 edges. Keep an update iff both endpoints are "
                "retained, preserving relative order. Independent replay and final state required. "
                "Check Q feasibility and compare CCDF, labels, components and update retention. "
                "An internal window needs a verified prefix replay before its first record."
            ),
        },
    }


def evaluate(result: dict, rubric: dict) -> dict:
    output = {}
    for dataset in DATASETS:
        graph = _find(result, dataset, "C2")
        available = result.get(f"{dataset}.INPUT", {}).get("status") == "SUCCESS"
        stream = _find(result, dataset, "C3")
        queries = _find(result, dataset, "C4")
        rf = _find(result, dataset, "C5-RF")
        whole = graph.get("scope") in ("complete_file", "complete_snapshot")
        lit_score = {SNAP: 3, PROCESSED: 4, SNB: 1, NETFLOW: 4}[dataset]
        dynamic = None
        inventory = None
        structural = None
        if dataset == SNAP:
            dynamic, inventory = 0, 1 if available else None
        elif dataset == SNB and available:
            inventory = 2
            if stream.get("streams"):
                dynamic = 3 if stream["data_quality"] == "PASS_IN_SCOPE" else 2
        elif dataset == NETFLOW and available:
            if queries.get("queries"):
                standard = [
                    q for q in queries["queries"] if q.get("e2_query_structure") == "PASS_K0"
                ]
                inventory = 4 if standard else 3
                shown = Counter(q["topology"] for q in standard)
                structural = (
                    4
                    if len(shown) > 1 and len({q["vertices"] for q in standard}) > 1
                    else 3
                    if len(shown) > 1
                    else 1
                    if shown
                    else None
                )
            if stream.get("streams"):
                replayed = sum(
                    row["replay_status"] == "success" and row["scope"] == "complete_file"
                    for row in stream["streams"].values()
                )
                dynamic = 5 if replayed >= 2 else 4 if replayed == 1 else 2
        if whole and dataset in (SNAP, SNB):
            varied = any(len(v["histogram"]) > 1 for v in graph.get("degree", {}).values())
            structural = 2 if varied else 1
        compat = (
            1
            if dataset in (SNAP, SNB)
            else (2 if dataset == NETFLOW and available and inventory == 4 else None)
        )
        component = {
            "dynamic": _entry(
                dynamic,
                "Phạm vi stream, schema và replay hợp đồng nguồn",
                f"checkpoints/{dataset}.C3.json",
                "S theo từng nguồn",
                "Thiếu hoặc chưa xác minh replay" if dynamic is None or dynamic < 4 else "",
            ),
            "availability": _entry(
                inventory,
                "Raw có checksum và kiểm kê G0, S, Q",
                f"checkpoints/{dataset}.INPUT.json",
                "Tệp của đúng biến thể",
                "Thiếu G0/S/Q hoặc điều khoản" if inventory != 5 else "",
            ),
            "compatibility": _entry(
                compat,
                "Đường chuyển đổi và trạng thái engine",
                "compatibility/matrix.csv",
                "C5; tài liệu ghim commit",
                "Chưa xác minh parity E1/E2",
            ),
            "literature": _entry(
                lit_score,
                "Mức liên hệ artifact và thiết lập CSM",
                "literature_review/literature_evidence.json",
                "Không đồng nhất các biến thể",
            ),
            "cost": _entry(
                3 if rf.get("status") == "SUCCESS" else 2 if whole else None,
                "EDA toàn file hoặc RapidFlow pilot trên G0 thật",
                f"checkpoints/{dataset}.C2.json; checkpoints/{NETFLOW}.C5-RF.json",
                "CPU và giới hạn run hiện tại",
                "Chưa đo tài nguyên E1/E2",
            ),
            "diversity": _entry(
                structural,
                "Phân bố bậc hoặc strata hình dạng/kích thước Q",
                f"checkpoints/{dataset}.C2.json; checkpoints/{dataset}.C4.json",
                "G0 hoặc Q được quan sát",
            ),
        }
        mandatory = {
            "source_identified": True,
            "input_available": available,
            "common_graph_contract": False,
            "valid_dynamic_workload": dynamic is not None and dynamic >= 4,
            "query_plan": inventory is not None and inventory >= 4,
            "engine_resource_fit": None,
        }
        output[dataset] = {
            **weighted_scores(component, rubric),
            "components": component,
            "mandatory": mandatory,
            "benchmark_readiness": "READY"
            if all(v is True for v in mandatory.values())
            else "NOT_READY",
            "recommendation": {
                NETFLOW: "Ứng viên chính có điều kiện"
                if dynamic == 5 and inventory == 4
                else "Chờ kiểm G0/S/Q",
                SNB: "Bổ sung cho thiết kế dữ liệu dị thể",
                SNAP: "Dự phòng cấu trúc tĩnh",
                PROCESSED: "Ưu tiên truy tìm; chưa khảo sát thực nghiệm",
            }[dataset],
        }
    sensitivity = {}
    for key, criterion in rubric.items():
        # Remove one criterion's discrimination by setting it to 3 for everyone, weights unchanged.
        intervals = {}
        for dataset, payload in output.items():
            common = {**payload["components"], key: {"score": 3}}
            intervals[dataset] = weighted_scores(common, rubric)
        sensitivity[key] = {
            "weight_unchanged": criterion["weight"],
            "intervals": intervals,
            "strictly_ahead_pairs": strict_pairs(intervals),
        }
    return {
        "datasets": output,
        "strictly_ahead_pairs": strict_pairs(output),
        "sensitivity": sensitivity,
        "sensitivity_method": "Common score 3 for one criterion at a time; fixed weights",
    }


def strict_pairs(intervals: dict) -> list:
    return [
        [a, b]
        for a in intervals
        for b in intervals
        if a != b and intervals[a]["lower"] > intervals[b]["upper"]
    ]
