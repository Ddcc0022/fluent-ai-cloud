"""Database contract for indexing cloud-side; no local DB connection is made here."""

from __future__ import annotations

from typing import Protocol


class RagIndexSink(Protocol):
    """Server-side transaction adapter. Callers provide vectors and license provenance."""

    def upsert_chunks(self, rows: list[dict[str, object]]) -> int: ...


def pgvector_sql() -> str:
    """Reference schema for a cloud migration owner; not executed by this package."""
    return """
    CREATE TABLE IF NOT EXISTS document_chunks (
      id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
      chunk_id TEXT UNIQUE NOT NULL,
      source_name TEXT NOT NULL,
      source_url TEXT NOT NULL,
      license TEXT NOT NULL,
      license_tier TEXT NOT NULL,
      usage_policy TEXT NOT NULL,
      commercial_safe BOOLEAN NOT NULL,
      text TEXT NOT NULL,
      tsvector_content TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
      embedding VECTOR(1024) NOT NULL,
      UNIQUE (license_tier, usage_policy, commercial_safe)
    );
    CREATE INDEX IF NOT EXISTS document_chunks_tsv ON document_chunks USING GIN(tsvector_content);
    CREATE INDEX IF NOT EXISTS document_chunks_embedding
      ON document_chunks USING hnsw (embedding vector_cosine_ops);
    """
