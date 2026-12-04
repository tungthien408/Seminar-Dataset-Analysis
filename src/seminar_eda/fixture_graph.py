"""Small in-memory graph operations for hand-checkable fixtures."""

import json
import random
from dataclasses import dataclass
from pathlib import Path

Edge = tuple[int, int, str]
Update = tuple[str, int, int, str]


@dataclass(frozen=True)
class FixtureGraph:
    directed: bool
    vertices: tuple[tuple[int, str], ...]
    edges: tuple[Edge, ...]

    def __post_init__(self) -> None:
        ids = set()
        for vertex, label in self.vertices:
            if type(vertex) is not int or not isinstance(label, str) or vertex in ids:
                raise ValueError(f"Invalid or duplicate vertex: {vertex}")
            ids.add(vertex)
        edges = {}
        for source, target, label in self.edges:
            if not isinstance(label, str):
                raise ValueError("Fixture edge labels must be explicit strings")
            key = _edge_key(self.directed, source, target, ids)
            if key in edges:
                raise ValueError(f"Duplicate or parallel edge: {key}")
            edges[key] = label
        object.__setattr__(self, "vertices", tuple(sorted(self.vertices)))
        object.__setattr__(self, "edges", tuple((u, v, edges[u, v]) for u, v in sorted(edges)))


def _edge_key(directed: bool, source: int, target: int, ids: set[int]) -> tuple[int, int]:
    if type(source) is not int or type(target) is not int or source not in ids or target not in ids:
        raise ValueError(f"Unknown endpoint: {(source, target)}")
    if source == target:
        raise ValueError(f"Self-loop at {source}")
    if directed or source < target:
        return source, target
    return target, source


class FixtureSource:
    """Load a hand-written fixture with explicit graph and ordered updates."""

    def open_graph(self, path: Path) -> tuple[FixtureGraph, tuple[Update, ...]]:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw.get("kind") != "synthetic_test_fixture" or type(raw.get("directed")) is not bool:
            raise ValueError("Expected a fixture with explicit directedness")
        graph = FixtureGraph(
            raw["directed"], tuple(map(tuple, raw["vertices"])), tuple(map(tuple, raw["edges"]))
        )
        return graph, tuple(map(tuple, raw["updates"]))


def degrees(graph: FixtureGraph) -> dict[int, tuple[int, ...]]:
    incoming = dict.fromkeys(dict(graph.vertices), 0)
    outgoing = incoming.copy()
    for source, target, _label in graph.edges:
        outgoing[source] += 1
        incoming[target] += 1
    if graph.directed:
        return {vertex: (incoming[vertex], outgoing[vertex]) for vertex in incoming}
    return {vertex: (incoming[vertex] + outgoing[vertex],) for vertex in incoming}


def uniform_induced(graph: FixtureGraph, size: int, seed: int) -> FixtureGraph:
    selected = set(random.Random(seed).sample([vertex for vertex, _ in graph.vertices], size))
    vertices = tuple(row for row in graph.vertices if row[0] in selected)
    edges = tuple(edge for edge in graph.edges if edge[0] in selected and edge[1] in selected)
    return FixtureGraph(graph.directed, vertices, edges)


def replay(graph: FixtureGraph, updates: tuple[Update, ...]) -> FixtureGraph:
    ids = set(dict(graph.vertices))
    edges = {(source, target): label for source, target, label in graph.edges}
    for index, (op, source, target, label) in enumerate(updates, start=1):
        try:
            key = _edge_key(graph.directed, source, target, ids)
            if op == "insert" and key not in edges and isinstance(label, str):
                edges[key] = label
            elif op == "delete" and key in edges and edges[key] == label:
                del edges[key]
            else:
                raise ValueError(f"Invalid {op} for {key} and label {label!r}")
        except ValueError as error:
            raise ValueError(f"Update {index}: {error}") from error
    return FixtureGraph(
        graph.directed, graph.vertices, tuple((u, v, label) for (u, v), label in edges.items())
    )
