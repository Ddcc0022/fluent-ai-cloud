"""In-memory hybrid candidate fakes; PostgreSQL and real BGE weights are out of scope."""

from uuid import UUID

import pytest

from rag_ingest.retriever import (
    HybridRetriever,
    RetrievalBackendError,
    build_retrieval_query,
    rrf_score,
    validate_embedding,
)
from rag_ingest.schemas import (
    EMBEDDING_DIMENSIONS,
    HYBRID_CANDIDATES,
    MAX_RRF_SCORE,
    MAX_TOP_K,
    ChunkCandidate,
    Citation,
    HybridRetrievalAdapter,
    HybridSearchRequest,
    HybridSearchResponse,
    LicenseTier,
    LogicalNamespace,
    RerankedSearchResponse,
    RetrievalQuery,
    Scope,
    TenantContext,
)

USER_A = UUID("00000000-0000-0000-0000-000000000001")
USER_B = UUID("00000000-0000-0000-0000-000000000002")
TENANT_A = UUID("00000000-0000-0000-0000-000000000011")
TENANT_B = UUID("00000000-0000-0000-0000-000000000012")
DOC_A = UUID("00000000-0000-0000-0000-000000000021")
DOC_B = UUID("00000000-0000-0000-0000-000000000022")


def candidate(
    number: int,
    *,
    scope: Scope = Scope.USER_DOCS,
    owner: UUID = USER_A,
    tenant: UUID = TENANT_A,
    tier: LicenseTier = LicenseTier.COMMERCIAL_SAFE,
    commercial_safe: bool | None = None,
    namespace: str = "user",
    visibility: str = "private",
    document: UUID = DOC_A,
) -> ChunkCandidate:
    chunk_id = UUID(f"00000000-0000-0000-0000-{number:012d}")
    return ChunkCandidate(
        chunk_id=chunk_id,
        document_id=document,
        owner_id=owner,
        tenant_id=tenant,
        namespace=namespace,
        scope=scope,
        visibility=visibility,
        license_tier=tier,
        commercial_safe=(tier == LicenseTier.COMMERCIAL_SAFE)
        if commercial_safe is None
        else commercial_safe,
        content=f"synthetic chunk {number}",
        citation=Citation(
            document_id=document,
            chunk_id=chunk_id,
            filename=f"lesson-{number}.md",
            page_number=number,
            heading=f"Heading {number}",
        ),
    )


class Embedder:
    def __init__(self, dimensions=EMBEDDING_DIMENSIONS):
        self.dimensions = dimensions

    async def embed_query(self, text: str) -> list[float]:
        assert text
        return [0.0] * self.dimensions


class Adapter(HybridRetrievalAdapter):
    def __init__(
        self, queries: list[RetrievalQuery], dense: list[ChunkCandidate], text: list[ChunkCandidate]
    ):
        self.queries = queries
        self.dense = dense
        self.text = text
        self.vector_arguments = None

    async def vector_candidates(
        self, query: RetrievalQuery, embedding: list[float]
    ) -> list[ChunkCandidate]:
        self.vector_arguments = (query, embedding)
        return self.dense

    async def text_candidates(self, query: RetrievalQuery) -> list[ChunkCandidate]:
        self.queries.append(query)
        return self.text


class Reranker:
    def __init__(self, values=None, error=None):
        self.values = values
        self.error = error
        self.queries = []

    async def rerank(self, query: str, candidates: list[ChunkCandidate]) -> list[float]:
        self.queries.append((query, candidates))
        if self.error is not None:
            raise self.error
        return (
            list(self.values)
            if self.values is not None
            else [float(i) for i in range(len(candidates))]
        )


