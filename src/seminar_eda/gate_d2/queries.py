"""Audit, deduplicate and lock the original NewSP query selection."""

from collections import Counter, defaultdict, deque
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from seminar_eda.gate_b.newsp import query_records
from seminar_eda.gate_c.queries import inspect_queries

STRATUM = ("vertices", "edges", "topology", "label_group", "edge_connectivity")


def labeled_graph(raw: bytes) -> tuple[dict, dict]:
    vertices, edges = {}, {}
    for op, args in query_records(BytesIO(raw))[0]:
        if op == b"v":
            vertices[args[0]] = args[1]
        else:
            u, v, label = args
            edges[min(u, v), max(u, v)] = label
    return vertices, edges


def signatures(vertices: dict, edges: dict) -> dict:
    neighbors = defaultdict(list)
    for (u, v), label in edges.items():
        neighbors[u].append((label, vertices[v]))
        neighbors[v].append((label, vertices[u]))
    return {v: (label, tuple(sorted(neighbors[v]))) for v, label in vertices.items()}


def isomorphic(left: tuple[dict, dict], right: tuple[dict, dict]) -> bool:
    """Exact labeled bijection, preserving both edges and nonedges."""
    a, ea = left
    b, eb = right
    sa, sb = signatures(a, ea), signatures(b, eb)
    if len(ea) != len(eb) or Counter(sa.values()) != Counter(sb.values()):
        return False
    candidates = {u: [v for v in b if sb[v] == sig] for u, sig in sa.items()}
    order = sorted(a, key=lambda u: (len(candidates[u]), -len(sa[u][1]), u))
    mapping, used = {}, set()

    def search(depth: int) -> bool:
        if depth == len(order):
            return True
        u = order[depth]
        for v in candidates[u]:
            if v in used or any(
                ea.get(tuple(sorted((u, x)))) != eb.get(tuple(sorted((v, y))))
                for x, y in mapping.items()
            ):
                continue
            mapping[u] = v
            used.add(v)
            if search(depth + 1):
                return True
            used.remove(v)
            del mapping[u]
        return False

    return search(0)


def classify(row: dict) -> str:
    labels = tuple(sorted(row.get("edge_labels", {})))
    if len(labels) > 1:
        return "mixed"
    return str(labels[0]) if labels else "unavailable"


def strata_pick(rows: list[dict], target: int) -> list[dict]:
    """Round-robin label groups and exact structural strata within each label."""
    groups = defaultdict(lambda: defaultdict(deque))
    for row in rows:
        groups[row["label_group"]][tuple(row[field] for field in STRATUM)].append(row)
    queues = {
        label: deque(sorted(strata.values(), key=lambda queue: queue[0]["priority"]))
        for label, strata in groups.items()
    }
    selected = []
    while len(selected) < target and any(queues.values()):
        for label in sorted(queues):
            group = queues[label]
            if not group:
                continue
            queue = group.popleft()
            selected.append(queue.popleft())
            if queue:
                group.append(queue)
            if len(selected) == target:
                break
    return selected


def select_queries(
    archive: ZipFile,
    paths: list[str],
    seed: int,
    main_count: int,
    pilot_count: int,
    vertex_domain: set[int],
    edge_domain: set[int],
) -> tuple[list[dict], list[dict], list[dict]]:
    profiles = inspect_queries(archive, paths, 128)["queries"]
    buckets = defaultdict(list)
    eligible = []
    for row in profiles:
        row["label_group"] = classify(row)
        row["priority"] = sha256(f"{seed}:{row['path']}".encode()).hexdigest()
        row["status"] = "UNSUPPORTED_SCHEMA"
        row["duplicate_of"] = None
        if row["schema"] != "newsp_labeled":
            continue
        if not row.get("edge_connectivity") or not row["dense_zero_based_ids"]:
            row["status"] = "OUTSIDE_COMMON_QUERY_CONTRACT"
            continue
        if (
            not set(row["vertex_labels"]) <= vertex_domain
            or not set(row["edge_labels"]) <= edge_domain
        ):
            row["status"] = "SOURCE_LABEL_UNAVAILABLE"
            continue
        row["status"] = "ELIGIBLE"
        eligible.append(row)
    unique = []
    for row in sorted(eligible, key=lambda entry: (entry["priority"], entry["path"])):
        graph = labeled_graph(archive.read(row["path"]))
        fingerprint = tuple(sorted(signatures(*graph).values()))
        bucket = buckets[fingerprint]
        duplicate = next((q for q, other in bucket if isomorphic(graph, other)), None)
        if duplicate is None:
            bucket.append((row["query_id"], graph))
            unique.append(row)
        else:
            row.update(status="LABELED_ISOMORPH", duplicate_of=duplicate)
    main = strata_pick(unique, main_count)
    # Broad pilot coverage, with one common k=0/1 query per available label group.
    paired = strata_pick([q for q in main if q["edge_connectivity"] > 1], pilot_count // 2)
    paired_ids = {q["query_id"] for q in paired}
    pilot = paired + strata_pick(
        [q for q in main if q["query_id"] not in paired_ids], pilot_count - len(paired)
    )
    return profiles, main, pilot


def write_queries(
    target: Path, archive: ZipFile, main: list[dict], pilot: list[dict]
) -> dict[str, dict]:
    exports = {}
    for suite, queries in (("main", main), ("pilot", pilot)):
        (target / suite).mkdir()
        for index, query in enumerate(queries, 1):
            path = target / suite / f"q-{index:03}.graph"
            raw = archive.read(query["path"])
            path.write_bytes(raw)
            if sha256(path.read_bytes()).hexdigest() != query["member_sha256"]:
                raise ValueError(f"Exported query bytes mismatch for {query['query_id']}")
            exports.setdefault(query["query_id"], {})[suite] = str(path.relative_to(target))
    return exports


def query_budgets(main: list[dict]) -> list[dict]:
    return [
        {
            "query_id": row["query_id"],
            "edge_connectivity": row["edge_connectivity"],
            "k": k,
            "eligible": k < row["edge_connectivity"],
            "missing_edge_fraction": k / row["edges"] if k < row["edge_connectivity"] else None,
        }
        for row in main
        for k in range(4)
    ]
