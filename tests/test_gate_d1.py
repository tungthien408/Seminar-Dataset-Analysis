"""Gate D1 workload, availability and resume regressions."""

import argparse
import csv
import json
import os
import subprocess
import sys
import unittest
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from seminar_eda.checkpoint import sha256_file, write_json
from seminar_eda.gate_b.newsp import INIT_NAME
from seminar_eda.gate_d1.engines import exact_summary, run_case
from seminar_eda.gate_d1.report import pair_cases
from seminar_eda.gate_d1.workflow import ROOT, load_config, resume_case, run_gate
from seminar_eda.gate_d1.workload import DELETION, INSERTION, inspect_archive

VERTICES = b"v 0 0\nv 1 0\nv 2 0\nv 3 0\n"
G0 = VERTICES + b"e 0 1 0\n"
INSERTIONS = b"e 2 0 0\ne 1 2 0\ne 3 0 2\ne 2 3 1\n"
MIXED = b"e 2 0 0\ne 1 2 0\n-e 2 0 0\n-e 1 2 0\n"


def fixture_archive(base: Path, graph: bytes = G0, mixed: bytes = MIXED) -> Path:
    archive = base / "netflow.zip"
    with ZipFile(archive, "x") as output:
        for name, data in ((INIT_NAME, graph), (INSERTION, INSERTIONS), (DELETION, mixed)):
            output.writestr(f"netflow/data_graph/{name}", data)
        for label in (0, 1, 2):
            adj = f"e 0 1 {label}\ne 0 2 {label}\ne 1 2 {label}\n".encode()
            for index in (1, 2):
                output.writestr(
                    f"netflow/Nquery/cyclic/l{label}q{index}", VERTICES[:18] + adj + b"\n"
                )
        output.writestr("netflow/Nquery/staticCaseStudyQuery/legacy", "t 1 0\nv 0 0 0\n")
    return archive


