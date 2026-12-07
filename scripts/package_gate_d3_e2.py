"""Assemble the RF65 candidate package from the pinned handoffs and Gate D2 ZIP."""

import argparse
from collections import defaultdict
from collections.abc import Iterable, Iterator
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import runpy
import shutil
import sqlite3
import stat
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from seminar_eda.gate_b.newsp import record  # noqa: E402
from seminar_eda.gate_d3.artifacts import decode, digest, encode, identity, read_json, write_json  # noqa: E402
from seminar_eda.gate_d3.plan import make_plan, read_config, slots  # noqa: E402
from seminar_eda.gate_d3.workloads import stream_input, verified_d2  # noqa: E402

E2 = "e83420e0ded3b5732f9e799e2be466114f32a8248fe7da8b3b9722e9efa6c604"
IF3 = "b0b4fabca847cbf20998a79c08bebe82610539ccd24d6127698ea082c92d0bb3"
IF45 = "844f1ad1421a978cad77c3c31cab961258a76789b7935e91fe27284da76b53e1"
BINARY = "7881fecc37b99803765a2cf875c09c4e4e1c0f66688ba3102c32dd09913bfb29"
AUDIT = "a9d248183d11d0cb2baf29d49492b54c6a436614"
MODE = "m2/dm-b/none/legacy"
D3 = ROOT / "src/seminar_eda/gate_d3"


def verify_handoff(archive: ZipFile, prefix: str) -> None:
    """Verify exact archive members and the owner's SHA256SUMS."""
    names = archive.namelist()
    sums = prefix + "SHA256SUMS"
    pairs = [line.split("  ", 1) for line in archive.read(sums).decode().splitlines()]
    hashes = {prefix + name: value for value, name in pairs}
    if len(names) != len(set(names)) or len(pairs) != len(hashes) or set(names) != {*hashes, sums}:
        raise ValueError(f"Incomplete or duplicate handoff inventory: {prefix}")
    if archive.testzip() or any(
        sha256(archive.read(n)).hexdigest() != h for n, h in hashes.items()
    ):
        raise ValueError(f"Handoff member mismatch: {prefix}")


def graph_rows(
    raw: Iterable[bytes], *, normalize_edges: bool
) -> Iterator[tuple[str, int, int, int]]:
    """Yield numeric v/e records in the immutable D2 text format."""
    for line in raw:
        parsed = record(line, static=True)
        if parsed is None:
            continue
        op, fields = parsed
        if op == b"v":
            yield "v", fields[0], 0, fields[1]
        else:
            u, v, label = fields
            if normalize_edges and u > v:
                u, v = v, u
            yield "e", u, v, label


def graph_binding(archive: ZipFile, source: str, rules: dict, db: sqlite3.Connection) -> str:
    """Hash external IDs using IF4G1 and an on-disk sort of the full graph."""
    db.execute("DELETE FROM records")
    with archive.open(source) as raw:
        db.executemany(
            "INSERT INTO records VALUES (?, ?, ?, ?)", graph_rows(raw, normalize_edges=True)
        )
    db.commit()
    h = sha256(b"IF4G1")
    for kind in ("v", "e"):
        (count,) = db.execute("SELECT count(*) FROM records WHERE kind=?", (kind,)).fetchone()
        h.update(rules["num"](count))
        for u, v, label in db.execute(
            "SELECT u,v,label FROM records WHERE kind=? ORDER BY u,v", (kind,)
        ):
            h.update(rules["signed"](u))
            if kind == "e":
                h.update(rules["signed"](v))
            h.update(rules["label"](label))
    return h.hexdigest()


