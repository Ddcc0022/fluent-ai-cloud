"""Emit vocab_entries seed SQL from the Apache-2.0 CEFR word list on Hugging Face.

Source: Alex123321/english_cefr_dataset (columns: ud_word, ud_word_level, ud_word_pos).
The dataset carries no definitions, so every generated row uses an honest,
source-derived gloss ("noun · B2 (CEFR level from the source list)") marked with
usage_policy=cefr_level_only_gloss_pending rather than an invented meaning.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ID = "Alex123321/english_cefr_dataset"
REVISION = "e2516b8510460afa778fab0cb6ad328bcf8f9fd1"
FILE = "unified_dataset.csv"
LICENSE = "Apache-2.0"
SOURCE_URL = f"https://huggingface.co/datasets/{REPO_ID}/tree/{REVISION}"
USAGE_POLICY = "cefr_level_only_gloss_pending"
LEVELS = {"A1", "A2", "B1", "B2", "C1", "C2"}


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _clean_word(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip().lower()


def gloss(level: str, part_of_speech: str) -> str:
    pos = (part_of_speech or "word").strip().lower()[:24]
    return f"{pos} · {level} (CEFR level from the source list; dictionary gloss pending)"


def build_rows(raw_rows: list[dict[str, Any]], limit: int) -> tuple[list[dict[str, str]], int]:
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    skipped = 0
    for row in raw_rows:
        if len(out) >= limit:
            break
        word = _clean_word(str(row.get("ud_word") or ""))
        level = str(row.get("ud_word_level") or "").strip().upper()
        pos = str(row.get("ud_word_pos") or "").strip()
        if not word or len(word) > 120 or level not in LEVELS or word in seen:
            skipped += 1
            continue
        if not re.fullmatch(r"[a-z][a-z' -]*", word):
            skipped += 1
            continue
        seen.add(word)
        out.append({
            "id": f"cefr-{level.lower()}-{word.replace(chr(32), chr(45))}"[:120],
            "lemma": word, "level": level, "pos": pos,
            "definition": gloss(level, pos),
        })
    return out, skipped


def to_sql(rows: list[dict[str, str]], *, source_name: str) -> str:
    statements: list[str] = []
    for row in rows:
        definition = gloss(row["level"], row["pos"])
        statements.append(
            "INSERT OR IGNORE INTO vocab_entries (id, lemma, ipa, definition, audio_url, "
            "cefr_level, frequency_rank, source_name, source_url, license, license_tier, "
            "usage_policy, commercial_safe) VALUES ("
            f"{_quote(row['id'])}, {_quote(row['lemma'])}, NULL, {_quote(definition)}, NULL, "
            f"{_quote(row['level'])}, NULL, {_quote(source_name)}, {_quote(SOURCE_URL)}, "
            f"{_quote(LICENSE)}, 'commercial_safe', {_quote(USAGE_POLICY)}, 1);"
        )
    return "\n".join(statements)


def run(limit: int, output: Path) -> dict[str, Any]:
    if limit < 1 or limit > 20000:
        raise ValueError("limit must be 1..20000 for a bounded seed run")
    from datasets import load_dataset

    url = f"https://huggingface.co/datasets/{REPO_ID}/resolve/{REVISION}/{FILE}"
    stream = load_dataset("csv", data_files={"train": url}, split="train", streaming=True)
    # Stratify across CEFR levels so a 500-word deck is not skewed to one level.
    per_level = max(1, limit // len(LEVELS))
    buckets: dict[str, list[dict[str, Any]]] = {level: [] for level in LEVELS}
    scanned = 0
    for row in stream:
        scanned += 1
        level = str(row.get("ud_word_level") or "").strip().upper()
        if level in buckets and len(buckets[level]) < per_level:
            buckets[level].append(dict(row))
        if scanned >= limit * 60 or all(len(v) >= per_level for v in buckets.values()):
            break
    interleaved: list[dict[str, Any]] = []
    depth = 0
    while len(interleaved) < limit:
        added = False
        for level in sorted(LEVELS):
            if depth < len(buckets[level]) and len(interleaved) < limit:
                interleaved.append(buckets[level][depth])
                added = True
        if not added:
            break
        depth += 1
    rows, skipped = build_rows(interleaved, limit)
    body = to_sql(rows, source_name=REPO_ID)
    output.parent.mkdir(parents=True, exist_ok=True)
    header = "-- Generated from the Apache-2.0 CEFR word list on Hugging Face.\n"
    output.write_text(header + body + "\n", encoding="utf-8")
    return {"output": str(output), "rows_emitted": len(rows), "rows_skipped": skipped,
            "license": LICENSE}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=500)
    default_out = Path("../../deploy/cloudflare-worker/seed-cefr-vocab.sql")
    parser.add_argument("--output", type=Path, default=default_out)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.limit, args.output), ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"status": "blocked", "error": str(exc)}), file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
