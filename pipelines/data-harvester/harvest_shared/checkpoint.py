"""Bounded checkpoint persisted through a cloud object.

A cursor is deliberately opaque: connectors return a data-source position, not an offset.
Only the adapter (or CI-owned cloud copy) handles that cursor. State contains no corpus rows.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from .model import Destination, RejectionReason


class CheckpointStore(Protocol):
    def read(self, key: str) -> bytes | None: ...
    def write(self, key: str, body: bytes) -> None: ...


@dataclass
class ScanCheckpoint:
    cursor: Any = None
    processed: int = 0
    rejected: dict[str, int] = field(default_factory=dict)
    seen: list[str] = field(default_factory=list)
    done: bool = False

    def reject(self, reason: RejectionReason) -> None:
        self.rejected[reason.value] = self.rejected.get(reason.value, 0) + 1

    def as_json(self) -> bytes:
        # Keep row fingerprints bounded to this adapter's actual unique-record count.
        return json.dumps(
            {
                "cursor": self.cursor,
                "processed": self.processed,
                "rejected": self.rejected,
                "seen": self.seen,
                "done": self.done,
            },
            sort_keys=True,
        ).encode("utf-8")

    @classmethod
    def from_json(cls, raw: bytes | None) -> ScanCheckpoint:
        if raw is None:
            return cls()
        value = json.loads(raw)
        rejected = {RejectionReason(k): v for k, v in value.get("rejected", {}).items()}
        return cls(
            cursor=value.get("cursor"),
            processed=value.get("processed", 0),
            rejected=rejected,
            seen=value.get("seen", []),
            done=value.get("done", False),
        )


@dataclass
class Checkpoint:
    """A path-keyed facade over a cloud-only store (HF/R2); no implicit local directory."""

    destination: Destination
    run_id: str
    store: CheckpointStore
    state: ScanCheckpoint = field(default_factory=ScanCheckpoint)

    @property
    def key(self) -> str:
        return f"checkpoints/{self.run_id}.json"

    def load(self) -> ScanCheckpoint:
        self.state = ScanCheckpoint.from_json(self.store.read(self.key))
        return self.state

    def save(self) -> None:
        self.store.write(self.key, self.state.as_json())

    def on_batch(self, after: Callable[[], None] | None = None) -> Callable[[], None]:
        def commit() -> None:
            if after is not None:
                after()
            self.save()

        return commit