def make_registration(workload: Path, rules: dict, temp: Path) -> dict:
    """Derive the cases from committed D3 manifests and the verified D2 archive."""
    config_root = ROOT / "configs"
    manifests = config_root / "gate_d3_manifests"
    config = read_config(config_root)
    gate = config["gate_d3"]
    d2 = verified_d2(workload, gate["d2"])
    plan = make_plan(config, manifests)
    if plan["plan_id"] != read_json(manifests / "manifest.json")["plan_id"]:
        raise ValueError("D3 workload plan differs from the checked-in manifest")
    raw_source = read_json(manifests / "input_manifest.json")["d2_raw_source"]["sha256"]
    experiments = defaultdict(dict)
    for exp in plan["members"]:
        for slot in slots(plan, config, exp):
            if slot["engine"] == "E2":
                experiments[slot["workload_id"]][exp] = slot["repetition"]
    cases, graphs, queries, streams = {}, {}, {}, {}
    with ZipFile(workload) as archive, sqlite3.connect(temp / "graphs.sqlite") as db:
        db.execute("CREATE TABLE records(kind, u, v, label, PRIMARY KEY(kind,u,v)) WITHOUT ROWID")
        for workload_id, case in sorted(plan["cases"].items()):
            if case["replay_status"] != "success" or case["source_sha256"] != raw_source:
                raise ValueError(f"Unverified D3 case: {workload_id}")
            paths = {kind: case[f"{kind}_file"] for kind in ("graph", "query")}
            for kind, path in paths.items():
                if d2["output_sha256"][path] != case[f"{kind}_sha256"]:
                    raise ValueError(f"D2 {kind} checksum differs from the D3 case")
            if paths["graph"] not in graphs:
                graphs[paths["graph"]] = graph_binding(archive, paths["graph"], rules, db)
            if paths["query"] not in queries:
                query = {"vertices": [], "edges": []}
                with archive.open(paths["query"]) as lines:
                    for kind, u, v, label in graph_rows(lines, normalize_edges=False):
                        if kind == "v":
                            query["vertices"].append({"id": u, "label": label})
                        else:
                            query["edges"].append({"u": u, "v": v, "label": label})
                queries[paths["query"]] = query
            query = queries[paths["query"]]
            if sorted(v["id"] for v in query["vertices"]) != case["coordinates"]:
                raise ValueError(f"Original query coordinates differ: {workload_id}")
            stream_id = case["stream_id"]
            if stream_id not in streams:
                raw, indices, parsed = stream_input(archive, case["source"], case["updates"])
                streams[stream_id] = (
                    sha256(raw).hexdigest(),
                    identity(indices),
                    [
                        dict(op="+" if op == b"e" else "-", u=u, v=v, label=label)
                        for op, (u, v, label) in parsed
                    ],
                )
            stream_hash, indices_hash, updates = streams[stream_id]
            if (stream_hash, indices_hash) != (case["stream_sha256"], case["indices_sha256"]):
                raise ValueError(f"D3 stream or index checksum differs: {workload_id}")
            case_id = f"nf_{case['graph'].lower()}__w{workload_id}__k{case['k']}"
            binding = rules["binding_for"](
                case_id,
                case["namespace"],
                {
                    "initial_graph": {"vertices": [], "edges": []},
                    "query": query,
                    "updates": updates,
                    "k": case["k"],
                },
            )
            # Use the original IF4G1 encoding with the same sorted records, generated once per graph.
            binding["graph_sha256"] = graphs[paths["graph"]]
            cases[workload_id] = {
                "binding": binding,
                "coordinates": case["coordinates"],
                "query_id": case["query_id"],
                "indices_sha256": indices_hash,
                "input_sha256": {
                    kind: case[f"{kind}_sha256"] for kind in ("graph", "query", "stream")
                },
                "stream_id": stream_id,
                "experiments": experiments[workload_id],
            }
    return {
        "schema": "d3-e2-netflow-registration-v1",
        "plan_id": plan["plan_id"],
        "d2_workload_sha256": gate["d2"]["workload_sha256"],
        "raw_source_sha256": raw_source,
        "semantics": gate["semantics"],
        "digest_version": gate["digest_version"],
        "resource_policy_sha256": identity(config["resource_policy"]),
        "operations": {key: "".join(u["op"] for u in value[2]) for key, value in streams.items()},
        "cases": cases,
    }


def edit(source: bytes, pairs: list[tuple[str, str]]) -> str:
    """Apply small identity hooks only to the exact pinned owner source."""
    text = source.decode()
    for old, new in pairs:
        if text.count(old) != 1:
            raise ValueError(f"Unexpected IF-4/5 source near {old!r}")
        text = text.replace(old, new)
    return text


