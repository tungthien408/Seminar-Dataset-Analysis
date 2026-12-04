"""Bounded byte-line iteration and provenance-tagged count rows."""

from collections.abc import Iterator
from typing import BinaryIO

MAX_LINE_BYTES = 1024 * 1024


def lines(stream: BinaryIO) -> Iterator[bytes]:
    while line := stream.readline(MAX_LINE_BYTES + 1):
        if len(line) > MAX_LINE_BYTES:
            raise ValueError("Input record exceeds the Gate B byte limit")
        yield line


def count_row(scope: str, metric: str, value: int | None, unit: str = "records") -> dict:
    return {
        "scope": scope,
        "metric": metric,
        "value": value,
        "unit": unit,
        "status": "unavailable" if value is None else "observed_exact",
    }
