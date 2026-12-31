"""Bounded row-to-record gate: validation, filters, dedup, and rejection counters.

Connectors must explicitly supply license fields; malformed rows are rejected.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from .dedup import BoundedDedup
from .model import BLOCKED_SOURCE_MARKERS, HarvestRecord, RejectionReason


@dataclass(frozen=True)
class GateStats:
    received: int = 0
    emitted: int = 0
    rejected: dict[str, int] | None = None


class RowWriter:
    """A bounded row-to-record gate with injectable transform and counter."""

    def __init__(
        self,
        *,
        seen: list[str] | None = None,
        min_chars: int = 50,
        max_text_chars: int = 2_000_000,
        max_fingerprints: int = 100_000,
    ):
        if min_chars < 0 or max_text_chars < min_chars:
            raise ValueError("invalid text length bounds")
        self.dedup = BoundedDedup(max_fingerprints=max_fingerprints, fingerprints=seen)
        self.min_chars = min_chars
        self.max_text_chars = max_text_chars
        self.rejected: dict[RejectionReason, int] = {}
        self.received = 0
        self.emitted = 0

    def reject(self, reason: RejectionReason) -> None:
        self.rejected[reason] = self.rejected.get(reason, 0) + 1

    def checked(self, raw: dict[str, Any]) -> HarvestRecord | None:
        self.received += 1
        if any(
            marker in str(raw.get("source_url", "")).lower() for marker in BLOCKED_SOURCE_MARKERS
        ):
            self.reject(RejectionReason.BLOCKED_SOURCE)
            return None
        try:
            record = HarvestRecord.model_validate(raw)
        except ValidationError:
            self.reject(RejectionReason.MISSING_LICENSE)
            return None
        if not record.commercial_safe:
            self.reject(RejectionReason.NON_COMMERCIAL)
            return None
        return record

    def accept(self, raw: dict[str, Any], text: str) -> HarvestRecord | None:
        record = self.checked(raw)
        if record is None:
            return None
        if not text.strip() or "\ufffd" in text:
            self.reject(RejectionReason.GARBAGE_TEXT)
            return None
        if len(text) < self.min_chars:
            self.reject(RejectionReason.TOO_SHORT)
            return None
        if len(text) > self.max_text_chars:
            self.reject(RejectionReason.TOO_LONG)
            return None
        try:
            is_new = self.dedup.add(text)
        except OverflowError:
            raise
        if not is_new:
            self.reject(RejectionReason.DUPLICATE)
            return None
        self.emitted += 1
        return record

    def filtered(
        self, rows: Iterable[tuple[dict[str, Any], str]], *, transform: Any | None = None
    ) -> Iterator[HarvestRecord]:
        for metadata, text in rows:
            if transform is not None:
                metadata, text = transform(metadata, text)
            record = self.accept(metadata, text)
            if record is not None:
                yield record