@pytest.mark.asyncio
async def test_hybrid_returns_rrf_only_from_requester_owned_commercial_chunks_and_citations():
    shared = candidate(1)
    lexical_only = candidate(2)
    rival = candidate(3, owner=USER_B, tenant=TENANT_B, document=DOC_B)
    research = candidate(4, tier=LicenseTier.RESEARCH_NON_COMMERCIAL, commercial_safe=True)
    wrong_namespace = candidate(5, namespace=LogicalNamespace.PUBLIC.value)
    wrong_scope = candidate(6, scope=Scope.LESSON_ONLY)
    wrong_page = candidate(7)
    wrong_page = wrong_page.model_copy(
        update={"citation": wrong_page.citation.model_copy(update={"page_number": 999})}
    )
    adapter = Adapter(
        [],
        [shared, rival, research, wrong_namespace, wrong_scope],
        [lexical_only, research, shared],
    )
    request = HybridSearchRequest(
        query="synthetic vocabulary question", scope=Scope.USER_DOCS, top_k=5
    )
    response = await HybridRetriever(adapter, Embedder()).search(
        request, TenantContext(user_id=USER_A, tenant_id=TENANT_A)
    )
    assert isinstance(response, HybridSearchResponse)
    assert [hit.chunk_id for hit in response.hits] == [shared.chunk_id, lexical_only.chunk_id]
    assert response.candidates_considered == 2
    assert not response.reranked
    assert all(hit.citation.document_id == hit.document_id == DOC_A for hit in response.hits)
    assert all(hit.license_tier is LicenseTier.COMMERCIAL_SAFE for hit in response.hits)
    assert "synthetic chunk 1" in response.hits[0].content
    assert set(response.model_dump()) == {"hits", "candidates_considered", "reranked"}

    query = adapter.queries[0]
    assert query.user_id == USER_A and query.tenant_id == TENANT_A
    assert query.namespace == LogicalNamespace.USER.value and query.scope is Scope.USER_DOCS
    assert query.license_tiers == frozenset({LicenseTier.COMMERCIAL_SAFE})
    assert query.vector_arguments()["limit"] == HYBRID_CANDIDATES
    assert adapter.vector_arguments == (query, [0.0] * EMBEDDING_DIMENSIONS)


@pytest.mark.asyncio
async def test_public_query_defaults_commercial_safe_and_cannot_reach_research():
    public = candidate(
        1, scope=Scope.LESSON_ONLY, owner=None, tenant=None, namespace="public", visibility="public"
    )
    research = candidate(
        2,
        scope=Scope.LESSON_ONLY,
        owner=None,
        tenant=None,
        tier=LicenseTier.RESEARCH_NON_COMMERCIAL,
        namespace="research_only",
        visibility="public",
    )
    hybrid = HybridRetriever(Adapter([], [public, research], [public]), Embedder())
    request = HybridSearchRequest(query="synthetic", scope=Scope.LESSON_ONLY)
    ctx = TenantContext(user_id=USER_A, tenant_id=TENANT_A)
    response = await hybrid.search(request, ctx)
    assert {hit.chunk_id for hit in response.hits} == {public.chunk_id}
    assert response.hits[0].citation.filename == "lesson-1.md"
    query = build_retrieval_query(request, ctx)
    assert query.license_tiers == frozenset({LicenseTier.COMMERCIAL_SAFE})
    assert query.namespace == LogicalNamespace.PUBLIC.value
    assert query.user_id is None and query.tenant_id is None and not query.allow_research
    assert query.vector_arguments()["license_tiers"] == ["commercial_safe"]


