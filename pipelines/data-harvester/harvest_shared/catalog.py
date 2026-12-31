"""Bounded in-cloud manifest materialization. No Hub dataset branch is written by this module."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from pydantic import Field

from .cloud import CloudObject
from .model import Destination, HarvestRecord


class CatalogueRecord(HarvestRecord):
    record_id: str
    text: str
    cefr: str
    content_hash: str
    source_revision: str = Field(...)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


@dataclass
class Catalogue:
    """Parquet/JSONL output is committed in batches to a cloud adapter (no disk output)."""

    destination: Destination
    namespace: str  # "public" or "research_only" is checked before any row leaves the process
    sink: Any
    format: str = "parquet"  # "parquet" or "jsonl"
    next_part: int = 0

    def __post_init__(self) -> None:
        if self.format not in {"parquet", "jsonl"}:
            raise ValueError("only Parquet or JSONL output is supported")
        if self.namespace not in {"public", "research_only", "dry-run"}:
            raise ValueError("namespace must be public or research_only")
        if self.destination is Destination.DRY_RUN and self.namespace != "dry-run":
            raise ValueError("dry-run output cannot claim a public or research dataset")

    def route(self, record: CatalogueRecord) -> str:
        if self.destination is Destination.DRY_RUN:
            return "dry-run"
        if record.commercial_safe and record.license_tier == "commercial_safe":
            return "public"
        if record.usage_policy != "research_only":
            raise ValueError("non-public row missing research_only isolation")
        return "research_only"

    def batch(self, records: list[CatalogueRecord]) -> CloudObject:
        self.checked(records)
        if self.format == "jsonl":
            body = "\n".join(json.dumps(row.to_dict(), sort_keys=True) for row in records).encode(
                "utf-8"
            )
        else:
            from io import BytesIO

            import pyarrow as pa
            import pyarrow.parquet as pq

            stream = BytesIO()
            table = pa.Table.from_pylist([row.to_dict() for row in records])
            pq.write_table(table, stream, compression="zstd")
            body = stream.getvalue()
        key = f"{self.namespace}/part-{self.next_part:05d}.{self.format}"
        self.next_part += 1
        return CloudObject(key=key, body=body)

    def checked(self, records: list[CatalogueRecord]) -> None:
        for row in records:
            if self.route(row) != self.namespace:
                raise ValueError(
                    "row and target schema disagree: never leak research rows publicly"
                )
