"""Convert accepted AI-corpus messages to ChatML rows; no raw rows imply provenance."""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any


def chatml_row(messages: list[dict[str, str]], **provenance: Any) -> dict[str, Any]:
    if not messages or any(
        message.get("role") not in {"system", "user", "assistant", "tool"}
        or not isinstance(message.get("content"), str)
        for message in messages
    ):
        raise ValueError("chatml requires role/content messages from allowed roles")
    return {"messages": messages, "metadata": provenance}


def jsonl_bytes(rows: Iterable[dict[str, Any]]) -> bytes:
    return "".join(
        json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows
    ).encode("utf-8")
