"""Normalize a lesson batch without claiming an official source CEFR label."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from typing import Any

from harvest_shared.catalog import CatalogueRecord
from harvest_shared.writer import RowWriter

from .cefr import estimate_cefr
from .sources import SOURCES


class LessonNormalizer:
    def __init__(self, *, source: str, writer: RowWriter, revision: str = "unpinned"):
        if source not in SOURCES:
            raise ValueError(f"unknown curriculum source: {source}")
        self.source = source
        self.writer = writer
        self.revision = revision

    def records(self, rows: Iterable[dict[str, Any]]) -> list[CatalogueRecord]:
        output: list[CatalogueRecord] = []
        for row in rows:
            text = " ".join(
                re.findall(r"[A-Za-z0-9][A-Za-z0-9'.,!?;:() -]*", str(row.get("text", "")))
            )
            text = re.sub(r"\s+", " ", text).strip()
            if not text:
                continue
            license_row = {}
            for field in (
                "source_name",
                "source_url",
                "license",
                "license_tier",
                "usage_policy",
                "commercial_safe",
            ):
                if field in row:
                    license_row[field] = row[field]
            # Fill only declared registry metadata when a connector supplies no license fields.
            registry = SOURCES[self.source]
            for field in (
                "source_name",
                "source_url",
                "license",
                "license_tier",
                "usage_policy",
                "commercial_safe",
            ):
                license_row.setdefault(
                    field, self.source if field == "source_name" else getattr(registry, field)
                )
            accepted = self.writer.accept(license_row, text)
            if accepted is None:
                continue
            row_hash = hashlib.sha256((self.revision + text).encode()).hexdigest()[:24]
            output.append(
                CatalogueRecord(
                    **license_row,
                    record_id=f"{self.source}:{row_hash}",
                    text=text,
                    cefr=row.get("cefr") or estimate_cefr(text),
                    content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    source_revision=self.revision,
                )
            )
        return output
