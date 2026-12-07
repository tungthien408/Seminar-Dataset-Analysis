"""Gate D3 configuration, evidence and non-engine infrastructure checks."""

import copy
import csv
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from zipfile import BadZipFile, ZipFile

from seminar_eda.gate_b.newsp import _initial_projection, _replay
from seminar_eda.gate_d3.aggregate import aggregate
from seminar_eda.gate_d3.artifacts import (
    archive_files,
    digest,
    encode,
    identity,
    read_json,
    verify_zip,
    write_json,
)
from seminar_eda.gate_d3.engines import parse_if4, verify_if5
from seminar_eda.gate_d3.plan import make_plan, read_config, slots
from seminar_eda.gate_d3.journal import ARCHIVE_MANIFEST, Checkpoints, _pair_selection
from seminar_eda.gate_d3.runner import run_experiment
from seminar_eda.gate_d3.statistics import describe
from seminar_eda.gate_d3.supervisor import supervise
from seminar_eda.gate_d3.workloads import stream_metadata


ROOT = Path(__file__).resolve().parents[1]


class DesignTests(unittest.TestCase):
    def test_suites_ownership_and_pilot_budgets(self):
        croot = ROOT / "configs"
        derived = croot / "gate_d3_manifests"
        cfg = read_config(croot)
        m = read_json(derived / "query_suites.json")
        self.assertEqual(
            {k: len(v) for k, v in m["suites"].items()},
            {
                "MAIN60": 60,
                "APX35": 35,
                "PILOT8": 8,
                "CORE12": 12,
                "EXACT_ONLY25": 25,
                "EXTENDED": 3,
            },
        )
        self.assertTrue(set(m["suites"]["CORE12"]) < set(m["suites"]["APX35"]))
        plan = make_plan(cfg, derived)
        self.assertEqual(plan, make_plan(copy.deepcopy(cfg), derived))
        for exp, total, owned in (
            ("EXP01", 600, 600),
            ("EXP02", 700, 580),
            ("EXP04", 720, 600),
            ("EXP06", 100, 40),
            ("EXP07", 250, 250),
            ("EXP08", 720, 720),
            ("PILOT_D4", 64, 64),
        ):
            rows = slots(plan, cfg, exp)
            self.assertEqual((len(rows), sum(r["owner"] == exp for r in rows)), (total, owned))
            for row in rows:
                case = plan["cases"][row["workload_id"]]
                self.assertIn(case["k"], m["queries"][case["query_id"]]["eligible_k"])
            if exp == "EXP01":
                self.assertEqual(
                    [r["engine"] for r in rows[:6]], ["E1", "E2", "E2", "E1", "E1", "E2"]
                )
        for exp, deps in (
            ("EXP03", ["EXP02"]),
            ("EXP05", ["EXP01", "EXP04"]),
            ("EXP09", ["EXP01", "EXP02", "EXP04"]),
        ):
            self.assertEqual(slots(plan, cfg, exp), [])
            self.assertEqual(
                set(plan["members"][exp]), {w for e in deps for w in plan["members"][e]}
            )
        cfg["gate_d3"]["core_suite"] = "APX35"
        larger = make_plan(cfg, derived)
        self.assertNotEqual(larger["plan_id"], plan["plan_id"])
        self.assertEqual(
            len(set().union(*(larger["members"][e] for e in ("EXP01", "EXP02", "EXP04")))), 385
        )
        self.assertEqual(len(larger["members"]["EXP08"]), 72)

    def test_real_manifest_replay_and_stream_identity(self):
        derived = ROOT / "configs/gate_d3_manifests"
        streams = read_json(derived / "common_stream_manifest.json")
        large = [v for k, v in streams["common"].items() if k.endswith("/1000")]
        self.assertEqual(len(large), 6)
        for row in large:
            self.assertEqual(row["deletions"], row["operations"].count("-"))
            self.assertEqual(row["indices_sha256"], identity(row["original_indices"]))
            self.assertEqual(set(row["replay"]), {"XS", "S", "M", "L", "XL"})
            self.assertTrue(all(v["replay_status"] == "success" for v in row["replay"].values()))

    def test_changed_index_changes_order_identity_and_replay_fails_for_label(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "source.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr("graph", b"v 8 0\nv 4 0\ne 8 4 9\n")
                archive.writestr("updates", b"-e 8 4 3\n")
                archive.writestr("indices", b"sample_update_index,source_update_index\n1,5\n")
            with ZipFile(path) as archive:
                info, rows = stream_metadata(
                    archive,
                    {
                        "stream_file": "updates",
                        "index_file": "indices",
                        "index_sha256": "idx",
                        "sha256": "str",
                        "original_sha256": "s",
                    },
                    1,
                )
                vertices, edges, _ = _initial_projection(archive, "graph", {"s": (rows, "all")})
                self.assertEqual(
                    _replay(rows, "all", vertices, edges, False)["replay_status"], "failed"
                )
                self.assertEqual(rows[0][1][:2], (8, 4))
                self.assertNotEqual(info["indices_sha256"], identity([6]))

    def test_sample_statistics(self):
        info = describe([1, 2, 3, 4, 5], 5)
        self.assertEqual(
            (info["mean"], info["median"], info["sample_variance"], info["iqr"]), (3, 3, 2.5, 2)
        )
        self.assertIsNone(describe([10], 5)["sample_variance"])
        self.assertIsNone(describe([0, 0], 5)["cv_percent"])
        self.assertIsNone(describe([], 5)["median"])


class FixtureSession(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.kit = self.root / "kit"
        derived = self.kit / "configs/gate_d3_manifests"
        derived.mkdir(parents=True)
        os.symlink(ROOT / "src", self.kit / "src")
        self.config = read_config(ROOT / "configs")
        self.config["resource_policy"].update(
            memory_bytes=192 * 2**20,
            host_reserve_bytes=0,
            disk_reserve_bytes=0,
            sample_seconds=0.015,
            minimum_launch_seconds=0,
            safe_stop_seconds=5,
            checkpoint_seconds=4,
        )
        self.roots = {}
        self.manifests = derived
        self.source()
        self.package("E1")
        self.package("E2")

    def source(self):
        g, q = b"v 7 0\nv 9 0\n", b"v 0 0\nv 1 0\ne 0 1 2\n"
        stream = b"e 9 7 2\n-e 7 9 2\n"
        self.config["gate_d3"]["d2"]["run_id"] = "fixture"
        archive = self.root / "workload.zip"
        files = {
            "g": g,
            "q": q,
            "s": stream,
            "i": b"sample_update_index,source_update_index\n1,2\n2,8\n",
        }
        import hashlib

        def sha(raw):
            return hashlib.sha256(raw).hexdigest()

        registry = {name: sha(raw) for name, raw in files.items()}
        with ZipFile(archive, "w") as zipfile:
            for path, body in files.items():
                zipfile.writestr(path, body)
            zipfile.writestr(
                "workload_archive_manifest.json",
                encode(
                    {
                        "run_id": "fixture",
                        "bundle": "workload",
                        "structural_status": "PASS",
                        "output_sha256": registry,
                    }
                ),
            )
        self.config["gate_d3"]["d2"]["workload_sha256"] = digest(archive)
        self.workload = archive
        case = {
            "workload_id": "fixture-workload",
            "graph": "XS",
            "query_id": "q0",
            "k": 0,
            "namespace": "fixture:netflow",
            "semantics": "D-R-1.0",
            "source_sha256": "sample",
            "coordinates": [0, 1],
            "graph_sha256": registry["g"],
            "query_sha256": registry["q"],
            "stream_sha256": registry["s"],
            "graph_file": "g",
            "query_file": "q",
            "indices_sha256": identity([2, 8]),
            "replay_status": "success",
            "updates": 2,
            "stream": "Ninsertion",
            "stream_id": "Ninsertion/2",
            "stream_type": "COMMON_STREAM",
            "insertions": 1,
            "deletions": 1,
            "insertion_share": 0.5,
            "deletion_share": 0.5,
            "edge_labels_by_operation": {"insert": {"2": 1}, "delete": {"2": 1}},
            "source": {"stream_file": "s", "index_file": "i"},
        }
        self.case = case
        write_json(self.manifests / "input_manifest.json", {"graphs": {"XS": {"vertices": 2}}})
        write_json(self.manifests / "query_suites.json", {"queries": {"q0": {"vertices": 2}}})
        write_json(
            self.manifests / "common_stream_manifest.json",
            {"native": {}, "common": {"Ninsertion/2": {"operations": ["+", "-"]}}},
        )

    def package(self, engine, **extra):
        root = self.root / engine
        root.mkdir(exist_ok=True)
        self.roots[engine] = root
        shutil.copyfile(ROOT / "tests/fixtures/d3_engine.py", root / "engine.py")
        for stage, mode in (("launch.py", "run"), ("verify.py", "verify")):
            (root / stage).write_text(
                "import runpy, sys\nfrom pathlib import Path\n"
                f"sys.argv.insert(1, {mode!r})\n"
                "runpy.run_path(Path(__file__).with_name('engine.py'), run_name='__main__')\n"
            )
        body = {
            "schema_version": 1,
            "engine": engine,
            "scope": "fixture",
            "source_commit": "a" * 40,
            "source_tree": "b" * 40,
            "build": {"compiler": "fixture"},
            "binary": "engine.py",
            "launcher": "launch.py",
            "verifier": "verify.py",
            "measurement_mode": "if4-v2-digest",
            "timing_contract": "IF4-cumulative-step",
            "requested_mode": engine.lower(),
            "effective_modes": [engine.lower()],
            "effective_limits": {"if4": {"step_limit": None}},
            "files": {
                name: digest(root / name) for name in ("launch.py", "verify.py", "engine.py")
            },
            **extra,
        }
        write_json(root / "engine_manifest.json", body)
        registry = self.config["engine_registry"]["engines"][engine]
        registry["package_manifest_sha256"] = digest(root / "engine_manifest.json")

    def plan(self):
        exp = "PILOT_D4"
        key = self.case["workload_id"]
        definition = {
            "cases": {key: self.case},
            "members": {exp: [key]},
            "ownership": {key: exp},
            "config_sha256": identity(self.config),
            "input_sha256": identity(read_json(self.manifests / "input_manifest.json")),
            "queries_sha256": identity(read_json(self.manifests / "query_suites.json")),
            "streams_sha256": identity(read_json(self.manifests / "common_stream_manifest.json")),
        }
        return {**definition, "plan_id": identity(definition)}

    def run_pilot(self, **options):
        return run_experiment(
            self.kit,
            self.config,
            self.plan(),
            "PILOT_D4",
            "PILOT",
            self.workload,
            self.roots,
            self.root / "output",
            fixtures=True,
            **options,
        )

    def test_completed_fixture_and_aggregate(self):
        result = self.run_pilot()
        self.assertEqual(result["statuses"], {"SUCCESS": 2}, result)
        self.assertEqual(set(result["archives"]), {"evidence_final"})
        archive = Path(result["archives"]["evidence_final"]["path"])
        summary = aggregate([archive, archive], self.root / "analysis", figures=False)
        cohort = next(iter(summary["cohorts"].values()))
        self.assertEqual(
            (cohort["unique_selected_executions"], cohort["attempts"], cohort["matched_pairs"]),
            (2, 2, 1),
        )
        resumed = self.run_pilot(resume=archive)
        self.assertEqual(resumed["statuses"], {"SUCCESS": 2})
        other = Path(resumed["archives"]["evidence_final"]["path"])
        self.assertNotEqual(archive, other)
        combined = aggregate([archive, other], self.root / "merged", figures=False)
        self.assertEqual(next(iter(combined["cohorts"].values()))["duplicate_copied_records"], 2)
        with (self.root / "merged/correctness.csv").open() as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(rows[0]["verdict"], "FULL_RUN_PARITY")
        self.config["resource_policy"]["memory_bytes"] += 1
        changed = self.run_pilot(resume=archive)
        self.assertEqual(changed["status"], "BLOCKED")
        self.assertTrue(any("Resume identity mismatch" in b for b in changed["admission_blockers"]))

    def test_mismatched_digest_is_not_speedup(self):
        self.package("E2", corrupt_digest=True)
        result = self.run_pilot()
        archive = Path(result["archives"]["evidence_final"]["path"])
        report = aggregate([archive], self.root / "analysis", figures=False)
        self.assertEqual(next(iter(report["cohorts"].values()))["matched_pairs"], 0)

    def test_single_engine_pilot_scope_and_resume(self):
        both_roots = dict(self.roots)
        self.roots.pop("E1")
        result = self.run_pilot(engine="E2")
        self.assertEqual(result["scope"], "SINGLE_ENGINE_DIAGNOSTIC")
        self.assertEqual(result["statuses"], {"SUCCESS": 1})
        self.assertEqual(result["pending"], 0)
        archive = Path(result["archives"]["evidence_final"]["path"])
        with ZipFile(archive) as bundle:
            evidence = json.loads(bundle.read(ARCHIVE_MANIFEST))
            self.assertEqual(evidence["kind"], "D3_SINGLE_ENGINE_PILOT")
            row = json.loads(bundle.read("run_ledger.jsonl"))
            self.assertEqual(
                (row["engine"], row["order_in_pair"], row["correctness"]), ("E2", 2, "UNCOMPARED")
            )
        resumed = self.run_pilot(engine="E2", resume=archive)
        self.assertEqual(resumed["statuses"], {"SUCCESS": 1})
        self.roots = both_roots
        blocked = self.run_pilot(resume=archive)
        self.assertEqual(blocked["status"], "BLOCKED")
        with self.assertRaisesRegex(ValueError, "Single-engine pilot evidence"):
            aggregate([archive], self.root / "single-analysis", figures=False)

    def test_official_single_engine_is_blocked(self):
        result = run_experiment(
            self.kit,
            self.config,
            self.plan(),
            "PILOT_D4",
            "OFFICIAL",
            self.workload,
            self.roots,
            self.root / "output",
            fixtures=True,
            engine="E1",
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("Single-engine" in reason for reason in result["admission_blockers"]))

    def test_active_deadline_snapshot_and_resume(self):
        self.config["resource_policy"].update(checkpoint_seconds=0.65, safe_stop_seconds=1.35)
        self.package("E2", hang_on_attempt=1)
        result = self.run_pilot()
        self.assertEqual(set(result["archives"]), {"checkpoint_11h", "checkpoint_latest"}, result)
        self.assertEqual(result["pending"], 2)
        mid = Path(result["archives"]["checkpoint_11h"]["path"])
        mid_hash = digest(mid)
        with ZipFile(mid) as archive:
            progress = json.loads(archive.read("progress.json"))
            self.assertEqual(progress["in_flight"]["engine"], "E2")
            self.assertFalse(any(".active" in name for name in archive.namelist()))
            self.assertEqual(archive.read("run_ledger.jsonl").count(b"\n"), 1)
        latest = Path(result["archives"]["checkpoint_latest"]["path"])
        with ZipFile(latest) as archive:
            self.assertIn(b"SESSION_INTERRUPTED", archive.read("run_ledger.jsonl"))
        resumed = self.run_pilot(resume=latest)
        self.assertEqual(resumed["statuses"], {"SUCCESS": 2}, resumed)
        self.assertEqual(digest(mid), mid_hash)
        from_mid = self.run_pilot(resume=mid)
        self.assertEqual(from_mid["statuses"], {"SUCCESS": 2}, from_mid)
        mid_final = Path(from_mid["archives"]["evidence_final"]["path"])
        report = aggregate([latest, mid_final], self.root / "mid-analysis", figures=False)
        self.assertEqual(next(iter(report["cohorts"].values()))["matched_pairs"], 1)

    def test_resume_keeps_session_errors_in_history(self):
        errors = {}
        checkpoint = None
        for message in ("could not stage inputs", "staging disk unavailable"):
            with patch("seminar_eda.gate_d3.runner._prepare", side_effect=OSError(message)):
                failed = self.run_pilot(resume=checkpoint)
            self.assertEqual(failed["status"], "PARTIAL")
            self.assertEqual(failed["session_error"]["message"], message)
            errors[failed["session_id"]] = failed["session_error"]
            checkpoint = Path(failed["archives"]["checkpoint_latest"]["path"])

        resumed = self.run_pilot(resume=checkpoint)
        self.assertEqual(resumed["statuses"], {"SUCCESS": 2})
        self.assertEqual((resumed["status"], resumed["pending"]), ("COMPLETE", 0))
        self.assertIsNone(resumed["session_error"])
        evidence = Path(resumed["archives"]["evidence_final"]["path"])
        verify_zip(evidence, ARCHIVE_MANIFEST, "files")
        with ZipFile(evidence) as bundle:
            for session_id, error in errors.items():
                self.assertEqual(
                    json.loads(bundle.read(f"session_errors/{session_id}.json")), error
                )

    def test_if4_if5_and_input_bindings(self):
        result = self.run_pilot()
        run = Path(result["run_path"])
        folder = next((run / "attempts").iterdir())
        request = read_json(folder / "request.json")
        p = next(folder.glob("*.run.jsonl"))
        _, summary = parse_if4(
            p, request["run_id"], request["case_id"], request["engine"], ["+", "-"]
        )
        package = read_json(self.roots[request["engine"]] / "engine_manifest.json")
        package["binary_sha256"] = package["files"][package["binary"]]
        verify_if5(folder / "if5_run.jsonl", summary, p, request, package)
        with self.assertRaises(ValueError):
            parse_if4(p, request["run_id"], request["case_id"], request["engine"], ["-", "+"])
        with self.assertRaises(ValueError):
            verify_if5(folder / "if5_run.jsonl", summary, p, dict(request, repetition=3), package)
        served = read_json(folder / "observation.json")
        self.assertEqual(served["input_sha256"], request["input_sha256"])
        p.write_bytes(p.read_bytes().splitlines(keepends=True)[0])
        with self.assertRaises((KeyError, ValueError)):
            parse_if4(p, request["run_id"], request["case_id"], request["engine"], ["+", "-"])

    def test_analysis_exports_from_evidence_and_marks_missing_dependencies(self):
        self.config["experiments"]["experiments"]["EXP05"]["prefixes"] = [1, 2]
        write_json(
            self.manifests / "query_suites.json",
            {
                "queries": {
                    "q0": {
                        "vertices": 2,
                        "edges": 1,
                        "density": 1,
                        "topology": "dense",
                        "edge_labels": {"2": 1},
                        "edge_connectivity": 1,
                        "symmetry": None,
                    }
                }
            },
        )
        plan = self.plan()
        for exp in ("EXP01", "EXP02", "EXP04", "EXP03", "EXP05", "EXP09"):
            plan["members"][exp] = [self.case["workload_id"]]
        plan["plan_id"] = identity({k: v for k, v in plan.items() if k != "plan_id"})
        with patch.object(self, "plan", return_value=plan):
            result = self.run_pilot()
        archive = Path(result["archives"]["evidence_final"]["path"])
        for exp in ("EXP03", "EXP05", "EXP09"):
            out = self.root / exp
            report = aggregate([archive], out, experiment=exp, figures=False)
            cohort = next(iter(report["cohorts"].values()))
            self.assertEqual(cohort["analysis"][exp]["status"], "ANALYSIS_PENDING")
            self.assertEqual(cohort["matched_pairs"], 1)
        with (self.root / "EXP05/EXP05_prefix_timing.csv").open() as file:
            self.assertEqual(
                {int(row["cumulative_processing_ns"]) for row in csv.DictReader(file)}, {10, 21}
            )
        with (self.root / "EXP03/EXP03_query_complexity.csv").open() as file:
            self.assertEqual({row["k"] for row in csv.DictReader(file)}, {"0"})
        with (self.root / "EXP09/EXP09_performance.csv").open() as file:
            self.assertTrue(all(row["sample_variance"] == "" for row in csv.DictReader(file)))

    def test_fixture_scope_rejected_by_real_path(self):
        result = run_experiment(
            self.kit,
            self.config,
            self.plan(),
            "PILOT_D4",
            "PILOT",
            self.workload,
            self.roots,
            self.root / "output",
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("E1 package identity is incomplete", result["admission_blockers"])


class StorageAndResourceTests(unittest.TestCase):
    def test_memory_threshold_is_sampled(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            policy = read_config(ROOT / "configs")["resource_policy"]
            policy.update(
                memory_bytes=1_000_000,
                sample_seconds=0.015,
                process_stop_grace_seconds=0.1,
                disk_reserve_bytes=0,
            )
            output = supervise(
                [sys.executable, "-c", "import time; a=bytearray(8000000); time.sleep(5)"],
                root,
                root / "log",
                policy,
                time.monotonic() + 2,
                lambda: None,
            )
            self.assertEqual(output["status"], "RESOURCE_LIMIT")
            self.assertGreater(output["sampled_peak_tree_rss_bytes"], policy["memory_bytes"])

    def test_deadline_snapshot_then_final_failure_preserves_checkpoint(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            run = root / "run"
            run.mkdir()
            (run / "progress.json").write_text("{}")
            (run / "run_ledger.jsonl").touch()
            policy = dict(checkpoint_seconds=1, disk_reserve_bytes=0)
            c = Checkpoints(
                run,
                root,
                time.monotonic() - 10,
                policy,
                {"experiment": "EXP01", "session_id": "deadlinetest"},
            )
            c.tick()
            initial = Path(c.mid.result()["path"])
            prev = digest(initial)
            with patch(
                "seminar_eda.gate_d3.journal.archive_files", side_effect=OSError("disk fixture")
            ):
                c.finish(0)
            self.assertTrue(c.errors.get("evidence_final"))
            self.assertEqual(prev, digest(initial))

    def test_immutable_and_corrupt_archives(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            result = root / "raw.json"
            result.write_text("{}")
            target = root / "sealed.zip"
            before = archive_files(target, root, [result], {"kind": "fixture"})
            with self.assertRaises(FileExistsError):
                archive_files(target, root, [result], {"kind": "fixture"})
            self.assertEqual(digest(target), before)
            verify_zip(target, ARCHIVE_MANIFEST, "files")
            target.write_bytes(target.read_bytes()[:-20])
            with self.assertRaises(BadZipFile):
                verify_zip(target, ARCHIVE_MANIFEST, "files")

    def test_pair_selection_does_not_mix_sessions(self):
        rows = [
            {
                "workload_id": "W",
                "repetition": 1,
                "status": "SUCCESS",
                "engine": "E1",
                "session_id": "old",
                "slot_id": "s1",
            },
            {
                "workload_id": "W",
                "repetition": 1,
                "status": "SUCCESS",
                "engine": "E2",
                "session_id": "new",
                "slot_id": "s2",
            },
        ]
        self.assertEqual(_pair_selection(rows, rows), {})
        self.assertEqual(set(_pair_selection(rows, rows, partial=True)), {"s2"})


if __name__ == "__main__":
    unittest.main()