@pytest.mark.asyncio
async def test_research_is_opt_in_and_kept_in_research_namespace():
    research = candidate(
        1,
        scope=Scope.GLOBAL_KNOWLEDGE,
        owner=None,
        tenant=None,
        tier=LicenseTier.RESEARCH_NON_COMMERCIAL,
        namespace=LogicalNamespace.RESEARCH_ONLY.value,
        visibility="public",
    )
    hybrid = HybridRetriever(Adapter([], [research], [research]), Embedder())
    request = HybridSearchRequest(query="synthetic", scope=Scope.GLOBAL_KNOWLEDGE)
    ctx = TenantContext(
        user_id=USER_A,
        tenant_id=TENANT_A,
        allowed_license_tiers=frozenset(
            {LicenseTier.COMMERCIAL_SAFE, LicenseTier.RESEARCH_NON_COMMERCIAL}
        ),
        allow_research_tier=True,
    )
    response = await hybrid.search(request, ctx)
    assert response.hits and response.hits[0].chunk_id == research.chunk_id
    query = build_retrieval_query(request, ctx)
    assert query.namespace == LogicalNamespace.RESEARCH_ONLY.value
    assert query.license_tiers == frozenset(
        {LicenseTier.COMMERCIAL_SAFE, LicenseTier.RESEARCH_NON_COMMERCIAL}
    )
    assert query.allow_research and query.user_id is None and query.tenant_id is None
    try:
        TenantContext(
            user_id=USER_A,
            tenant_id=TENANT_A,
            allowed_license_tiers=frozenset({LicenseTier.RESEARCH_NON_COMMERCIAL}),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("research must be explicitly opted in")


@pytest.mark.asyncio
async def test_hard_20_candidate_cap_then_rerank_then_hard_5_never_exposes_rrf_or_spans_ranks():
    chunks = [candidate(i) for i in range(1, 25)]
    order = [chunk.chunk_id for chunk in chunks]
    reranker = Reranker(values=[float(i) for i in reversed(range(1, HYBRID_CANDIDATES + 1))])
    retriever = HybridRetriever(Adapter([], chunks, list(reversed(chunks))), Embedder(), reranker)
    request = HybridSearchRequest(query="synthetic", scope=Scope.USER_DOCS, top_k=MAX_TOP_K)
    response = await retriever.search(request, TenantContext(user_id=USER_A, tenant_id=TENANT_A))
    assert isinstance(response, RerankedSearchResponse)
    assert response.reranked and len(response.hits) == MAX_TOP_K
    assert response.candidates_considered == HYBRID_CANDIDATES and len(response.hits) == MAX_TOP_K
    assert len(reranker.queries[0][1]) == HYBRID_CANDIDATES
    assert [hit.semantic_rank for hit in response.hits] == [1, 2, 3, 4, 5]
    assert response.hits[0].chunk_id == chunks[0].chunk_id
    assert "score" not in response.model_dump()["hits"][0]
    results = [rrf_score(chunk_id, order, list(reversed(order))) for chunk_id in order]
    assert max(results) <= MAX_RRF_SCORE and min(results) > 0
    assert max(results) < 2 / 60


@pytest.mark.asyncio
async def test_reranker_failure_is_an_explicit_backend_failure_not_unranked_success():
    chunks = [candidate(1), candidate(2)]
    retriever = HybridRetriever(
        Adapter([], chunks, chunks),
        Embedder(),
        Reranker(error=TimeoutError("synthetic timeout")),
    )
    with pytest.raises(RetrievalBackendError):
        await retriever.search(
            HybridSearchRequest(query="synthetic", scope=Scope.USER_DOCS),
            TenantContext(user_id=USER_A, tenant_id=TENANT_A),
        )


@pytest.mark.asyncio
async def test_embedding_dimension_is_1024_after_model_and_scope_checks():
    assert EMBEDDING_DIMENSIONS == 1024
    validate_embedding([0.0] * EMBEDDING_DIMENSIONS)
    try:
        validate_embedding([0.0])
    except ValueError:
        pass
    else:
        raise AssertionError("wrong-size vector must fail")
    adapter = Adapter([], [], [])
    retriever = HybridRetriever(adapter, Embedder(1536))
    with pytest.raises(RetrievalBackendError):
        await retriever.search(
            HybridSearchRequest(query="synthetic", scope=Scope.USER_DOCS),
            TenantContext(user_id=USER_A, tenant_id=TENANT_A),
        )
    assert not adapter.queries


@pytest.mark.asyncio
async def test_mismatched_rerank_scores_fail_closed():
    chunks = [candidate(i) for i in (1, 2)]
    retriever = HybridRetriever(Adapter([], chunks, chunks), Embedder(), Reranker(values=[1.0]))
    with pytest.raises(RetrievalBackendError):
        await retriever.search(
            HybridSearchRequest(query="synthetic", scope=Scope.USER_DOCS),
            TenantContext(user_id=USER_A, tenant_id=TENANT_A),
        )
