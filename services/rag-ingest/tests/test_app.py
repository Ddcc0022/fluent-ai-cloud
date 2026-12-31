"""HTTP contract tests with injected identity, fakes and synthetic text only."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from rag_ingest.app import create_app
from rag_ingest.retriever import HybridRetriever, RetrievalUnavailable
from rag_ingest.schemas import (
    EMBEDDING_DIMENSIONS,
    ChunkCandidate,
    Citation,
    HybridSearchRequest,
    HybridSearchResponse,
    LicenseTier,
    Scope,
    TenantContext,
)
from rag_ingest.uploads import PresignPort

USER = UUID("00000000-0000-0000-0000-000000000001")
TENANT = UUID("00000000-0000-0000-0000-000000000011")
DOC = UUID("00000000-0000-0000-0000-000000000021")
CHUNK = UUID("00000000-0000-0000-0000-000000000031")


async def tenant_from_bearer(token: str | None) -> TenantContext:
    if token != "Bearer synthetic-test-token":
        if token is None:
            raise PermissionError("missing")
        raise PermissionError("unexpected")
    return TenantContext(user_id=USER, tenant_id=TENANT)


class Signer:
    def __init__(self):
        self.urls = []

    async def sign_put(self, policy, *, content_type):
        self.urls.append("https://r2.invalid/private-put")
        return self.urls[-1]


class Quota:
    def ensure_available(self, incoming_bytes: int) -> None:
        assert incoming_bytes > 0


class Adapter:
    async def vector_candidates(self, query, embedding):
        return []

    async def text_candidates(self, query):
        return []
        raise AssertionError("not reached")


class Embedder:
    async def embed_query(self, text: str) -> list[float]:
        return [0.0] * EMBEDDING_DIMENSIONS


class Backend:
    async def text_candidates(self, query):
        raise TimeoutError("synthetic backend timeout")


@pytest.fixture
def wire():
    signer = Signer()
    app = create_app(
        authenticate=tenant_from_bearer,
        presign=PresignPort(signer, Quota()),
        retrieve=None,
    )
    return TestClient(app), signer


def test_health_and_unconfigured_retrieval_are_honest(wire):
    client, _ = wire
    assert client.get("/healthz").json() == {"status": "ok"}
    ready = client.get("/readyz")
    assert ready.json() == {
        "status": "ready",
        "retrieval_adapter": "unconfigured",
        "cloud_only": True,
    }
    body = client.post(
        "/v1/rag/query",
        headers={"Authorization": "Bearer synthetic-test-token"},
        json={"query": "synthetic search", "scope": "user_docs", "top_k": 5},
    )
    assert body.status_code == 503
    assert body.json()["error"]["code"] == "retrieval_not_ready"
    assert body.json()["error"]["request_id"] == body.headers["X-Request-ID"]
    assert body.headers["Cache-Control"] == "no-store"


def test_authentication_is_required_and_never_echoed(wire):
    client, _ = wire
    response = client.post(
        "/v1/rag/query", json={"query": "synthetic", "scope": "lesson_only", "top_k": 5}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_request"
    assert set(response.json()["error"]) == {"code", "message", "request_id"}
    assert "synthetic-test-token" not in response.text


def test_presigned_upload_returns_metadata_without_url_or_credentials(wire):
    client, signer = wire
    response = client.post(
        "/v1/uploads/presign",
        headers={"Authorization": "Bearer synthetic-test-token"},
        json={"filename": "lesson.txt", "mime_type": "text/plain", "size_bytes": 100},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["object_policy"]["bucket"] == "private-user-documents"
    assert data["object_policy"]["key"].startswith(
        f"private/users/{USER}/tenants/{TENANT}/uploads/"
    )
    assert data["expires_in_seconds"] == 900
    assert signer.urls and signer.urls[0] not in response.text
    assert "url" not in data and "credentials" not in data


@pytest.mark.parametrize(
    ("payload", "status", "code"),
    [
        (
            {"filename": "lesson.txt", "mime_type": "text/plain", "size_bytes": 26214401},
            422,
            "invalid_request",
        ),
        (
            {"filename": "lesson.svg", "mime_type": "image/svg+xml", "size_bytes": 10},
            415,
            "unsafe_or_unsupported_file",
        ),
        (
            {"filename": "lesson.txt", "mime_type": "text/plain", "size_bytes": 0},
            422,
            "invalid_request",
        ),
        (
            {
                "filename": "lesson.txt",
                "mime_type": "text/plain",
                "size_bytes": 10,
                "user_id": str(USER),
            },
            422,
            "invalid_request",
        ),
    ],
)
def test_bad_upload_request_returns_validation_envelope_without_echoing_body(
    wire, payload, status, code
):
    client, _ = wire
    response = client.post(
        "/v1/uploads/presign",
        headers={"Authorization": "Bearer synthetic-test-token"},
        json=payload,
    )
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "payload" not in response.text
    assert response.headers["X-Request-ID"] == response.json()["error"]["request_id"]


@pytest.mark.parametrize(
    "payload",
    [
        {"query": "synthetic", "scope": "lesson_only", "top_k": 6},
        {"query": "synthetic", "scope": "lesson_only", "top_k": 0},
        {"query": "synthetic", "scope": "lesson_only", "user_id": str(USER)},
        {"query": " ", "scope": "lesson_only"},
        {"query": "synthetic", "scope": "not_a_scope"},
    ],
)
def test_query_limits_and_server_owned_scope_are_enforced(wire, payload):
    client, _ = wire
    response = client.post(
        "/v1/rag/query",
        headers={"Authorization": "Bearer synthetic-test-token"},
        json=payload,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


def test_configured_fake_retriever_uses_explicit_bearer_context_and_citation_only():
    async def retrieve(request: HybridSearchRequest, tenant: TenantContext) -> HybridSearchResponse:
        assert tenant.user_id == USER and request.scope is Scope.USER_DOCS
        chunk = ChunkCandidate(
            chunk_id=CHUNK,
            document_id=DOC,
            owner_id=tenant.user_id,
            tenant_id=tenant.tenant_id,
            namespace="user",
            scope=request.scope,
            visibility="private",
            license_tier=LicenseTier.COMMERCIAL_SAFE,
            commercial_safe=True,
            content="synthetic cited chunk",
            citation=Citation(
                document_id=DOC, chunk_id=CHUNK, filename="lesson.txt", page_number=1
            ),
        )
        hybrid = HybridRetriever(Adapter(), Embedder())  # a fake, no SQL or model call
        response = await hybrid.search(request, tenant)
        assert response.hits == []  # adapter's empty result; test only checks auth wiring below

        async def with_chunk(query, embedding):
            return [chunk]

        class WithChunk(Adapter):
            async def text_candidates(self, query):
                return [chunk]

        hybrid = HybridRetriever(WithChunk(), Embedder())
        return await hybrid.search(request, tenant)

    app = create_app(
        authenticate=tenant_from_bearer,
        retrieve=retrieve,
        retrieval_adapter="synthetic test fake",
    )
    client = TestClient(app)
    response = client.post(
        "/v1/rag/query",
        headers={"Authorization": "Bearer synthetic-test-token"},
        json={"query": "synthetic", "scope": "user_docs", "top_k": 5},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["hits"][0]["chunk_id"] == str(CHUNK)
    assert data["hits"][0]["content"] == "synthetic cited chunk"
    assert data["hits"][0]["citation"] == {
        "document_id": str(DOC),
        "chunk_id": str(CHUNK),
        "filename": "lesson.txt",
        "page_number": 1,
    }
    assert data["hits"][0]["license_tier"] == "commercial_safe"
    assert data["reranked"] is False


def test_unknown_route_uses_stable_envelope():
    client = TestClient(create_app(authenticate=tenant_from_bearer))
    response = client.get("/not-a-route")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "request_not_found"
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]


def test_backend_errors_are_normalized():
    async def retrieve(request, ctx):
        raise RetrievalUnavailable("hybrid retrieval has not been configured")

    client = TestClient(create_app(authenticate=tenant_from_bearer, retrieve=retrieve))
    response = client.post(
        "/v1/rag/query",
        headers={"Authorization": "Bearer synthetic-test-token"},
        json={"query": "synthetic", "scope": "lesson_only"},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "retrieval_not_ready"
    assert set(response.json()["error"]) == {"code", "message", "request_id"}
