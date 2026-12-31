from __future__ import annotations

import json

import pytest

from ai_corpus.batch_rag_indexer import pgvector_sql
from ai_corpus.chatml import chatml_row, jsonl_bytes
from ai_corpus.chunking import chunk_tokens
from ai_corpus.manifest import load_manifest
from ai_corpus.stream_processor import clean_text, content_digest
from tests.fixtures import METADATA, TEXT


def test_prompt_3_manifest_has_parquet_only_lists_and_linux_filter() -> None:
    manifest = load_manifest()
    assert manifest["datasets_min_version"] == ">=4.0.0"
    assert manifest["parquet_row_group_rows"] == 50_000
    assert manifest["parquet_compression"] == "zstd"
    assert manifest["chunk_tokens"] == 512
    assert manifest["chunk_overlap_tokens"] == 64
    names = {entry["name"] for group in manifest["groups"].values() for entry in group}
    assert {
        "fineweb_edu",
        "wikipedia",
        "cosmopedia",
        "wildchat_1m",
        "ultrachat_200k",
        "oasst2",
        "mathdial",
        "tulu3_mixture",
        "c4_200m_grammar",
        "smoltalk",
        "common_crawl_warc",
    } <= names
    assert all(
        not str(f).endswith(".py")
        for group in manifest["groups"].values()
        for entry in group
        for f in entry.get("input_files", [])
    )


def test_content_filters_and_sha256_dedup() -> None:
    assert clean_text("x" * 49) is None
    assert "  " not in (clean_text("a  ".join(["valid"] * 20)) or "")
    digest = content_digest(TEXT)
    assert len(digest) == 64
    assert clean_text(TEXT) == TEXT


def test_chatml_has_roles_and_jsonl_roundtrips() -> None:
    row = chatml_row(
        [{"role": "user", "content": "Question"}, {"role": "assistant", "content": "Answer"}],
        **METADATA,
    )
    lines = jsonl_bytes([row]).decode().splitlines()
    parsed = json.loads(lines[0])
    assert parsed["messages"][0]["role"] == "user"
    assert parsed["metadata"]["license_tier"] == "commercial_safe"
    with pytest.raises(ValueError):
        chatml_row([{"role": "system; drop", "content": "not allowed"}])


def test_chunk_overlap_is_exact() -> None:
    tokens = [str(i) for i in range(513)]
    chunks = chunk_tokens(tokens, size=512, overlap=64)
    assert [len(chunk) for chunk in chunks] == [512, 65]
    assert chunks[1][0] == chunks[0][-64]
    with pytest.raises(ValueError):
        chunk_tokens(tokens, overlap=512)


def test_pgvector_contract_mentions_public_license_fields_and_hnsw() -> None:
    sql = pgvector_sql()
    assert "VECTOR(1024)" in sql
    assert "USING GIN" in sql and "USING hnsw" in sql
    assert "license_tier" in sql and "commercial_safe" in sql