def install_interfaces(root: Path, checker: bytes, ledger: bytes) -> None:
    """Preserve legacy paths and accept explicitly verified case identity in D3."""
    dest = root / "interfaces"
    dest.mkdir()
    (dest / "__init__.py").touch()
    (dest / "check_if4.py").write_text(
        edit(
            checker,
            [
                (
                    "def __init__(self, path):",
                    "def __init__(self, path, *, registered_case_id=None):",
                ),
                (
                    "        self.path = path\n",
                    "        self.path = path\n        self.registered_case_id = registered_case_id\n",
                ),
                (
                    "        if isinstance(cid, str) and cid and not CASE_RE.match(cid):",
                    "        if self.registered_case_id is not None and cid != self.registered_case_id:\n"
                    "            self.err(line, 'case_id differs from the registered D3 case')\n"
                    "        if self.registered_case_id is None and isinstance(cid, str) and cid and not CASE_RE.match(cid):",
                ),
            ],
        )
    )
    (dest / "ledger.py").write_text(
        edit(
            ledger,
            [
                ("def normalize_run(rec):", "def normalize_run(rec, *, registered_case=None):"),
                (
                    '    dataset, q, k = parse_case_id(rec["case_id"])\n'
                    '    derived = {"dataset": dataset, "data_group": data_group_of(dataset), "query_type": q, "k": k}',
                    "    if registered_case is None:\n"
                    '        dataset, q, k = parse_case_id(rec["case_id"])\n'
                    '        derived = {"dataset": dataset, "data_group": data_group_of(dataset), "query_type": q, "k": k}\n'
                    "    else:\n"
                    '        if rec["case_id"] != registered_case["case_id"]:\n'
                    '            raise LedgerError("case_id differs from the registered D3 case")\n'
                    '        derived = {key: registered_case[key] for key in ("dataset", "data_group", "query_type", "k")}',
                ),
                (
                    "def append_record(path, rec, known=(), plan=None):",
                    "def append_record(path, rec, known=(), plan=None, *, registered_case=None):",
                ),
                (
                    "    rec = normalize(rec)\n    path = Path(path)\n",
                    "    rec = normalize(rec) if registered_case is None else normalize_run(rec, registered_case=registered_case)\n"
                    "    path = Path(path)\n",
                ),
                ("def build_from_if4(a):", "def build_from_if4(a, *, registered_case=None):"),
                (
                    "        res = chk.Checker(str(a.if4)).run()",
                    "        case_id_pin = registered_case['case_id'] if registered_case is not None else None\n"
                    "        res = chk.Checker(str(a.if4), registered_case_id=case_id_pin).run() if case_id_pin is not None else chk.Checker(str(a.if4)).run()",
                ),
            ],
        )
    )


def zip_package(package: Path, output: Path) -> None:
    """Write stable relative names, bytes and modes for the package distribution."""
    with ZipFile(output, "x", ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(package.rglob("*")):
            if path.is_file():
                info = ZipInfo(path.relative_to(package.parent).as_posix())
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | stat.S_IMODE(path.stat().st_mode)) << 16
                archive.writestr(
                    info, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9
                )


