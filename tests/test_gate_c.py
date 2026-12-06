"""Gate C regression, science invariants, persistence and tiny end-to-end checks."""

import gzip
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from seminar_eda.config import SessionPaths, parse_registry
from seminar_eda.fixture_graph import FixtureGraph, replay, uniform_induced
from seminar_eda.gate_b.newsp import query_records
from seminar_eda.gate_c.graph import GraphScan
from seminar_eda.gate_c.netflow import stream_profile
from seminar_eda.gate_c.pilot import prefix_bytes
from seminar_eda.gate_c.queries import query_profile
from seminar_eda.gate_c.snb import updates
from seminar_eda.gate_c.suitability import SNAP, weighted_scores
from seminar_eda.gate_c.workflow import (
    ROOT,
    checksums,
    json_data,
    load_config,
    resume_checkpoint,
    run_gate,
    verify_input,
)


class AnalysisTests(TestCase):
    def test_query_trailing_blank_and_original_error_line(self) -> None:
        raw = b"v 0 0\nv 1 0\ne 0 1 2\n \t\n\n"
        parsed, trailing = query_records(BytesIO(raw))
        item = query_profile(parsed, trailing, 20)
        self.assertEqual((item["lines"], item["trailing_blank_lines"]), (5, 2))
        self.assertTrue(item["valid_simple"])
        parsed, trailing = query_records(BytesIO(b"v 0 0\n\ne 0 1 bad\n\n"))
        self.assertEqual(query_profile(parsed, trailing, 20)["invalid_syntax_lines"], [2, 3])

    def test_degrees_labels_and_direction(self) -> None:
        for directed in (True, False):
            graph = GraphScan(directed, 10, 10)
            for i, label in enumerate((0, 0, 9, 9)):
                graph.vertex(i * 10, label)
            for edge in ((0, 10, 1), (10, 0, 3), (10, 10, 3), (10, 20, 1)):
                graph.edge(*edge)
            values = graph.profile(has_vertex_records=True)
            self.assertEqual(values["isolates"], 1)
            self.assertEqual(values["self_loop_records"], 1)
            self.assertEqual(values["vertex_label_records"], {0: 2, 9: 2})
            self.assertEqual(values["edge_label_records"], {1: 2, 3: 2})
            self.assertEqual(values["unique_endpoint_pairs"], 4 if directed else 3)
            self.assertAlmostEqual(
                values["density_unique_nonloop_pairs"], 0.25 if directed else 1 / 3
            )
            if directed:
                self.assertEqual(values["degree"]["in"]["histogram"], {0: 1, 1: 2, 2: 1})
                self.assertEqual(values["degree"]["out"]["histogram"], {0: 2, 1: 1, 3: 1})
            else:
                self.assertEqual(
                    values["degree"]["incidence"]["histogram"], {0: 1, 1: 1, 2: 1, 5: 1}
                )
                self.assertEqual(values["degree"]["incidence"]["percentiles"]["P99"], 5)

    def test_query_classification_and_edge_cut(self) -> None:
        vertices = [(b"v", (v, 0)) for v in range(4)]

        def links(pairs: list) -> list:
            return [(b"e", (*pair, 0)) for pair in pairs]

        cases = [
            ([(0, 1), (1, 2), (2, 3)], "tree", 1),
            ([(0, 1), (1, 2), (2, 3), (0, 3)], "sparse_cyclic", 2),
            ([(0, 1)], "disconnected", None),
        ]
        for pairs, label, cut in cases:
            with self.subTest(label=label):
                result = query_profile(vertices + links(pairs), 0, 20)
                self.assertEqual((result["topology"], result["edge_connectivity"]), (label, cut))
        complete = [(b"v", (u, 0)) for u in range(5)]
        result = query_profile(
            complete + links([(u, v) for u in range(5) for v in range(u + 1, 5)]), 0, 20
        )
        self.assertEqual((result["topology"], result["edge_connectivity"]), ("dense_cyclic", 4))
        self.assertEqual(result["theoretical_edge_deletion_subsets_k2"], 56)

    def test_replay_same_initial_state_and_invalid_step(self) -> None:
        state = {0: 0, 1: 0, 2: 1}
        initial = {(0, 1): 4}
        counts = {"edge_records": 1}
        degrees = {0: 1, 1: 1, 2: 0}
        deletion = [(b"-e", (0, 1, 4)), (b"e", (0, 2, 8))]
        result = stream_profile(deletion, "complete_file", state, initial, counts, degrees)
        self.assertEqual(result["replay_applied"], 2)
        self.assertEqual(result["edge_count_trajectory"][-1]["edge_records_after"], 1)
        expected = sha256(b"0\t1\tabsent\n0\t2\t8\n").hexdigest()
        self.assertEqual(result["tracked_final_state_sha256"], expected)
        invalid = stream_profile(
            [(b"e", (1, 0, 4))], "complete_file", state, initial, counts, degrees
        )
        self.assertEqual(invalid["first_unapplied_line"], 1)
        self.assertEqual(initial, {(0, 1): 4})

    def test_snb_payload_clock_and_schema(self) -> None:
        data = b"10|4|2|11|12|10\n9|3|7|12|9|ip|browser||0|5|9|-1|42|\n11|0|8|2|9|100\n"
        result = updates(BytesIO(data), "forum")
        self.assertEqual(result["valid_schema_rows"], 2)
        self.assertEqual(result["wire_event_order_descents"], 1)
        self.assertEqual(result["issues"], {"payload_event_time_mismatch": 1})
        self.assertEqual(result["operation_counts"]["AddPostLike"], 1)
        self.assertEqual(result["dependency_zero_records"], 1)
        self.assertEqual(
            updates(BytesIO(b"12|0|3|1|2|12\n"), "person")["issues"], {"opcode_or_partition": 1}
        )

    def test_prefix_and_induced_stream_consistency(self) -> None:
        initial = FixtureGraph(False, ((1, "p"), (2, "p"), (3, "p")), ((1, 2, "x"),))
        sampled = uniform_induced(initial, 2, 1)
        self.assertEqual(sampled, uniform_induced(initial, 2, 1))
        retained = set(dict(sampled.vertices))
        stream = (("delete", 1, 2, "x"), ("insert", 3, 1, "y"), ("insert", 1, 2, "x"))
        filtered = tuple(item for item in stream if {item[1], item[2]} <= retained)
        self.assertEqual(replay(sampled, filtered), uniform_induced(replay(initial, stream), 2, 1))
        raw = b"-e 1 2 0\r\ne 3 1 1\ne 1 2 0\n"
        self.assertEqual(prefix_bytes(BytesIO(raw), 2), b"-e 1 2 0\r\ne 3 1 1\n")


