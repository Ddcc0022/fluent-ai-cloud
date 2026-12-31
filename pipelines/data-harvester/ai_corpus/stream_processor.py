"""Row-quality and SHA-256 filtering for the Prompt 3 streaming processor."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class CleanRecord:
    text: str
    digest: str
    source_name: str
    source_url: str
    license: str
    license_tier: str
    usage_policy: str
    commercial_safe: bool


def clean_text(text: str, *, minimum: int = 50) -> str | None:
    if not isinstance(text, str):
        return None
    cleaned = " ".join(text.split())
    if len(cleaned) < minimum or "\ufffd" in cleaned or "\x00" in cleaned:
        return None
    return cleaned


def content_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
