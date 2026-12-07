"""Gate D2 fixture checks and integration without production data."""

import csv
import json
import os
import sys
import unittest
from itertools import combinations, permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

from seminar_eda.checkpoint import sha256_file, write_json
from seminar_eda.gate_c.queries import edge_connectivity
from seminar_eda.gate_d1.engines import run_measured
from seminar_eda.gate_d2 import checkpoints, graphs, pilot, queries, stages, streams

GRAPH = b"v 0 1\nv 1 1\nv 2 2\nv 3 1\nv 4 1\nv 5 1\ne 1 0 3\ne 1 2 4\ne 3 4 3\n"
STREAM = b"e 0 2 4\n-e 0 1 3\ne 0 5 2\ne 1 3 0\n"


class GateD2Test(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="d2-fixture-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        graph = self.root / "raw.graph"
        graph.write_bytes(GRAPH)
        with graph.open("rb") as stream:
            self.labels, self.edges = graphs.read_graph(stream)
        graphs.build_index(self.root, self.labels, self.edges)

    def test_methods_are_nested_and_seeded(self):
        pairs = [(0, 2), (3, 5)]
        for method in graphs.METHODS:
            with self.subTest(method=method):
                small = graphs.sample_order(self.root, method, 42, 3, pairs)
                big = graphs.sample_order(self.root, method, 42, 6, pairs)
                np.testing.assert_array_equal(small, big[:3])
                np.testing.assert_array_equal(
                    big, graphs.sample_order(self.root, method, 42, 6, pairs)
                )
                self.assertEqual(set(big.tolist()), set(range(6)))
        first = graphs.sample_order(self.root, "uniform", 42, 6, [])
        other = graphs.sample_order(self.root, "uniform", 43, 6, [])
        self.assertNotEqual(first.tolist(), other.tolist())

    def test_induced_file_and_isolate_use_original_identity(self):
        selected = np.array([0, 1, 3, 5])
        mask = graphs.membership(6, selected)
        sample = graphs.induced(self.edges, mask)
        self.assertEqual(sample.tolist(), [[1, 0, 3]])
        path = self.root / "sample.graph"
        graphs.write_graph(path, selected, self.labels, sample)
        self.assertEqual(path.read_bytes(), b"v 0 1\nv 1 1\nv 3 1\nv 5 1\ne 1 0 3\n")
        graphs.validate_graph(path, selected, self.labels, sample)
        stats = graphs.profile(self.labels, selected, sample, np.array([1]))
        self.assertEqual(
            (stats["isolates"], stats["components"], stats["largest_component"]), (2, 3, 2)
        )
        self.assertEqual(stages.total_variation({0: 2, 1: 2}, {"0": 2, "1": 2}), 0)
        path.write_bytes(path.read_bytes() + b"e 3 5 0\n")
        with self.assertRaises(ValueError):
            graphs.validate_graph(path, selected, self.labels, sample)

    def test_invalid_raw_graph(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            graphs.build_index(
                self.root, self.labels, np.array([[0, 1, 1], [1, 0, 2]], dtype=np.uint32)
            )
        graph = self.root / "loop.graph"
        graph.write_bytes(b"v 0 1\ne 0 0 0\n")
        with graph.open("rb") as stream, self.assertRaisesRegex(ValueError, "loop"):
            graphs.read_graph(stream)

    def test_update_indices_and_final_projection(self):
        rows, errors = streams.parse_updates(STREAM)
        self.assertEqual(errors, [])
        initial = streams.initial_pairs(self.root, rows)
        full, errors = streams.replay(initial, rows, np.ones(6, dtype=bool))
        self.assertEqual(errors, [])
        self.assertEqual(full, {(0, 2): 4, (0, 5): 2, (1, 3): 0})
        mask = graphs.membership(6, np.array([0, 1, 3]))
        retained = streams.select_updates(rows, mask)
        self.assertEqual([row.index for row in retained], [2, 4])
        path, index = self.root / "sample-stream", self.root / "indices.csv"
        streams.write_stream(path, index, retained)
        with index.open(newline="") as file:
            self.assertEqual(list(csv.reader(file))[1:], [["1", "2"], ["2", "4"]])
        final, errors = streams.validate_stream(path, index, retained, initial, full, mask)
        self.assertEqual((final, errors), ({(1, 3): 0}, []))
        index.write_text("sample_update_index,source_update_index\n1,1\n2,4\n")
        with self.assertRaisesRegex(ValueError, "mapping mismatch"):
            streams.validate_stream(path, index, retained, initial, full, mask)

    def test_replay_lists_errors_without_substituting_zero(self):
        rows, errors = streams.parse_updates(
            b"v 7 0\ne 0 0 0\ne 0 9 1\n-e 0 3 0\n-e 0 1 0\ne 0 1 3\n"
        )
        self.assertEqual([entry["source_index"] for entry in errors], [1])
        final, errors = streams.replay({(0, 1): 3}, rows, np.ones(6, dtype=bool))
        self.assertEqual([e["source_index"] for e in errors], [2, 3, 4, 5, 6])
        self.assertEqual(final, {(0, 1): 3})

    def test_query_stratification_labeled_identity_and_min_cut(self):
        variants = {"tri0": (3, 0), "tri0-copy": (3, 0), "tri1": (3, 1), "k4": (4, 2)}
        archive_path = self.root / "queries.zip"
        paths = []
        with ZipFile(archive_path, "w") as archive:
            for name, (n, label) in variants.items():
                path = f"netflow/Nquery/standard/{name}"
                paths.append(path)
                text = "".join(f"v {i} 1\n" for i in range(n))
                text += "".join(f"e {u} {v} {label}\n" for u, v in combinations(range(n), 2))
                archive.writestr(path, text)
        with ZipFile(archive_path) as archive:
            profiles, main, pilot_suite = queries.select_queries(
                archive, paths, 42, 3, 2, {1}, {0, 1, 2}
            )
            self.assertEqual({row["label_group"] for row in main}, {"0", "1", "2"})
            self.assertEqual(sum(row["status"] == "LABELED_ISOMORPH" for row in profiles), 1)
            self.assertTrue({q["query_id"] for q in pilot_suite} <= {q["query_id"] for q in main})
            exported = queries.write_queries(self.root, archive, main, pilot_suite)
            for q in main:
                self.assertEqual(
                    sha256_file(self.root / exported[q["query_id"]]["main"]), q["member_sha256"]
                )
        self.assertEqual(
            edge_connectivity(
                dict.fromkeys(range(4)), dict.fromkeys([(0, 1), (1, 2), (2, 0), (2, 3)])
            ),
            1,
        )
        levels = {
            row["k"]: row["eligible"]
            for row in queries.query_budgets([next(q for q in main if q["vertices"] == 4)])
        }
        self.assertEqual(levels, {0: True, 1: True, 2: True, 3: False})
        a = ({0: 1, 1: 2}, {(0, 1): 3})
        self.assertTrue(queries.isomorphic(a, ({9: 1, 7: 2}, {(7, 9): 3})))
        self.assertFalse(queries.isomorphic(a, ({9: 1, 7: 2}, {(7, 9): 4})))

    def test_newsp_zip_to_nested_workload_fixture(self):
        raw = self.root / "netflow.zip"
        graph = b"".join(f"v {i} 0\n".encode() for i in range(145)) + b"e 1 0 0\n"
        inserted = b"".join(
            f"e {u} {v} 0\n".encode() for u, v in list(combinations(range(145), 2))[1:10001]
        )
        mixed = b"e 2 0 0\n-e 0 2 0\n" * 5_000
        with ZipFile(raw, "w") as archive:
            archive.writestr("netflow/data_graph/Ndata.graph", graph)
            for name in stages.NAMES:
                archive.writestr(
                    f"netflow/data_graph/{name}", inserted if name == "Ninsertion.graph" else mixed
                )
            archive.writestr(
                "netflow/Nquery/standard/triangle",
                b"v 0 0\nv 1 0\nv 2 0\ne 0 1 0\ne 0 2 0\ne 1 2 0\n",
            )
        cache = self.root / "cache"
        cache.mkdir()
        full = stages.prepare(raw, cache, {"max_expanded_bytes": 2**20, "member_sha256": {}})
        self.assertTrue(all(s["status"] == "PASS" for s in full["streams"].values()))
        config = {
            "seed": 42,
            "sizes": {"xs": 3, "s": 9},
            "screen_sizes": ["xs", "s"],
            "min_updates": 1,
            "main_queries": 1,
            "pilot_queries": 1,
        }
        queries_dir = self.root / "lock"
        queries_dir.mkdir()
        lock = stages.lock_queries(raw, cache, full, queries_dir, config, None)
        self.assertEqual(lock["main"], ["standard/triangle"])
        parsed = stages.read_streams(cache)
        order = stages.selection_order(cache, "update_aware", 42, 9, parsed)
        np.save(cache / "final_order.npy", order)
        before = None
        for variant in ("xs", "s"):
            graph_dir, stream_dir = (
                self.root / f"{variant}-{stage}" for stage in ("graph", "streams")
            )
            graph_dir.mkdir()
            stream_dir.mkdir()
            sample = stages.export_graph(cache, full, config, graph_dir, variant, "update_aware")
            selected = set(np.load(graph_dir / sample["ids_file"]).tolist())
            if before is not None:
                self.assertTrue(before < selected)
            before = selected
            retained = stages.export_streams(cache, stream_dir, graph_dir, variant)
            self.assertEqual(set(retained), set(stages.NAMES))
            self.assertTrue(all(s["validation"] == "PASS" for s in retained.values()))
            self.assertEqual(
                retained["Ninsertion.graph"]["updates"],
                sum(row.u in selected and row.v in selected for row in parsed["Ninsertion.graph"]),
            )

    def test_checkpoint_and_archive_integrity(self):
        prior = self.root / "old"
        relative = "stage/fixture"
        files = prior / relative
        files.mkdir(parents=True)
        (prior / "checkpoints").mkdir()
        result = files / "result.json"
        write_json(result, {"status": "PASS"})
        hashes = {"result.json": sha256_file(result)}
        identity = {"config": "a", "source": "b"}
        write_json(
            prior / "checkpoints/fixture.json",
            {
                "run_id": prior.name,
                "key": "fixture",
                "relative": relative,
                "identity": identity,
                "status": "PASS",
                "output_sha256": hashes,
            },
        )
        self.assertIsNotNone(checkpoints.restore(prior, "fixture", relative, identity))
        self.assertIsNone(
            checkpoints.restore(prior, "fixture", relative, {**identity, "config": "x"})
        )
        local = self.root / "pack"
        local.mkdir()
        bundle = checkpoints.make_archive(local, files, "data.zip", hashes)
        self.assertEqual(sha256_file(files / bundle["path"]), bundle["sha256"])
        with ZipFile(files / bundle["path"]) as archive:
            self.assertEqual(json.loads(archive.read("result.json")), {"status": "PASS"})
        result.write_text("corruption")
        self.assertIsNone(checkpoints.restore(prior, "fixture", relative, identity))

    def test_resource_and_timeout_failure(self):
        common = {"timed_out": False, "exit_code": 1}
        self.assertEqual(pilot.failure_status(common, "std::bad_alloc"), "RESOURCE_LIMIT")
        self.assertEqual(pilot.failure_status(common, "invalid query"), "FAILED")
        measured = run_measured(
            [sys.executable, "-c", "import time; time.sleep(10)"],
            self.root / "timeout.log",
            1,
            512 * 2**20,
            1024**2,
            self.root,
        )
        self.assertEqual(pilot.failure_status(measured, ""), "TIMEOUT")

    @unittest.skipUnless(os.getenv("GATE_D1_E2_BINARY"), "Requires the pinned RF69 binary")
    def test_if3_fixture_tuples_with_hand_oracle(self):
        g0, query, stream = (self.root / name for name in ("g0.graph", "q.graph", "stream.graph"))
        vertices = b"v 0 0\nv 1 0\nv 2 0\n"
        g0.write_bytes(vertices + b"e 0 1 0\n")
        query.write_bytes(vertices + b"e 0 1 0\ne 0 2 0\ne 1 2 0\n")
        raw = b"e 2 0 0\ne 1 2 0\n-e 2 0 0\n-e 1 2 0\n"
        stream.write_bytes(raw)
        rows, _ = streams.parse_updates(raw)
        for k in (0, 1):
            target = self.root / f"fixture-{k}"
            target.mkdir()
            outcome = pilot.run_case(
                target,
                Path(os.environ["GATE_D1_E2_BINARY"]),
                g0,
                query,
                stream,
                rows,
                {"k": k, "edge_connectivity": 2},
                {
                    "max_case_file_mib": 8,
                    "disk_reserve_mib": 128,
                    "pilot_timeout_seconds": 5,
                    "ram_limit_bytes": 512 * 2**20,
                },
            )
            self.assertEqual(outcome["status"], "SUCCESS_WITH_EVENTS", outcome)
            self.assertEqual((outcome["entered_events"], outcome["exited_events"]), (6, 6))
            body = json.loads((target / "engine.json").read_text())
            expected = set(permutations(range(3)))
            for index, step in enumerate(body["steps"]):
                entered = {tuple(value) for value in step["entered_tuples"]}
                exited = {tuple(value) for value in step["exited_tuples"]}
                self.assertEqual(entered, expected if index == 1 - k else set())
                self.assertEqual(exited, expected if index == 2 + k else set())


if __name__ == "__main__":
    unittest.main()
