"""Tiny deterministic records and no-network fakes. Never load a real corpus."""

from __future__ import annotations

import re
from io import BytesIO
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

METADATA: dict[str, Any] = {
    "source_name": "synthetic-fixture",
    "source_url": "https://example.invalid/synthetic-fixture",
    "license": "CC0-1.0",
    "license_tier": "commercial_safe",
    "usage_policy": "attribution",
    "commercial_safe": True,
}
TEXT = "A small, fully synthetic sample sentence for deterministic pipeline verification only."


def row(index: int, *, text: str | None = None, **metadata: Any) -> dict[str, Any]:
    return {**METADATA, "text": text or f"{TEXT} Record {index}.", **metadata}


class CloudMemoryStore:
    """Prefix-free in-memory cloud-object replacement. Use only in tests or explicit wiring."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def read(self, key: str) -> bytes | None:
        return self.objects.get(key)

    def write(self, key: str, body: bytes) -> None:
        self.objects[key] = body

    def put_many(self, objects: Any) -> int:
        count = 0
        for obj in objects:
            self.write(obj.key, obj.body)
            count += 1
        return count


class BoundedIterable:
    """Expose the same shuffle(seed, buffer_size).take(n).select_columns(...) surface in tests."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.calls: list[tuple[str, Any]] = []

    def shuffle(self, *, seed: int, buffer_size: int) -> BoundedIterable:
        self.calls.append(("shuffle", (seed, buffer_size)))
        return self

    def take(self, n: int) -> BoundedIterable:
        self.calls.append(("take", n))
        self.rows = self.rows[:n]
        return self

    def select_columns(self, columns: list[str]) -> BoundedIterable:
        self.calls.append(("select_columns", columns))
        self.rows = [{key: row[key] for key in columns} for row in self.rows]
        return self

    def __iter__(self) -> Any:
        return iter(self.rows)


def parquet_bytes(rows: list[dict[str, Any]]) -> bytes:
    stream = BytesIO()
    pq.write_table(pa.Table.from_pylist(rows), stream, compression="zstd")
    return stream.getvalue()


def jsonl_bytes(rows: list[dict[str, Any]]) -> bytes:
    return "\n".join(__import__("json").dumps(row, sort_keys=True) for row in rows).encode("utf-8")


def synthetic_lesson(index: int = 0) -> str:
    """Generic fixture text, not VOA/Gutenberg/YouTube data."""
    return f"Lesson {index}: careful listeners repeat the target phrase before speaking together."


assert re.fullmatch(r"[\w .,:'-]+", synthetic_lesson())