class EvidenceTests(TestCase):
    def test_weighted_score_keeps_unknown(self) -> None:
        rubric = {"a": {"weight": 75}, "b": {"weight": 25}}
        self.assertEqual(
            weighted_scores({"a": {"score": 4}, "b": {"score": None}}, rubric),
            {"weighted_score": None, "lower": 60, "upper": 85, "evaluated_weight_pct": 75},
        )
        self.assertEqual(
            weighted_scores({"a": {"score": 4}, "b": {"score": 0}}, rubric)["weighted_score"], 60
        )

    def test_checksum_and_checkpoint_invalidation(self) -> None:
        with TemporaryDirectory() as directory:
            old = Path(directory) / "previous-run"
            old.mkdir()
            marker = old / "checkpoints"
            marker.mkdir()
            artifact = old / "stage.json"
            artifact.write_text("ok")
            identity = {"source": "a", "config": "b", "input": "c", "lock": "d"}
            (marker / "a.C2.json").write_text(
                json.dumps(
                    {
                        "status": "SUCCESS",
                        "task": "a.C2",
                        "run_id": old.name,
                        "identity": identity,
                        "output_sha256": {"stage.json": checksums(old)["stage.json"]},
                    }
                )
            )
            self.assertIsNotNone(resume_checkpoint(old, "a.C2", identity))
            for key in identity:
                self.assertIsNone(resume_checkpoint(old, "a.C2", {**identity, key: "new"}))
            artifact.write_text("!!")
            self.assertIsNone(resume_checkpoint(old, "a.C2", identity))
            with self.assertRaisesRegex(ValueError, "checksum"):
                verify_input(artifact, {"sha256": sha256(b"ok").hexdigest(), "compressed_bytes": 2})

    def test_master_structure(self) -> None:
        notebook = json_data(ROOT / "notebooks/Gate_C_Master.ipynb")
        cells = {cell["id"]: cell for cell in notebook["cells"]}
        self.assertLess(list(cells).index("configuration"), list(cells).index("source"))
        self.assertIn("Run all", "".join(cells["intro"]["source"]))
        for cell in cells.values():
            if cell["cell_type"] == "code":
                self.assertIsNone(cell["execution_count"])
                self.assertFalse(cell["outputs"])
                compile("".join(cell["source"]), cell["id"], "exec")

    def test_small_end_to_end_partial_and_resume(self) -> None:
        with TemporaryDirectory() as directory:
            base = Path(directory)
            raw = base / "raw" / SNAP
            raw.mkdir(parents=True)
            path = raw / "com-lj.ungraph.txt.gz"
            path.write_bytes(gzip.compress(b"# Nodes: 3 Edges: 2\n10\t20\n20\t30\n"))
            original_hash = sha256(path.read_bytes()).hexdigest()
            registry = parse_registry((ROOT / "configs/datasets.json").read_bytes())
            specs = next(r for r in registry if r["id"] == SNAP)["files"]
            specs[0].update(compressed_bytes=path.stat().st_size, sha256=original_hash)
            config = load_config(ROOT / "configs/gate_c.json")
            config.update(timeout_seconds=45, ram_limit_mib=1024)
            paths = SessionPaths(raw.parent, base / "work", base / "output")
            with patch("seminar_eda.gate_c.workflow.parse_registry", return_value=registry):
                first = run_gate(paths, config)
                second = run_gate(paths, config, resume=first)
            before = json_data(first / "manifest.json")
            self.assertEqual(before["status"], "PARTIAL")
            self.assertEqual(before["stages"][f"{SNAP}.C2"]["status"], "SUCCESS")
            self.assertEqual(before["stages"]["netflow_newsp.C2"]["status"], "BLOCKED")
            self.assertEqual(before["stages"]["all.C6"]["status"], "SUCCESS")
            resumed = json_data(second / f"checkpoints/{SNAP}.C2.json")
            self.assertEqual(resumed["reused_from_run"], first.name)
            with ZipFile(second / "gate_c_evidence.zip") as bundle:
                self.assertIsNone(bundle.testzip())
                self.assertIn("DATASET_SUITABILITY_REPORT.html", bundle.namelist())
                self.assertNotIn(path.name, bundle.namelist())
                self.assertIn(b"PARTIAL", bundle.read("manifest.json"))
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), original_hash)
