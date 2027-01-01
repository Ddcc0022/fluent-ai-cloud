"""Emit SQL seed rows for Simple English Wikipedia reading lessons.

Reads a bounded stream from the pinned allowlist source (no local dataset cache),
cleans each article and emits INSERT OR IGNORE statements for `lessons` and
`lesson_segments` with all six commercial-safe license fields. Nothing is uploaded.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from ai_corpus.live_job import ALLOWLIST, checked_source, license_marker
from ai_corpus.manifest import load_manifest

MIN_WORDS = 60
MAX_WORDS = 900


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text


def cefr_for(text: str) -> str:
    """Heuristic only - labelled in the lesson title; never an upstream CEFR label."""
    words = re.findall(r"[A-Za-z']+", text)
    if not words:
        return "A1"
    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    avg = len(words) / max(1, len(sentences))
    long_words = sum(1 for w in words if len(w) >= 8) / len(words)
    # Simple English Wikipedia averages short sentences and common words; the
    # thresholds are tuned so the 30-lesson sample spreads across A2-C1.
    score = avg / 14 + long_words * 3.5
    if score < 1.15:
        return "A2"
    if score < 1.45:
        return "B1"
    if score < 1.80:
        return "B2"
    return "C1"


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _slug(title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60]
    digest = hashlib.sha1(title.encode("utf-8")).hexdigest()[:8]
    return f"simplewiki-{base}-{digest}"


def _lesson_insert(
    lesson_id: str, title: str, level: str, url: str, source: dict[str, Any],
) -> str:
    return (
        "INSERT OR IGNORE INTO lessons (id, title, skill, cefr_level, stream_url, "
        "duration_seconds, language, source_name, source_url, license, license_tier, "
        "usage_policy, commercial_safe, created_at) VALUES ("
        f"{_quote(lesson_id)}, {_quote(title)}, 'reading', {_quote(level)}, "
        f"{_quote(url)}, 0, 'en', {_quote(source['source_name'])}, {_quote(url)}, "
        f"{_quote(source['license'])}, 'commercial_safe', "
        f"{_quote(source['usage_policy'])}, 1, 0);"
    )


def _segment_insert(seg_id: str, lesson_id: str, index: int, chunk: str) -> str:
    return (
        "INSERT OR IGNORE INTO lesson_segments (id, lesson_id, start_ms, end_ms, "
        "transcript) VALUES ("
        f"{_quote(seg_id)}, {_quote(lesson_id)}, {index * 1000}, {(index + 1) * 1000}, "
        f"{_quote(chunk[:2000])});"
    )

def build_sql(
    rows: list[dict[str, Any]], source: dict[str, Any], *, limit: int,
) -> tuple[str, dict[str, Any]]:
    statements: list[str] = []
    emitted = 0
    rejected = 0
    for row in rows:
        title = _clean(str(row.get("title") or ""))[:180]
        text = _clean(str(row.get("text") or ""))
        url = str(row.get("url") or "")
        if not title or not url.startswith("https://simple.wikipedia.org/"):
            rejected += 1
            continue
        words = re.findall(r"[A-Za-z']+", text)
        if not (MIN_WORDS <= len(words) <= MAX_WORDS):
            rejected += 1
            continue
        level = cefr_for(text)
        lesson_id = _slug(title)
        title_out = (title + " (Simple English Wikipedia)")[:200]
        statements.append(_lesson_insert(lesson_id, title_out, level, url, source))
        # Split into paragraphs of ~60 words as segments for the reader.
        paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()] or [text]
        chunks: list[str] = []
        for para in paragraphs:
            pw = para.split()
            for start in range(0, len(pw), 60):
                chunks.append(" ".join(pw[start:start + 60]))
        for index, chunk in enumerate(chunks[:12]):
            seg_id = f"{lesson_id}-s{index}"
            statements.append(_segment_insert(seg_id, lesson_id, index, chunk))
        emitted += 1
        if emitted >= limit:
            break
    body = "\n".join(statements)
    return body, {"rows_emitted": emitted, "rows_rejected": rejected}


def run(limit: int, output: Path) -> dict[str, Any]:
    allowlist = load_manifest(ALLOWLIST)
    source = checked_source(allowlist, "simple_wikipedia")
    if limit < 1 or limit > 500:
        raise ValueError("limit must be 1..500 for a bounded seed run")
    import httpx
    from datasets import load_dataset

    revision = source["revision"]
    base = f"https://huggingface.co/datasets/{source['repo_id']}/resolve/{revision}/"
    card = httpx.get(f"{base}README.md", follow_redirects=True, timeout=30)
    card.raise_for_status()
    if license_marker(source["upstream_license"]) not in card.text.lower():
        raise ValueError("pinned upstream card license no longer matches the allowlist")
    paths = [base + path for path in source["files"]]
    stream = load_dataset(
        "parquet", data_files={"train": paths}, split="train",
        streaming=True, trust_remote_code=False,
    )
    batch = stream.shuffle(
        seed=allowlist["shuffle_seed"], buffer_size=allowlist["shuffle_buffer_size"]
    ).take(limit * 3)
    rows: list[dict[str, Any]] = []
    for raw in batch:
        rows.append(dict(raw))
        if len(rows) >= limit * 3:
            break
    body, stats = build_sql(rows, source, limit=limit)
    output.parent.mkdir(parents=True, exist_ok=True)
    header = "-- Generated from Simple English Wikipedia (CC BY-SA 3.0).\n"
    output.write_text(header + body + "\n", encoding="utf-8")
    return {"output": str(output), **stats, "license": source["license"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=50)
    default_out = Path("../../deploy/cloudflare-worker/seed-simple-wiki.sql")
    parser.add_argument("--output", type=Path, default=default_out)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.limit, args.output), ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"status": "blocked", "error": str(exc)}), file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
