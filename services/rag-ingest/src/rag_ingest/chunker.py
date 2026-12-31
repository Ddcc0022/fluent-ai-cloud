"""Pure Markdown chunking with deterministic, locally validated token counts."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from math import ceil
from pathlib import Path

from .schemas import CHUNK_OVERLAP_TOKENS, CHUNK_TOKENS


class TokenCounter:
    """Adapter point for the pinned BGE-M3 tokenizer; the fallback has no model download."""

    def count(self, text: str) -> int:
        raise NotImplementedError


class EstimateTokenCounter(TokenCounter):
    """Locally estimated: bind the real tokenizer and assert its counts before storage."""

    def count(self, text: str) -> int:
        # Natural English averages ~4 characters per BGE XLM-R subword. Whitespace and Markdown
        # are deliberately counted, not dropped. Independent chunks can split inside a tokenizer
        # token, so the orchestrator must recount each ready-to-store chunk with the real tokenizer.
        return ceil(len(text.encode("utf-8")) / 3.6)


@dataclass(frozen=True)
class MarkdownSection:
    heading: str
    path: tuple[str, ...]
    text: str
    page_number: int | None = None


@dataclass(frozen=True)
class ChunkDraft:
    ordinal: int
    tokens: int
    content: str
    heading: str
    heading_path: tuple[str, ...]
    page_number: int | None


class ChunkLimitExceeded(ValueError):
    pass


_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_PAGE = re.compile(r"^\s*<!--\s*page:\s*([1-9]\d*)\s*-->\s*$")


def _sentences(text: str) -> list[str]:
    """Split only on terminal punctuation followed by whitespace; preserve code blocks intact."""
    result: list[str] = []
    start = 0
    for match in re.finditer(r"[.!?](?:\s+)", text):
        end = match.end()
        if start < end:
            result.append(text[start:end])
        start = end
    if start < len(text):
        result.append(text[start:])
    return result


def _split(text: str, counter: TokenCounter) -> list[str]:
    if counter.count(text) <= CHUNK_TOKENS:
        return [text]
    words = list(re.finditer(r"\S+|\s+", text))
    if len(words) > 1:
        middle = len(words) // 2
        split = words[middle].start()
        if split > 0:
            return _split(text[:split], counter) + _split(text[split:], counter)
    chars = len(text)
    while chars > 1 and counter.count(text[: chars // 2]) >= CHUNK_TOKENS:
        chars //= 2
    if chars < 1:
        raise ChunkLimitExceeded(
            "An indivisible token exceeds CHUNK_TOKENS; use the real tokenizer"
        )
    split = chars // 2
    return _split(text[:split], counter) + _split(text[split:], counter)


def _pieces(text: str, counter: TokenCounter) -> list[str]:
    return [part for sentence in _sentences(text) for part in _split(sentence, counter)]


def _overlap(previous: list[str], counter: TokenCounter, limit: int) -> list[str]:
    tail: list[str] = []
    used = 0
    for piece in reversed(previous):
        if not tail and counter.count(piece) > limit:
            # The previous window may end in one long piece with valid tail whitespace inside it.
            # Keep the suffix within the overlap budget rather than losing the overlap entirely.
            words = list(re.finditer(r"\S+|\s+", piece))
            for start in range(len(words)):
                candidate = piece[words[start].start() :]
                if counter.count(candidate) <= limit:
                    tail = [candidate]
                    break
            break
        if len(tail) == len(previous) or used + counter.count(piece) > limit:
            break
        tail.insert(0, piece)
        used += counter.count(piece)
    return tail


def _take(pieces: list[str], start: int, counter: TokenCounter) -> tuple[list[str], int]:
    used = 0
    end = start
    while end < len(pieces):
        weight = counter.count(pieces[end])
        if used + weight > CHUNK_TOKENS:
            if end == start:
                raise ChunkLimitExceeded("Chunk body is larger than the token budget")
            break
        used += weight
        end += 1
    return pieces[start:end], end


def chunk_sections(
    sections: list[MarkdownSection],
    *,
    token_counter: TokenCounter | None = None,
    max_tokens: int = CHUNK_TOKENS,
    overlap_tokens: int = CHUNK_OVERLAP_TOKENS,
) -> list[ChunkDraft]:
    if max_tokens != CHUNK_TOKENS or overlap_tokens != CHUNK_OVERLAP_TOKENS:
        raise ValueError("Only the product's 512-token / 64-token overlap policy is supported")
    counter = token_counter or EstimateTokenCounter()
    drafts: list[ChunkDraft] = []
    previous: list[str] = []

    def append(content: str, heading: str, path: tuple[str, ...], page: int | None) -> None:
        clean = content.strip()
        if not clean:
            return
        tokens = counter.count(clean)
        if tokens > max_tokens:
            raise ChunkLimitExceeded("Ready-to-store chunk exceeded max_tokens after assembly")
        drafts.append(ChunkDraft(len(drafts), tokens, clean, heading, path, page))

    # Carry overlap only inside a logical section. Never splice one document/page/heading into
    # another, so every citation has one unambiguous origin.
    for section in sections:
        text = section.text.strip()
        if not text:
            continue
        pieces = _pieces(text, counter)
        if counter.count(text) <= max_tokens and not any(
            counter.count(piece) >= max_tokens for piece in pieces
        ):
            append(text, section.heading, section.path, section.page_number)
            continue
        start = 0
        previous: list[str] = []
        while start < len(pieces):
            target_end = _take(pieces, start, counter)[1]
            body = pieces[start:target_end]
            overlap = _overlap(previous, counter, overlap_tokens)
            # The next window starts by reusing a tail selected from the last window. If no whole
            # last piece fits, retain a tokenizer-counted suffix so overlap never silently vanishes.
            while not overlap and previous:
                piece = previous[-1]
                words = list(re.finditer(r"\S+|\s+", piece))
                overlap = next(
                    (
                        [piece[words[offset].start() :]]
                        for offset in range(len(words))
                        if counter.count(piece[words[offset].start() :]) <= overlap_tokens
                    ),
                    [],
                )
                break
            while body and counter.count("".join(overlap + body)) > max_tokens:
                body.pop()
            if not body:
                raise ChunkLimitExceeded("Overlap leaves no room for a new token window")
            append("".join(overlap + body), section.heading, section.path, section.page_number)
            previous = overlap + [part for part in body if part not in overlap]
            start = target_end

    return drafts


def chunk_markdown(
    markdown: str,
    *,
    filename: str,
    page_number: int | None = None,
    token_counter: TokenCounter | None = None,
) -> list[ChunkDraft]:
    """Map ATX headings to chunks. A ``<!-- page: N -->`` marker updates structural page context."""
    if page_number is not None and page_number < 1:
        raise ValueError("page_number must be positive")
    sections: list[MarkdownSection] = []
    headings: list[str] = []
    page = page_number
    body: list[str] = []
    section_has_content = False
    fence: str | None = None

    def flush(heading: str, path: tuple[str, ...]) -> None:
        nonlocal body, section_has_content
        # Blank separators do not create citation text. Structural Markdown headings are attached
        # unchanged so the consumer can create heading-aware cards without parsing again.
        joined = "".join(body).strip()
        if (section_has_content and joined) or (joined and not section_has_content):
            sections.append(MarkdownSection(heading, path, joined, page))
        body = []
        section_has_content = False

    fallback_heading = Path(filename).stem
    heading = fallback_heading
    path = (fallback_heading,)
    for line in markdown.splitlines(keepends=True):
        fence_match = _FENCE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if fence is None:
                fence = marker
            elif marker.startswith(fence) and not line[fence_match.end() :].strip():
                fence = None
        page_match = _PAGE.match(line) if fence is None else None
        if page_match:
            flush(heading, path)
            page = int(page_match.group(1))
            continue
        heading_match = _HEADING.match(line) if fence is None else None
        if heading_match:
            flush(heading, path)
            level = len(heading_match.group(1))
            headings = headings[: level - 1]
            if len(headings) < level:
                headings.extend([""] * (level - len(headings)))
            headings[level - 1] = heading_match.group(2)
            path = tuple(part for part in headings if part)
            heading = path[-1]
            # Prefixing a heading inside a chunk can change the real tokenizer count; the
            # production tokenizer adapter must wrap it with heading_count and assert the limit.
            body = [line, "\n"]
        elif line.strip():
            body.append(line)
            section_has_content = True
        elif body:
            body.append(
                "\n"
            )  # Keep paragraph boundaries without turning an empty pill into a chunk.
    if fence is not None:
        raise ChunkLimitExceeded("Unclosed fenced block in Markdown")
    flush(heading, path)
    return chunk_sections(sections, token_counter=token_counter)


def content_digest(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
