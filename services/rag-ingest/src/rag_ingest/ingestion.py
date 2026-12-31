"""Cloud-only ingestion contracts. Structural upload parsers are integration points, not stubs."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .chunker import ChunkDraft, chunk_markdown
from .schemas import EMBEDDING_DIMENSIONS, LicenseTier


class ParserPort(Protocol):
    async def parse(self, *, object_key: str, filename: str, mime_type: str) -> str:
        """Stream/in-memory Docling extraction to Markdown. Return no HTML or download URLs."""


class EmbeddingBatchPort(Protocol):
    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Use remote free compute/batch embeddings, never download weights to request devices."""


class StagedObjectStore(Protocol):
    async def delete(self, *, key: str, upload_id: UUID) -> None:
        """Remove the original and transient derivative after the final cloud commit/rollback."""


class IngestionFailure(RuntimeError):
    pass


class DocumentChunkRecord:
    """Shape expected by the SQL writer; the actual durable store is a separate adapter."""

    def __init__(
        self,
        *,
        upload_id: UUID,
        owner_id: UUID,
        tenant_id: UUID,
        filename: str,
        license_tier: LicenseTier,
        draft: ChunkDraft,
        embedding: list[float],
    ):
        self.upload_id = upload_id
        self.owner_id = owner_id
        self.tenant_id = tenant_id
        self.filename = filename
        self.license_tier = license_tier
        self.draft = draft
        self.embedding = embedding


async def ingest_markdown_in_memory(
    *,
    markdown: str,
    filename: str,
    upload_id: UUID,
    owner_id: UUID,
    tenant_id: UUID,
    license_tier: LicenseTier,
    embedder: EmbeddingBatchPort,
    cleanup: StagedObjectStore,
    object_key: str,
    page_number: int | None = None,
    commercial_safe: bool = False,
) -> list[DocumentChunkRecord]:
    """One retry-safe invocation; durable queue/commit is intentionally outside this seam."""
    try:
        if license_tier is not LicenseTier.COMMERCIAL_SAFE and commercial_safe:
            raise IngestionFailure("Only a commercial_safe tier may set commercial_safe=true")
        drafts = chunk_markdown(markdown, filename=filename, page_number=page_number)
        if drafts:
            try:
                vectors = await embedder.embed_documents([draft.content for draft in drafts])
            except Exception as error:
                raise IngestionFailure(
                    "embedding batch failed; ingestion must be retried"
                ) from error
        else:
            vectors = []
        if len(vectors) != len(drafts) or any(
            len(vector) != EMBEDDING_DIMENSIONS for vector in vectors
        ):
            raise IngestionFailure("embedding batch must be 1024-dimensional and align with chunks")
        return [
            DocumentChunkRecord(
                upload_id=upload_id,
                owner_id=owner_id,
                tenant_id=tenant_id,
                filename=filename,
                license_tier=license_tier,
                draft=draft,
                embedding=vector,
            )
            for draft, vector in zip(drafts, vectors, strict=True)
        ]
    finally:
        try:
            await cleanup.delete(key=object_key, upload_id=upload_id)
        except Exception as error:
            raise IngestionFailure("transient object cleanup failed and must be retried") from error
