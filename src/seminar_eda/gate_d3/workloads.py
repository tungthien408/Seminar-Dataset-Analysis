"""Derive D3 inputs from the immutable D2 workload ZIP."""

from collections import Counter
from hashlib import sha256
from io import StringIO
from pathlib import Path
from zipfile import ZipFile
import csv

from seminar_eda.gate_b.newsp import _initial_projection, _replay, record

from .artifacts import decode, digest, identity, verify_zip, write_csv, write_json

D2_MANIFEST = "workload_archive_manifest.json"


def verified_d2(path: Path, config: dict) -> dict:
    if digest(path) != config["workload_sha256"]:
        raise ValueError("Gate D2 workload ZIP SHA-256 mismatch")
    manifest = verify_zip(path, D2_MANIFEST, "output_sha256")
    if (
        manifest["run_id"] != config["run_id"]
        or manifest["bundle"] != "workload"
        or manifest["structural_status"] != "PASS"
    ):
        raise ValueError("Unexpected or structurally unvalidated D2 workload ZIP")
    return manifest


def query_suites(archive: ZipFile, seed: int, size: int) -> dict:
    source = decode(archive.read("query_manifest.json"))
    queries = {}
    for name in source["main"]:
        row = source["queries"][name]
        path = row["paths"]["main"]
        raw = archive.read(path)
        keys = [record(line, static=True) for line in raw.rstrip().splitlines()]
        coordinates = sorted(fields[0] for op, fields in keys if op == b"v")
        density = 2 * row["edges"] / (row["vertices"] * (row["vertices"] - 1))
        if (
            sha256(raw).hexdigest() != row["sha256"]
            or len(coordinates) != row["vertices"]
            or row["eligible_k"] != list(range(row["edge_connectivity"]))
        ):
            raise ValueError(f"Inconsistent D2 query registration: {name}")
        queries[name] = {
            "path": path,
            "sha256": row["sha256"],
            "coordinates": coordinates,
            "source_member": row["source_member"],
            "vertices": row["vertices"],
            "edges": row["edges"],
            "density": density,
            "topology": "sparse" if density < 0.5 else "dense",
            "edge_labels": row["edge_labels"],
            "vertex_labels": row["vertex_labels"],
            "edge_connectivity": row["edge_connectivity"],
            "eligible_k": row["eligible_k"],
            "symmetry": row.get("orbit_count"),
        }
    if not set(source["pilot"]) <= queries.keys():
        raise ValueError("D2 pilot query outside MAIN60")
    for name in source["pilot"]:
        row = source["queries"][name]
        if archive.read(row["paths"]["pilot"]) != archive.read(row["paths"]["main"]):
            raise ValueError(f"Pilot query bytes differ from original MAIN60: {name}")
    main = list(queries)
    apx = [name for name in main if 1 in queries[name]["eligible_k"]]
    extended = [name for name in main if 2 in queries[name]["eligible_k"]]
    exact = [name for name in main if queries[name]["eligible_k"] == [0]]
    if (
        len(main),
        len(apx),
        len(extended),
        len(exact),
        len(set(source["pilot"])),
        sum(3 in q["eligible_k"] for q in queries.values()),
    ) != (60, 35, 3, 25, 8, 1):
        raise ValueError("D2 query counts differ from approved inventory")
    strata = {}
    for name in apx:
        row = queries[name]
        bins = {
            ("vertices", row["vertices"]),
            ("edges", row["edges"]),
            ("topology", row["topology"]),
            ("connectivity", row["edge_connectivity"]),
            ("labels", tuple(sorted(row["edge_labels"]))),
        }
        bins.update(("label", label) for label in row["edge_labels"])
        if row["symmetry"] is not None:
            bins.add(("orbits", row["symmetry"]))
        strata[name] = bins
    frequency = Counter(item for bins in strata.values() for item in bins)
    selected, why, covered = [], {}, set()
    while len(selected) < size:

        def priority(name):
            new = strata[name] - covered
            return (-len(new), -sum(1 / frequency[x] for x in sorted(new)), identity([seed, name]))

        name = min(set(apx) - set(selected), key=priority)
        why[name] = {
            "rank": len(selected) + 1,
            "new_strata": sorted(strata[name] - covered),
            "seed_tie_break_sha256": identity([seed, name]),
            "reason": "Greedy uncovered strata, rarity tie-break, then seeded SHA-256",
        }
        selected.append(name)
        covered.update(strata[name])
    return {
        "seed": seed,
        "core_selection": why,
        "queries": queries,
        "suites": {
            "MAIN60": main,
            "APX35": apx,
            "CORE12": selected,
            "PILOT8": source["pilot"],
            "EXACT_ONLY25": exact,
            "EXTENDED": extended,
        },
    }


