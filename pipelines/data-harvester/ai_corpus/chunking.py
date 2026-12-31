"""Bounded token windows (not a claim of a provider-specific BGE tokenizer)."""

from __future__ import annotations


def chunk_tokens(tokens: list[str], *, size: int = 512, overlap: int = 64) -> list[list[str]]:
    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("must satisfy 0 <= overlap < size and size > 0")
    if not tokens:
        return []
    step = size - overlap
    return [
        tokens[start : start + size]
        for start in range(0, len(tokens), step)
        if start == 0 or start < len(tokens)
    ]
