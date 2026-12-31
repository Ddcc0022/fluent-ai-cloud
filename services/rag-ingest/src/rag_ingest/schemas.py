"""Pydantic v2 contracts shared by the RAG HTTP and adapter boundaries."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_QUERY_CHARACTERS = 4_000
CHUNK_TOKENS = 512
CHUNK_OVERLAP_TOKENS = 64
EMBEDDING_DIMENSIONS = 1024
HYBRID_CANDIDATES = 20
MAX_TOP_K = 5
MAX_RRF_SCORE = 2 / 61


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LicenseTier(StrEnum):
    COMMERCIAL_SAFE = "commercial_safe"
    VERIFY_COMMERCIAL = "verify_commercial"
    RESEARCH_NON_COMMERCIAL = "research_non_commercial"


class Scope(StrEnum):
    LESSON_ONLY = "lesson_only"
    USER_DOCS = "user_docs"
    GLOBAL_KNOWLEDGE = "global_knowledge"


class LogicalNamespace(StrEnum):
    PUBLIC = "public"
    USER = "user"
    RESEARCH_ONLY = "research_only"


class AllowedMime(StrEnum):
    PDF = "application/pdf"
    DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    HTML = "text/html"
    TXT = "text/plain"
    PNG = "image/png"
    JPEG = "image/jpeg"
    WEBP = "image/webp"
    MP3 = "audio/mpeg"
    WAV = "audio/wav"


class ErrorCode(StrEnum):
    SENSITIVE_DATA_REJECTED = "sensitive_data_rejected"
    UNSAFE_OR_UNSUPPORTED_FILE = "unsafe_or_unsupported_file"
    FILE_TYPE_MISMATCH = "file_type_mismatch"
    FILE_TOO_LARGE = "file_too_large"
    INVALID_REQUEST = "invalid_request"
    REQUEST_NOT_FOUND = "request_not_found"
    BUCKET_QUOTA_REACHED = "bucket_quota_reached"
    STORAGE_UNAVAILABLE = "storage_unavailable"
    RETRIEVAL_NOT_READY = "retrieval_not_ready"
    RETRIEVAL_TIMEOUT = "retrieval_timeout"
    RETRIEVAL_BACKEND_ERROR = "retrieval_backend_error"
    HTTP_ERROR = "http_error"
    INTERNAL_ERROR = "internal_error"


class ErrorDetail(StrictModel):
    code: ErrorCode
    message: Annotated[str, Field(max_length=300)]
    request_id: str
    details: dict[str, str | int] | None = None


class ErrorEnvelope(StrictModel):
    error: ErrorDetail


class ObjectPolicy(StrictModel):
    bucket: Literal["private-user-documents"] = "private-user-documents"
    key: str = Field(max_length=300)
    required_headers: dict[str, str]
    max_expires_in_seconds: int = Field(ge=60, le=900)
    ttl_seconds: int = Field(ge=60, le=86_400)
    max_object_bytes: int = Field(gt=0, le=MAX_UPLOAD_BYTES)


class UploadContractRequest(StrictModel):
    filename: str = Field(min_length=1, max_length=255)
    mime_type: str
    size_bytes: int = Field(gt=0, le=MAX_UPLOAD_BYTES)


class UploadContractResponse(StrictModel):
    upload_id: UUID
    object_policy: ObjectPolicy
    expires_at: datetime
    expires_in_seconds: int = Field(ge=60, le=900)


class Citation(StrictModel):
    document_id: UUID
    chunk_id: UUID
    filename: str
    page_number: int | None = Field(default=None, ge=1)
    heading: str | None = None


class TenantContext(StrictModel):
    """Server-derived authorization context; never model these fields in an HTTP request."""

    user_id: UUID
    tenant_id: UUID
    allowed_license_tiers: frozenset[LicenseTier] = frozenset({LicenseTier.COMMERCIAL_SAFE})
    allow_research_tier: bool = False

    @model_validator(mode="after")
    def check_research_opt_in(self) -> TenantContext:
        if (
            LicenseTier.RESEARCH_NON_COMMERCIAL in self.allowed_license_tiers
            and not self.allow_research_tier
        ):
            raise ValueError("research_non_commercial requires explicit allow_research_tier")
        return self


TierFilter = Annotated[frozenset[LicenseTier], Field(min_length=1, max_length=3)]


class HybridSearchRequest(StrictModel):
    query: str = Field(min_length=1, max_length=MAX_QUERY_CHARACTERS)
    scope: Scope
    top_k: Annotated[int, Field(ge=1, le=MAX_TOP_K)] = MAX_TOP_K

    @model_validator(mode="after")
    def reject_blank_query(self) -> HybridSearchRequest:
        if not self.query.strip():
            raise ValueError("query must not be blank")
        return self


class ChunkCandidate(StrictModel):
    chunk_id: UUID
    document_id: UUID
    owner_id: UUID | None = None
    tenant_id: UUID | None = None
    namespace: str
    scope: Scope
    visibility: Literal["public", "private"]
    license_tier: LicenseTier
    commercial_safe: bool
    content: str = Field(min_length=1, max_length=20_000)
    citation: Citation
    vector_score: float | None = Field(default=None, ge=0, le=1)


class ChunkHit(StrictModel):
    chunk_id: UUID
    document_id: UUID
    content: str
    citation: Citation
    license_tier: LicenseTier
    score: float = Field(ge=0, le=MAX_RRF_SCORE)


class HybridSearchResponse(StrictModel):
    """`rank_score` is RRF only; semantic score acceptance is guarded before external exposure."""

    hits: Annotated[list[ChunkHit], Field(max_length=MAX_TOP_K)]
    candidates_considered: Annotated[int, Field(ge=0, le=HYBRID_CANDIDATES)]
    reranked: bool = False


class RerankedHit(StrictModel):
    chunk_id: UUID
    document_id: UUID
    semantic_rank: Annotated[int, Field(ge=1, le=HYBRID_CANDIDATES)]
    content: str
    citation: Citation
    license_tier: LicenseTier


class RerankedSearchResponse(StrictModel):
    hits: Annotated[list[RerankedHit], Field(max_length=MAX_TOP_K)]
    candidates_considered: Annotated[int, Field(ge=0, le=HYBRID_CANDIDATES)]
    reranked: bool = True


class RetrievalQuery(StrictModel):
    """Bound query for a SQL adapter. Identity/tier fields come only from TenantContext."""

    query: str
    scope: Scope
    user_id: UUID | None = None
    tenant_id: UUID | None = None
    license_tiers: TierFilter
    allow_research: bool = False
    namespace: Literal["public", "user", "research_only"] | None = None
    limit: Annotated[int, Field(ge=1, le=HYBRID_CANDIDATES)] = HYBRID_CANDIDATES

    def vector_arguments(self) -> dict[str, object]:
        # The SQL adapter binds :embedding to its 1024-dimensional query vector, not JSON text.
        return {
            "query": self.query,
            "limit": self.limit,
            "scope": self.scope.value,
            "user_id": self.user_id,
            "tenant_id": self.tenant_id,
            "license_tiers": sorted(tier.value for tier in self.license_tiers),
            "namespace": self.namespace,
        }


class HybridRetrievalAdapter:
    """Dense pgvector + text tsvector adapter contract; no driver or credentials are bundled."""

    async def vector_candidates(
        self, query: RetrievalQuery, embedding: list[float]
    ) -> list[ChunkCandidate]:
        raise NotImplementedError

    async def text_candidates(self, query: RetrievalQuery) -> list[ChunkCandidate]:
        raise NotImplementedError


# Versioned integration seams owned by the consuming API. They do not enable a provider.
class WritingDeepGradePort:
    async def grade(self, text: str) -> dict[str, object]:
        raise NotImplementedError


class LanguageToolPort:
    async def check(
        self, text: str, *, language: Literal["en-US", "en-GB"]
    ) -> list[dict[str, object]]:
        raise NotImplementedError