def stream_input(archive: ZipFile, source: dict, count: int) -> tuple[bytes, list[int], list]:
    lines = archive.read(source["stream_file"]).splitlines(keepends=True)
    indices = list(csv.DictReader(StringIO(archive.read(source["index_file"]).decode())))
    if len(lines) != len(indices) or count > len(lines):
        raise ValueError("Stream and index budget mismatch")
    if any(int(row["sample_update_index"]) != n for n, row in enumerate(indices, 1)):
        raise ValueError("Retained stream indices are not contiguous")
    original = [int(row["source_update_index"]) for row in indices]
    if any(a >= b for a, b in zip([0, *original], original)):
        raise ValueError("Original stream indices are not strictly increasing")
    raw = b"".join(lines[:count])
    parsed = [record(line, static=False) for line in lines[:count]]
    if any(item is None or item[0] not in {b"e", b"-e"} for item in parsed):
        raise ValueError("Invalid D2 edge update")
    return raw, original[:count], parsed


def stream_metadata(archive: ZipFile, source: dict, count: int) -> tuple[dict, list]:
    raw, original, parsed = stream_input(archive, source, count)
    counts = Counter(op for op, _ in parsed)
    labels = {
        key: dict(Counter(coords[2] for op, coords in parsed if op == kind))
        for key, kind in (("insert", b"e"), ("delete", b"-e"))
    }
    return {
        "source": {
            key: source[key]
            for key in ("stream_file", "sha256", "index_file", "index_sha256", "original_sha256")
        },
        "updates": count,
        "sha256": sha256(raw).hexdigest(),
        "indices_sha256": identity(original),
        "insertions": counts[b"e"],
        "deletions": counts[b"-e"],
        "insertion_share": counts[b"e"] / count,
        "deletion_share": counts[b"-e"] / count,
        "edge_labels_by_operation": labels,
        "original_indices": original,
        "operations": ["+" if op == b"e" else "-" for op, _ in parsed],
    }, parsed


def materialize(path: Path, config: dict, design: dict, output: Path) -> dict:
    """Read each graph once, retaining only stream endpoints and touched edges."""
    d2 = verified_d2(path, config["d2"])
    output.mkdir(parents=True, exist_ok=True)
    with ZipFile(path) as archive:
        queries = query_suites(archive, config["seed"], config["core_size"])
        inventory = decode(archive.read("graph_manifest.json"))
        streams = decode(archive.read("stream_manifest.json"))["variants"]
        graph_fields = (
            "graph_file",
            "sha256",
            "vertices",
            "edges",
            "density",
            "components",
            "largest_component_share",
            "edge_labels",
            "P50",
            "P95",
            "P99",
            "degree_max",
            "degree_mean",
            "isolates",
        )
        graphs = {
            g: {k: inventory["variants"][g.lower()][k] for k in graph_fields}
            for g in design["graphs"]
        }
        common, parsed = {}, {}
        counts = {
            design["common_updates"],
            design["experiments"]["PILOT_D4"]["updates"],
            *design["experiments"]["PILOT_D4"]["large"]["updates"],
        }
        for name in design["streams"]:
            source = streams["xs"][f"{name}.graph"]
            for count in sorted(counts):
                key = f"{name}/{count}"
                common[key], parsed[key] = stream_metadata(archive, source, count)
        native = {}
        stress = design["experiments"]["EXP08"]
        validation = []
        for variant, graph in graphs.items():
            native_parsed = {}
            if variant in stress["graphs"]:
                for name in stress["streams"]:
                    key = f"{variant}/{name}/{design['native_updates']}"
                    source = streams[variant.lower()][f"{name}.graph"]
                    native[key], native_parsed[key] = stream_metadata(
                        archive, source, design["native_updates"]
                    )
            cases = {**parsed, **native_parsed}
            vertices, initial, quality = _initial_projection(
                archive,
                graph["graph_file"],
                {key: (rows, "complete") for key, rows in cases.items()},
            )
            blocked = any(
                quality[key]
                for key in (
                    "invalid_syntax",
                    "ambiguous_vertices",
                    "ambiguous_edges",
                    "undeclared_endpoint_tracked",
                    "self_loops_tracked",
                )
            )
            for key, rows in cases.items():
                result = _replay(rows, "touched pairs", vertices, initial, blocked)
                metadata = common.get(key) or native[key]
                result["first_unapplied_source_index"] = (
                    metadata["original_indices"][result["first_unapplied_line"] - 1]
                    if result["first_unapplied_line"]
                    else None
                )
                metadata.setdefault("replay", {})[variant] = result
                validation.append({"stream_id": key, "graph": variant, **result})
            if (quality["vertex_records"], quality["edge_records"]) != (
                graph["vertices"],
                graph["edges"],
            ):
                raise ValueError(f"D2 graph counts disagree for {variant}")
    write_json(output / "query_suites.json", queries)
    write_json(
        output / "common_stream_manifest.json",
        {"common": common, "native": native, "index_base": 1},
    )
    write_csv(output / "common_stream_validation.csv", validation)
    input_manifest = {
        "d2_archive_sha256": config["d2"]["workload_sha256"],
        "d2_run_id": d2["run_id"],
        "d2_run_identity": d2["identity"],
        "d2_published_commit": config["d2"]["published_commit"],
        "d2_raw_source": d2["source"],
        "namespace": inventory["namespace"],
        "graphs": graphs,
        "validation": "PASS"
        if all(r["replay_status"] == "success" for r in validation)
        else "BLOCKED",
    }
    write_json(output / "input_manifest.json", input_manifest)
    return input_manifest
