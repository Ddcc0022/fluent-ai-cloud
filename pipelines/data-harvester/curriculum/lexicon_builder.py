"""Pinned metadata helpers for lexicons. Actual download happens only on a cloud runner."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class VocabEntry:
    word: str
    cefr: str
    source: str


def rows_from_dicts(chunks: Iterable[bytes]) -> Iterable[dict[str, str]]:
    """Read a small, bounded CSV payload; no filesystem or source access."""
    for chunk in chunks:
        yield from csv.DictReader(io.StringIO(chunk.decode("utf-8")))


def lexicon_lessons(
    entries: Iterable[VocabEntry], *, words_per_lesson: int = 20
) -> Iterable[dict[str, object]]:
    if words_per_lesson not in range(1, 101):
        raise ValueError("words_per_lesson must be between 1 and 100")
    items = [
        entry
        for entry in entries
        if entry.word.strip() and entry.cefr in {"A1", "A2", "B1", "B2", "C1", "C2"}
    ]
    for start in range(0, len(items), words_per_lesson):
        batch = items[start : start + words_per_lesson]
        yield {
            "cefr": batch[0].cefr,
            "text": ", ".join(entry.word for entry in batch),
            "sources": sorted({entry.source for entry in batch}),
        }
