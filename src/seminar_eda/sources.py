"""Source boundary for Gate A graph input."""

from pathlib import Path
from typing import Any


class SourceBlockedError(RuntimeError):
    """Source parsing awaits artifact or graph contract verification."""


class BlockedSource:
    """Adapter for a registered real source that is awaiting verification."""

    def __init__(self, source: dict[str, Any]) -> None:
        self.source_id: str = source["id"]
        self.reason: str = source["blocker"]

    def open_graph(self, path: Path) -> None:
        raise SourceBlockedError(f"{self.source_id}: {self.reason}")


def adapter_for(source: dict[str, Any]) -> BlockedSource:
    """Create the Gate A adapter for a validated source record."""
    if source["adapter_status"] != "blocked":
        raise ValueError(f"No Gate A adapter registered for {source['id']}")
    return BlockedSource(source)
