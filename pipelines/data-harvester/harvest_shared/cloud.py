"""Small-batch cloud sinks and destination contracts; never writes local dataset files."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from .model import Destination, RejectionReason


@dataclass(frozen=True)
class CloudObject:
    key: str
    body: bytes


class StreamingSink(Protocol):
    destination: Destination

    def put_many(self, objects: Iterable[CloudObject]) -> int: ...


class DestinationRefused(RuntimeError):
    """The destination cannot safely accept this write in the current runtime."""


class RefusingSink:
    """Production-looking destinations fail closed until an explicit cloud client is bound."""

    def __init__(self, destination: Destination, code: str, detail: str):
        if destination is Destination.DRY_RUN:
            raise ValueError("dry-run is not a production destination")
        self.destination, self.code, self.detail = destination, code, detail

    def put_many(self, objects: Iterable[CloudObject]) -> int:
        raise DestinationRefused(f"{self.code}: {self.detail}")


@dataclass
class StreamingParquetSink:
    """Inject a cloud-side byte writer; nothing is persisted by this adapter."""

    destination: Destination
    write_part: Any
    uploaded: list[CloudObject] = field(default_factory=list, init=False)
    parts: int = 0
    prefix: str = ""

    def put_many(self, objects: Iterable[CloudObject]) -> int:
        count = 0
        for obj in objects:
            if not obj.key or obj.key.startswith("/") or ".." in obj.key.split("/"):
                raise ValueError("cloud keys must be relative and traversal-free")
            if self.prefix and not obj.key.startswith(self.prefix.rstrip("/") + "/"):
                raise ValueError("object key is outside the configured namespace prefix")
            self.write_part(obj.key, obj.body)
            self.uploaded.append(obj)
            count += 1
        self.parts += count
        return count


class HFSink(RefusingSink):
    def __init__(self, *, repo_id: str | None = None, token: str | None = None):
        super().__init__(
            Destination.HF,
            "HF_NOT_CONFIGURED",
            "bind a cloud HF upload adapter with repository write permission",
        )


class R2Sink(RefusingSink):
    def __init__(self, *, bucket: str | None = None):
        super().__init__(
            Destination.R2,
            "R2_NOT_CONFIGURED",
            "bind an approved R2 bucket adapter; do not read/write local files",
        )


class PostgresSink(RefusingSink):
    def __init__(self, *, dsn: str | None = None):
        super().__init__(
            Destination.POSTGRES,
            "PG_NOT_CONFIGURED",
            "bind a cloud transaction adapter; public/research roles are isolated",
        )


class CloudPutClient(Protocol):
    def put_object(self, *, bucket: str, key: str, body: bytes) -> None: ...


class R2PutSink:
    """Authenticated client and global bucket quota are supplied by the cloud caller."""

    destination = Destination.R2

    def __init__(
        self, *, client: CloudPutClient, bucket: str, prefix: str, budget_bytes: int = 9_500_000_000
    ):
        if not prefix.startswith(("public/", "research_only/")):
            raise ValueError("an isolated public/ or research_only/ prefix is required")
        if budget_bytes <= 0 or budget_bytes >= 9_500_000_000:
            raise ValueError("R2 budget must be strictly below 9.5 GB")
        self.client, self.bucket, self.prefix = client, bucket, prefix.rstrip("/")
        self.remaining = budget_bytes

    def put_many(self, objects: Iterable[CloudObject]) -> int:
        written = 0
        for obj in objects:
            if not obj.key.startswith(self.prefix + "/"):
                raise ValueError("catalog namespace does not match the R2 prefix")
            if len(obj.body) > self.remaining:
                raise OverflowError("R2 temporary upload budget reached")
            self.client.put_object(bucket=self.bucket, key=obj.key, body=obj.body)
            self.remaining -= len(obj.body)
            written += 1
        return written


@dataclass
class RejectionCounter:
    counts: dict[RejectionReason, int] = field(default_factory=dict)

    def increment(self, reason: RejectionReason) -> None:
        self.counts[reason] = self.counts.get(reason, 0) + 1

    def total(self) -> int:
        return sum(self.counts.values())


def records_from_stream(rows: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    yield from rows
