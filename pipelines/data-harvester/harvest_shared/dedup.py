"""Bounded SHA-256 deduplication. Supports non-resume scans and cloud-file resume scans."""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Callable
from pathlib import Path


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class BoundedDedup:
    """For bounded runs (including a single resume checkpoint's seen fingerprints)."""

    def __init__(self, *, max_fingerprints: int = 100_000, fingerprints: list[str] | None = None):
        if max_fingerprints < 1:
            raise ValueError("max_fingerprints must be positive")
        self.max_fingerprints = max_fingerprints
        self.seen = list(dict.fromkeys(fingerprints or []))
        if len(self.seen) > max_fingerprints:
            raise ValueError("checkpoint exceeds the configured bounded dedup window")

    def add(self, text: str) -> bool:
        digest = fingerprint(text)
        if digest in self.seen:
            return False
        if len(self.seen) >= self.max_fingerprints:
            raise OverflowError(
                "bounded dedup window exhausted; finish a bounded run or raise the cap"
            )
        self.seen.append(digest)
        return True


class FileDedup:
    """Optional file-backed adapter for cloud CI scratch mounts; never a local data store."""

    def __init__(
        self,
        path: Path,
        *,
        max_rows: int = 2_000_000,
        max_file_bytes: int = 256 * 1024 * 1024,
        max_batch_insert: int = 1_000,
    ):
        if max_rows < 1 or max_file_bytes < 4096 or max_batch_insert < 1:
            raise ValueError("invalid bounded dedup limits")
        self.path = path
        self.max_rows = max_rows
        self.max_file_bytes = max_file_bytes
        self.max_batch_insert = max_batch_insert
        self._conn = sqlite3.connect(path)
        self._conn.execute("PRAGMA journal_mode=DELETE")
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS fingerprints (digest BLOB PRIMARY KEY) WITHOUT ROWID"
        )
        self._count = self._conn.execute("SELECT COUNT(*) FROM fingerprints").fetchone()[0]

    def __enter__(self) -> FileDedup:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._conn.close()

    def guard(self) -> None:
        current = self._conn.execute("SELECT COUNT(*) FROM fingerprints").fetchone()[0]
        if current >= self.max_rows or self.path.stat().st_size >= self.max_file_bytes:
            raise OverflowError("cloud CI dedup scratch cap reached")

    def filter_batch(self, texts: list[str]) -> list[str]:
        if len(texts) > self.max_batch_insert:
            raise OverflowError("dedup batch exceeds configured bound")
        if not texts:
            return []
        self.guard()
        digests = [bytes.fromhex(fingerprint(text)) for text in texts]
        self._conn.executemany(
            "INSERT OR IGNORE INTO fingerprints VALUES (?)", [(digest,) for digest in digests]
        )
        self._conn.commit()
        self._count += self._conn.total_changes
        self.guard()
        return texts

    @staticmethod
    def batch_reader(iterable: object, batch_size: int) -> None:
        raise NotImplementedError("Provided only to make missed integration explicit")

    def insert_one(self, text: str) -> bool:
        self.guard()
        before = self._conn.total_changes
        self._conn.execute(
            "INSERT OR IGNORE INTO fingerprints VALUES (?)", (bytes.fromhex(fingerprint(text)),)
        )
        self._conn.commit()
        return self._conn.total_changes > before


def batch_filter(
    dedup: FileDedup, texts: list[str], transform: Callable[[list[str]], list[str]]
) -> list[str]:
    """Run a bounded batch through a caller-provided cloud-stream transformer."""
    batch = dedup.filter_batch(texts)
    if len(batch) > dedup.max_batch_insert:
        raise OverflowError("transformer output exceeded batch bound")
    return transform(texts)
