"""Streaming dataset loading with explicit Parquet/JSONL file selection.

No Hub dataset script is executed, no implicit download is requested, and no shard is read
until the caller asks the bounded row iterator for a row. Real Hub file wiring belongs to a
cloud runner; tests use in-memory iterators only.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Protocol

from datasets import load_dataset

LEGACY_FILE_SUFFIX = ".py"


@dataclass(frozen=True)
class SourceFile:
    path: str
    kind: str  # "parquet" or "jsonl" only

    def __post_init__(self) -> None:
        if self.kind not in {"parquet", "jsonl"}:
            raise ValueError("only Parquet and JSONL source files are allowed")
        if self.path.lower().endswith(LEGACY_FILE_SUFFIX):
            raise ValueError("legacy .py dataset scripts are blocked")


class DatasetLoader(Protocol):
    def read(self, files: list[SourceFile], *, streaming: bool, split: str) -> Any: ...


class ReadOnlyDatasetLoader:
    """The sole production loader: data_files= restricts loading to declared Parquet/JSONL."""

    def read(self, files: list[SourceFile], *, streaming: bool, split: str) -> Any:
        if not streaming:
            raise ValueError("streaming=True is mandatory")
        if not files:
            raise ValueError("explicit Parquet/JSONL files are mandatory")
        if any(file.path.lower().endswith(LEGACY_FILE_SUFFIX) for file in files):
            raise ValueError("legacy .py dataset scripts are blocked")
        return load_dataset(
            "parquet" if all(file.kind == "parquet" for file in files) else "json",
            data_files={split: [file.path for file in files]},
            split=split,
            streaming=True,
            trust_remote_code=False,
        )


class PrefixFilteredRows:
    """Adapt an upstream iterable of rows while keeping the 10k shuffle -> take order."""

    def __init__(
        self, rows: Iterator[dict[str, Any]], *, seed: int = 42, buffer_size: int = 10_000
    ):
        self.rows = rows
        self.seed = seed
        self.buffer_size = buffer_size

    def bounded(self, *, limit: int, columns: list[str] | None = None) -> Iterator[dict[str, Any]]:
        if limit < 0:
            raise ValueError("limit must be nonnegative")
        # Mirror datasets.IterableDataset's documented operation order, including a zero limit.
        stream = self.rows.shuffle(seed=self.seed, buffer_size=self.buffer_size).take(limit)
        if columns is not None:
            stream = stream.select_columns(columns)
        return iter(stream)
