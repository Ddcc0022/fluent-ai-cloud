"""Hybrid candidate adapter and policy guards for RRF then reranking."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from typing import Protocol
from uuid import UUID

from .schemas import (
    EMBEDDING_DIMENSIONS,
    HYBRID_CANDIDATES,
    ChunkCandidate,
    ChunkHit,
    HybridRetrievalAdapter,
    HybridSearchRequest,
    HybridSearchResponse,
    LicenseTier,
    LogicalNamespace,
    RerankedHit,
    RerankedSearchResponse,
    RetrievalQuery,
    Scope,
    TenantContext,
)

RRF_K = 60
VECTOR_WEIGHT = 1.0
TEXT_WEIGHT = 0.7


class RetrievalUnavailable(RuntimeError):
    pass


class RetrievalBackendError(RuntimeError):
    pass


class QueryEmbeddingPort(Protocol):
    def embed_query(self, text: str) -> Awaitable[list[float]]:
        """Must return 1024 values from the approved self-hosted/batch provider."""


class RerankPort(Protocol):
    def rerank(self, query: str, candidates: list[ChunkCandidate]) -> Awaitable[list[float]]:
        """Return scores aligned to candidates. Do not enable without a free model target."""


class HybridRetriever:
    def __init__(
        self,
        adapter: HybridRetrievalAdapter,
        embedder: QueryEmbeddingPort,
        reranker: RerankPort | None = None,
    ):
        self._adapter = adapter
        self._embedder = embedder
        self._reranker = reranker

    async def search(
        self,
        request: HybridSearchRequest,
        context: TenantContext,
        *,
        user_document_id: str | None = None,
    ) -> HybridSearchResponse | RerankedSearchResponse:
        query = build_retrieval_query(request, context)
        try:
            embedding = await self._embed_or_fail(request.query)
            validate_embedding(embedding)
        except Exception as error:
            if isinstance(error, RetrievalBackendError):
                raise
            raise RetrievalBackendError("query embedding contract failed") from error
        try:
            dense = await self._adapter.vector_candidates(query, embedding)
            lexical = await self._adapter.text_candidates(query)
        except Exception as error:
            raise RetrievalBackendError("hybrid query backend failed") from error

        allowed = allowed_candidates(request, context, user_document_id=user_document_id)
        dense_by_id = {chunk.chunk_id: chunk for chunk in dense if allowed(chunk)}
        lexical_by_id = {chunk.chunk_id: chunk for chunk in lexical if allowed(chunk)}
        # The adapter must apply owner/tier predicates in its query. This recheck is defense in
        # depth, not a substitute for PostgreSQL-side tenant filtering before dense score search.
        by_id = {**dense_by_id, **lexical_by_id}
        dense_order = list(
            dict.fromkeys(chunk.chunk_id for chunk in dense if chunk.chunk_id in by_id)
        )
        lexical_order = list(
            dict.fromkeys(chunk.chunk_id for chunk in lexical if chunk.chunk_id in by_id)
        )
        # Bound candidate materialization before reranking. Keep best scores from BOTH lists rather
        # than arbitrary slicing that could remove one of the two arms' shared candidates.
        ranked_ids = self._shortlist(by_id, dense_order, lexical_order)

        scores: Mapping[UUID, float] = {}
        reranked = False
        if self._reranker is not None and len(ranked_ids) > 1:
            try:
                values = await self._reranker.rerank(
                    request.query, [by_id[chunk_id] for chunk_id in ranked_ids]
                )
                if len(values) != len(ranked_ids) or any(
                    not isinstance(value, (int, float)) or isinstance(value, bool) or value != value
                    for value in values
                ):
                    raise ValueError("reranker returned invalid or mismatched score values")
            except Exception as error:
                raise RetrievalBackendError("reranking failed") from error
            scores = dict(zip(ranked_ids, values, strict=True))
            reranked = True
        else:
            scores = {
                chunk_id: rrf_score(chunk_id, dense_order, lexical_order) for chunk_id in ranked_ids
            }

        order = sorted(ranked_ids, key=lambda chunk_id: (-scores[chunk_id], str(chunk_id)))
        top_ids = order[: request.top_k]
        if reranked:
            return RerankedSearchResponse(
                hits=[
                    RerankedHit(
                        chunk_id=by_id[chunk_id].chunk_id,
                        document_id=by_id[chunk_id].document_id,
                        semantic_rank=position + 1,
                        content=by_id[chunk_id].content,
                        citation=by_id[chunk_id].citation,
                        license_tier=by_id[chunk_id].license_tier,
                    )
                    for position, chunk_id in enumerate(top_ids)
                ],
                candidates_considered=len(ranked_ids),
            )
        return HybridSearchResponse(
            hits=[
                ChunkHit(
                    chunk_id=by_id[chunk_id].chunk_id,
                    document_id=by_id[chunk_id].document_id,
                    score=scores[chunk_id],
                    content=by_id[chunk_id].content,
                    citation=by_id[chunk_id].citation,
                    license_tier=by_id[chunk_id].license_tier,
                )
                for chunk_id in top_ids
            ],
            candidates_considered=len(ranked_ids),
        )

    def _shortlist(
        self, by_id: dict[UUID, ChunkCandidate], dense_order: list[UUID], lexical_order: list[UUID]
    ) -> list[UUID]:
        # Ranked union wins at the cut-off. On ties both arms' candidates already contributed,
        # and the hard cap is the limited number of distinct candidates the repository returns.
        fused = sorted(
            by_id,
            key=lambda chunk_id: (-rrf_score(chunk_id, dense_order, lexical_order), str(chunk_id)),
        )
        return fused[:HYBRID_CANDIDATES]

    async def _embed_or_fail(self, query: str) -> list[float]:
        try:
            return await self._embedder.embed_query(query)
        except Exception as error:
            raise RetrievalBackendError("query embedding backend failed") from error


def build_retrieval_query(request: HybridSearchRequest, context: TenantContext) -> RetrievalQuery:
    # Policy is derived only from server authorization. A public query cannot implicitly reach
    # private or research storage even if a row is mislabeled as commercial-safe.
    requested_tiers = set(context.allowed_license_tiers) & {LicenseTier.COMMERCIAL_SAFE}
    namespace = LogicalNamespace.PUBLIC
    user_id: UUID | None = None
    tenant_id: UUID | None = None
    allow_research = False
    if context.allow_research_tier:
        requested_tiers.add(LicenseTier.RESEARCH_NON_COMMERCIAL)
        namespace = LogicalNamespace.RESEARCH_ONLY
        allow_research = True
    if request.scope is Scope.USER_DOCS:
        if not context.user_id or not context.tenant_id:
            raise ValueError("user_docs retrieval requires both an authenticated user and tenant")
        namespace = LogicalNamespace.USER
        user_id = context.user_id
        tenant_id = context.tenant_id
    return RetrievalQuery(
        query=request.query,
        scope=request.scope,
        user_id=user_id,
        tenant_id=tenant_id,
        license_tiers=requested_tiers,
        allow_research=allow_research,
        namespace=namespace.value,
    )


def allowed_candidates(
    request: HybridSearchRequest,
    context: TenantContext,
    *,
    user_document_id: str | None = None,
) -> Callable[[ChunkCandidate], bool]:
    def is_allowed(chunk: ChunkCandidate) -> bool:
        if (
            chunk.scope is not request.scope
            or chunk.license_tier not in context.allowed_license_tiers
        ):
            return False
        if (
            chunk.license_tier is not LicenseTier.COMMERCIAL_SAFE
            and not context.allow_research_tier
        ):
            return False
        if chunk.commercial_safe != (chunk.license_tier is LicenseTier.COMMERCIAL_SAFE):
            return False
        if chunk.citation.document_id != chunk.document_id:
            return False
        if request.scope is Scope.USER_DOCS:
            return (
                chunk.visibility == "private"
                and chunk.namespace == LogicalNamespace.USER.value
                and chunk.owner_id == context.user_id
                and chunk.tenant_id == context.tenant_id
                and (user_document_id is None or str(chunk.document_id) == user_document_id)
            )
        if chunk.visibility != "public":
            return False
        if context.allow_research_tier:
            return chunk.namespace == LogicalNamespace.RESEARCH_ONLY.value
        return chunk.namespace == LogicalNamespace.PUBLIC.value

    return is_allowed


def rrf_score(chunk_id: object, dense_order: list[object], lexical_order: list[object]) -> float:
    dense_rank = dense_order.index(chunk_id) + 1 if chunk_id in dense_order else None
    text_rank = lexical_order.index(chunk_id) + 1 if chunk_id in lexical_order else None
    dense = VECTOR_WEIGHT / (RRF_K + dense_rank) if dense_rank else 0.0
    lexical = TEXT_WEIGHT / (RRF_K + text_rank) if text_rank else 0.0
    return dense + lexical


def validate_embedding(embedding: list[float]) -> None:
    if len(embedding) != EMBEDDING_DIMENSIONS:
        raise ValueError("hybrid vector query requires exactly 1024 dimensions")
