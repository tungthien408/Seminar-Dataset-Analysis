from pathlib import Path
from unittest import TestCase

from seminar_eda.fixture_graph import FixtureGraph, FixtureSource, degrees, replay, uniform_induced

FIXTURE = Path(__file__).parent / "fixtures/directed_tiny.json"


class FixtureGraphTests(TestCase):
    def setUp(self) -> None:
        self.graph, self.updates = FixtureSource().open_graph(FIXTURE)

    def test_directed_degrees_with_isolate(self) -> None:
        self.assertEqual(degrees(self.graph), {10: (1, 1), 30: (1, 2), 50: (1, 0), 90: (0, 0)})

    def test_undirected_degrees_and_orientation(self) -> None:
        graph = FixtureGraph(False, self.graph.vertices, ((30, 10, "x"), (50, 30, "y")))
        self.assertEqual(degrees(graph), {10: (1,), 30: (2,), 50: (1,), 90: (0,)})
        self.assertEqual(graph.edges, ((10, 30, "x"), (30, 50, "y")))

    def test_invalid_graph_records(self) -> None:
        for edges in (((10, 10, "x"),), ((10, 70, "x"),), ((10, 30, "x"), (30, 10, "y"))):
            with self.subTest(edges=edges), self.assertRaises(ValueError):
                FixtureGraph(False, self.graph.vertices, edges)
        with self.assertRaisesRegex(ValueError, "duplicate vertex"):
            FixtureGraph(False, ((10, "a"), (10, "b")), ())

    def test_replay_final_state_and_preserves_input(self) -> None:
        final = replay(self.graph, self.updates)
        self.assertEqual(final.edges, ((10, 30, "x"), (30, 10, "w"), (30, 50, "x"), (50, 10, "z")))
        self.assertEqual(self.graph.edges, ((10, 30, "x"), (30, 10, "y"), (30, 50, "x")))
        self.assertEqual(final.vertices, self.graph.vertices)
        self.assertEqual(replay(self.graph, ()), self.graph)

    def test_invalid_update_reports_position(self) -> None:
        for update in (
            ("insert", 10, 30, "x"),
            ("delete", 30, 50, "wrong"),
            ("delete", 50, 30, "x"),
            ("insert", 10, 60, "x"),
            ("insert", 10, 10, "x"),
        ):
            with self.subTest(update=update), self.assertRaisesRegex(ValueError, "Update 2"):
                replay(self.graph, (self.updates[0], update))

    def test_induced_edges_and_seed(self) -> None:
        sample = uniform_induced(self.graph, 3, 42)
        self.assertEqual(sample, uniform_induced(self.graph, 3, 42))
        self.assertEqual(sample.vertices, ((10, "a"), (30, "b"), (90, "isolated")))
        self.assertEqual(sample.edges, ((10, 30, "x"), (30, 10, "y")))
        with self.assertRaises(ValueError):
            uniform_induced(self.graph, 5, 42)