class GateD1Tests(unittest.TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.config = {
            **load_config(ROOT / "configs/gate_d1.json"),
            "queries_per_label": 1,
            "bin_updates": 2,
            "deletion_queries_per_label": 1,
            "timeout_seconds": 10,
            "ram_limit_bytes": 4 * 2**30,
        }

    def inspect(self, path: Path, name: str = "work") -> tuple[dict, Path]:
        work = self.temp / name
        work.mkdir()
        return inspect_archive(path, work, self.config, 128 * 2**20, expected_updates=4), work

    def test_lock_reproducible_coverage_and_independent_replay(self) -> None:
        archive = fixture_archive(self.temp)
        digest = sha256_file(archive)
        observed, work = self.inspect(archive)
        repeated, _ = self.inspect(archive, "repeated")
        self.assertEqual(observed["queries"], repeated["queries"])
        self.assertEqual(observed["selection"]["matched_triplets"], 1)
        self.assertEqual([q["k_max"] for q in observed["queries"]], [1, 1, 1])
        self.assertEqual((work / INIT_NAME).read_bytes(), G0)
        self.assertEqual((work / INSERTION).read_bytes(), INSERTIONS)
        self.assertEqual(sha256_file(archive), digest)
        for stream in (INSERTION, DELETION):
            self.assertEqual(observed["streams"][stream]["replay"]["replay_applied"], 4)
        replay = observed["streams"][DELETION]["replay"]
        self.assertEqual(replay["state_key_count"], 2)
        self.assertEqual(
            replay["tracked_final_state_sha256"],
            sha256(b"0\t2\tabsent\n1\t2\tabsent\n").hexdigest(),
        )
        totals = [
            (r["edge_label"], r["compatible_updates"])
            for r in observed["coverage"]
            if r["stream"] == INSERTION and r["scope"] == "whole_stream"
        ]
        self.assertEqual(totals, [(0, 2), (1, 1), (2, 1)])

    def test_invalid_update_fails_only_its_stream(self) -> None:
        archive = fixture_archive(self.temp, mixed=MIXED.replace(b"-e 2 0 0", b"-e 2 0 1"))
        observed, _ = self.inspect(archive)
        self.assertEqual(observed["streams"][INSERTION]["status"], "SUCCESS")
        mixed = observed["streams"][DELETION]
        self.assertEqual(mixed["status"], "FAILED")
        self.assertEqual(mixed["replay"]["first_unapplied_line"], 3)

    def test_duplicate_g0_pair_refuses_matching(self) -> None:
        archive = fixture_archive(self.temp, graph=G0 + b"e 1 0 2\n")
        observed, _ = self.inspect(archive)
        self.assertEqual(observed["g0"]["status"], "FAILED")
        self.assertIn("duplicate", observed["g0"]["reason"])

    def test_exact_failure_and_timeout_do_not_become_zero(self) -> None:
        log = self.temp / "engine.log"
        complete = "Updates num: 4\nEdge process count: 4\nPositive update count: 0\nResult count: 0\nDone.\n"
        log.write_text(complete)
        measured = {"exit_code": 0, "timed_out": False}
        result = exact_summary(log, measured, 4, INSERTION)
        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["entered_events"], 0)
        self.assertFalse(result["has_events"])
        for text, status in (
            (complete + "Time out...\n", "TIMEOUT"),
            (complete.replace("count: 4", "count: 3"), "FAILED"),
            (complete + "Result count: 0\n", "FAILED"),
        ):
            log.write_text(text)
            result = exact_summary(log, measured, 4, INSERTION)
            self.assertEqual(result["status"], status)
            self.assertNotIn("entered_events", result)

    def test_resume_requires_matching_identity_and_verified_artifacts(self) -> None:
        prior = self.temp
        key = "Ninsertion-k0-q01"
        case = prior / "cases" / key
        case.mkdir(parents=True)
        artifact = case / "result.json"
        write_json(artifact, {"status": "SUCCESS"})
        (prior / "checkpoints").mkdir()
        identity = {"archive_sha256": "a", "config_sha256": "b"}
        checkpoint = {
            "case_id": key,
            "status": "SUCCESS",
            "run_id": prior.name,
            "identity": identity,
            "output_sha256": {str(artifact.relative_to(prior)): sha256_file(artifact)},
        }
        write_json(prior / "checkpoints" / f"{key}.json", checkpoint)
        self.assertEqual(resume_case(prior, key, identity), checkpoint)
        self.assertIsNone(resume_case(prior, key, {**identity, "config_sha256": "c"}))
        artifact.write_text("{}")
        self.assertIsNone(resume_case(prior, key, identity))

    def test_pair_only_for_completed_common_insertion_queries(self) -> None:
        base = dict(
            query_id="triangle",
            edge_label=0,
            vertices=3,
            edges=3,
            topology="sparse_cyclic",
            edge_connectivity=2,
            status="SUCCESS",
        )
        for stream, same_stream in ((INSERTION, True), (DELETION, False)):
            rows = [{**base, "stream": stream, "k": k, "entered_events": 3 * k} for k in (0, 1)]
            self.assertEqual(pair_cases(rows)[0]["paired_k1_minus_k0"], 3 if same_stream else None)
            rows[1].update(status="TIMEOUT", entered_events=None)
            self.assertIsNone(pair_cases(rows)[0]["paired_k1_minus_k0"])

    def test_fixture_workflow_exports_blockers_and_verified_zip(self) -> None:
        raw = self.temp / "raw/netflow_newsp"
        raw.mkdir(parents=True)
        archive = fixture_archive(raw)
        cfg = self.temp / "config.json"
        write_json(
            cfg, {key: value for key, value in self.config.items() if key != "ram_limit_bytes"}
        )
        args = argparse.Namespace(
            config=cfg,
            data_root=raw.parent,
            work_root=self.temp / "scratch",
            output_root=self.temp / "output",
            inspect_only=True,
            rf_source=None,
            apx_source=None,
            resume=None,
            preflight_log=None,
            expected_commit=None,
            source_archive_sha256=None,
        )

        def fixture_inspection(path, work, config, cap):
            return inspect_archive(path, work, config, cap, expected_updates=4)

        with (
            patch("seminar_eda.gate_d1.workflow.inspect_archive", fixture_inspection),
            patch(
                "seminar_eda.gate_d1.workflow.verify_input",
                return_value={"sha256": sha256_file(archive)},
            ),
            patch("builtins.print"),
        ):
            evidence = run_gate(args)
        with ZipFile(evidence) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            self.assertEqual(manifest["status"], "PARTIAL")
            self.assertEqual(manifest["stages"]["D1.1 workload inspection"]["status"], "SUCCESS")
            rows = list(
                csv.DictReader(bundle.read("exact_match_availability.csv").decode().splitlines())
            )
            self.assertEqual(len(rows), 6)
            self.assertEqual({row["status"] for row in rows}, {"BLOCKED"})
            self.assertTrue(all(row["aggregate_result_count"] == "" for row in rows))
            self.assertEqual(
                len([n for n in bundle.namelist() if n.startswith("checkpoints/")]), 12
            )
        self.assertEqual(
            evidence.with_suffix(".zip.sha256").read_text().split()[0], sha256_file(evidence)
        )

    @unittest.skipUnless(
        all(
            os.getenv(name)
            for name in ("GATE_D1_RF_BINARY", "GATE_D1_E2_BINARY", "GATE_D1_DSTAR_ORACLE")
        ),
        "Requires pinned native binaries and the independent D-R fixture oracle",
    )
    def test_native_engines_against_fixture_oracle(self) -> None:
        observed, work = self.inspect(fixture_archive(self.temp))
        query = observed["queries"][0]
        self.assertEqual(query["edge_label"], 0)
        oracle_path = Path(os.environ["GATE_D1_DSTAR_ORACLE"])
        g = self.temp / "g.json"
        q = self.temp / "q.json"
        s = self.temp / "s.json"
        write_json(g, {"vertices": {str(i): 0 for i in range(4)}, "edges": [[0, 1, 0]]})
        write_json(
            q,
            {"vertices": {str(i): 0 for i in range(3)}, "edges": [[0, 1, 0], [0, 2, 0], [1, 2, 0]]},
        )
        write_json(
            s,
            [
                {"op": op, "u": u, "v": v, "label": 0}
                for op, (u, v) in zip(
                    ("INSERT", "INSERT", "DELETE", "DELETE"), ((2, 0), (1, 2), (2, 0), (1, 2))
                )
            ],
        )
        for k, name in ((0, "GATE_D1_RF_BINARY"), (1, "GATE_D1_E2_BINARY")):
            case = self.temp / f"native-{k}"
            case.mkdir()
            result, counts = run_case(
                Path(os.environ[name]), k, query, DELETION, work, case, observed, self.config
            )
            self.assertEqual(result["status"], "SUCCESS", result)
            oracle = json.loads(
                subprocess.check_output(
                    [
                        sys.executable,
                        str(oracle_path),
                        "stream",
                        "--graph",
                        str(g),
                        "--query",
                        str(q),
                        "--stream",
                        str(s),
                        "--k",
                        str(k),
                    ]
                )
            )
            updates = oracle["updates"]
            changes = Counter(
                {
                    event: sum(len(step[event]) for step in updates)
                    for event in ("entered", "exited")
                }
            )
            self.assertEqual(changes, {"entered": 6, "exited": 6})
            self.assertEqual(result["changed_updates"], 2)
            if k == 0:
                self.assertEqual(result["aggregate_result_count"], sum(changes.values()))
            else:
                self.assertEqual(len(counts), 4)
                native = json.loads((case / "engine.json").read_text())
                for actual, expected in zip(native["steps"], updates, strict=True):
                    for event in ("entered", "exited"):
                        self.assertEqual(sorted(actual[f"{event}_tuples"]), sorted(expected[event]))