def assemble(e2_zip: Path, if3_zip: Path, workload: Path, output: Path) -> None:
    """Build the independent E2 candidate, leaving the D3 registry unpinned."""
    if (digest(e2_zip), digest(if3_zip)) != (E2, IF3):
        raise ValueError("E2 or IF-3 handoff ZIP SHA-256 mismatch")
    e2_prefix = "RapidFlow_E2_C1_Final_Handoff/"
    if3_prefix = "BAN_GIAO_IF3/"
    root = output / "E2_package"
    with ZipFile(e2_zip) as e2, ZipFile(if3_zip) as if3, TemporaryDirectory() as tmp:
        verify_handoff(e2, e2_prefix)
        verify_handoff(if3, if3_prefix)
        release = decode(e2.read(e2_prefix + "RELEASE_IDENTITY.json"))
        build = decode(e2.read(e2_prefix + "BUILD_IDENTITY.json"))
        binary = e2.read(e2_prefix + "bin/rapidflow_apx_native")
        if sha256(binary).hexdigest() != BINARY or len(binary) != 1574904:
            raise ValueError("RF65 binary identity mismatch")
        nested = if3.read(if3_prefix + "external_reference/ban_giao_IF4_IF5.zip")
        if sha256(nested).hexdigest() != IF45:
            raise ValueError("Nested IF-4/5 handoff SHA-256 mismatch")
        with ZipFile(BytesIO(nested)) as if45:
            if if45.testzip():
                raise ValueError("Nested IF-4/5 CRC mismatch")
            original_checker = if45.read("ban_giao_IF4_IF5/if4/check_if4.py")
            original_ledger = if45.read("ban_giao_IF4_IF5/if5/ledger.py")
        folder = Path(tmp)
        provenance = folder / "if4_provenance.py"
        provenance.write_bytes(if3.read(if3_prefix + "scripts/if4_provenance.py"))
        registration = make_registration(workload, runpy.run_path(str(provenance)), folder)

    if any(
        (output / name).exists()
        for name in (
            "E2_package",
            "E2_package.zip",
            "E2_package.zip.sha256",
            "engine_manifest.json.sha256",
        )
    ):
        raise FileExistsError("Choose a new E2 package output directory")
    (root / "bin").mkdir(parents=True)
    (root / "bin/rapidflow_apx_native").write_bytes(binary)
    (root / "bin/rapidflow_apx_native").chmod(0o755)
    install_interfaces(root, original_checker, original_ledger)
    for name in ("request.py", "launcher.py", "check_report.py", "verifier.py", "README.md"):
        shutil.copyfile(D3 / "e2_package" / name, root / name)
    (root / "d3_contract").mkdir()
    (root / "d3_contract/__init__.py").touch()
    for name in ("artifacts.py", "engines.py"):
        shutil.copyfile(D3 / name, root / "d3_contract" / name)
    with (root / "netflow_registration.json").open("xb") as file:
        file.write(encode(registration) + b"\n")
    manifest = {
        "schema_version": 1,
        "engine": "E2",
        "scope": "engine-owner",
        "integration_status": "CANDIDATE_PENDING_OWNER_AND_LEAD_REVIEW",
        "source_commit": release["built_source_commit"],
        "source_tree": release["built_source_tree"],
        "build": {
            "release_id": release["release_id"],
            "freeze_status": release["freeze_status"],
            "compiler_elf_comment": "GCC: (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0",
            "flags": build["flags"],
            "platform": build["platform"],
            "dynamic_runtime_handoff": build["dependencies"],
            "elf_required_abi": ["GLIBC_2.38", "GLIBCXX_3.4.32", "OPENSSL_3.0.0"],
            "upstream_commit": release["upstream_commit"],
            "release_integration_commit": release["integration_commit"],
            "release_integration_tree": release["integration_tree"],
            "audited_algorithm_commit": AUDIT,
            "e2_handoff_sha256": E2,
        },
        "binary": "bin/rapidflow_apx_native",
        "launcher": "launcher.py",
        "if4_checker": "check_report.py",
        "if5_ledger": "interfaces/ledger.py",
        "verifier": "verifier.py",
        "requested_mode": MODE,
        "effective_modes": [MODE],
        "measurement_mode": "if4-v2-digest",
        "timing_contract": "IF4-cumulative-step",
        "native_resource_policy": "native-full-uncapped",
        "effective_limits": {
            "if4": {"step_limit": None, "ram_limit_bytes": None, "time_limit_s": None},
        },
        "workload_sha256": registration["d2_workload_sha256"],
        "configuration": release["configuration"],
        "interfaces": {
            "version": "d3-netflow-v1",
            "digest_version": release["if3_digest_version"],
            "if3_handoff_sha256": IF3,
            "if45_handoff_sha256": IF45,
            "original_if4_sha256": sha256(original_checker).hexdigest(),
            "original_if5_sha256": sha256(original_ledger).hexdigest(),
        },
        "files": {
            p.relative_to(root).as_posix(): digest(p)
            for p in sorted(root.rglob("*"))
            if p.is_file()
        },
    }
    write_json(root / "engine_manifest.json", manifest)
    archive = output / "E2_package.zip"
    zip_package(root, archive)
    for path, sidecar in (
        (archive, "E2_package.zip.sha256"),
        (root / "engine_manifest.json", "engine_manifest.json.sha256"),
    ):
        (output / sidecar).write_text(f"{digest(path)}  {path.relative_to(output).as_posix()}\n")


def main() -> None:
    """Read paths to the three original inputs and the output directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("--e2-handoff", "--if3-handoff", "--workload", "--output"):
        parser.add_argument(argument, type=Path, required=True)
    args = parser.parse_args()
    assemble(args.e2_handoff, args.if3_handoff, args.workload, args.output)


if __name__ == "__main__":
    main()
