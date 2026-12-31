"""Isolated FastAPI surface: no credentials, download URLs, storage calls or model loading."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .retriever import HybridRetriever, RetrievalBackendError, RetrievalUnavailable
from .schemas import (
    ErrorCode,
    ErrorDetail,
    ErrorEnvelope,
    HybridSearchRequest,
    HybridSearchResponse,
    RerankedSearchResponse,
    TenantContext,
    UploadContractRequest,
    UploadContractResponse,
)
from .uploads import PresignPort, StorageUnavailable, UploadRejected


class ServiceError(Exception):
    def __init__(self, status_code: int, code: ErrorCode, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


Authenticate = Callable[[str | None], Awaitable[TenantContext]]
Retrieval = Callable[
    [HybridSearchRequest, TenantContext],
    Awaitable[HybridSearchResponse | RerankedSearchResponse],
]


def _error(request: Request, status: int, code: ErrorCode, message: str) -> JSONResponse:
    payload = ErrorEnvelope(
        error=ErrorDetail(code=code, message=message, request_id=request.state.request_id)
    )
    return JSONResponse(
        status_code=status,
        content=payload.model_dump(mode="json", exclude_none=True),
        headers={"X-Request-ID": request.state.request_id, "Cache-Control": "no-store"},
    )


def create_app(
    *,
    authenticate: Authenticate,
    presign: PresignPort | None = None,
    retrieve: Retrieval | None = None,
    retrieval_adapter: str = "unconfigured",
) -> FastAPI:
    """Host auth/cloud providers are injected; this seam holds no credentials."""
    app = FastAPI(title="Fluent AI RAG ingest / query contract", version="0.1.0")
    app.state.retrieval_adapter = retrieval_adapter

    @app.middleware("http")
    async def request_id_scope(request: Request, call_next):  # type: ignore[no-untyped-def]
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ServiceError)
    async def service_error(request: Request, error: ServiceError) -> JSONResponse:
        return _error(request, error.status_code, error.code, error.message)

    @app.exception_handler(UploadRejected)
    async def upload_error(request: Request, error: UploadRejected) -> JSONResponse:
        return _error(request, 415, error.code, error.message)

    @app.exception_handler(StorageUnavailable)
    async def unavailable(request: Request, error: StorageUnavailable) -> JSONResponse:
        return _error(request, 503, ErrorCode.STORAGE_UNAVAILABLE, str(error))

    @app.exception_handler(RetrievalUnavailable)
    async def retrieval_unavailable(request: Request, error: RetrievalUnavailable) -> JSONResponse:
        return _error(request, 503, ErrorCode.RETRIEVAL_NOT_READY, str(error))

    @app.exception_handler(RetrievalBackendError)
    async def retrieval_failed(request: Request, error: RetrievalBackendError) -> JSONResponse:
        return _error(request, 502, ErrorCode.RETRIEVAL_BACKEND_ERROR, str(error))

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
        # Default FastAPI errors might echo raw text or Pydantic input; do not echo either here.
        del error
        return _error(request, 422, ErrorCode.INVALID_REQUEST, "Request failed schema validation")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
        code = ErrorCode.REQUEST_NOT_FOUND if error.status_code == 404 else ErrorCode.HTTP_ERROR
        return _error(request, error.status_code, code, "Request could not be completed")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, error: Exception) -> JSONResponse:
        del error
        return _error(request, 500, ErrorCode.INTERNAL_ERROR, "Internal service error")

    api = APIRouter(prefix="/v1")

    async def context(request: Request, authorization: str | None) -> TenantContext:
        try:
            return await authenticate(authorization)
        except Exception as error:
            # Fail closed without reflecting tokens or auth-provider details.
            raise ServiceError(401, ErrorCode.INVALID_REQUEST, "Authentication required") from error

    @app.get("/healthz")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readiness(request: Request) -> dict[str, object]:
        return {
            "status": "ready",
            "retrieval_adapter": request.app.state.retrieval_adapter,
            "cloud_only": True,
        }

    @api.post("/uploads/presign", response_model=UploadContractResponse)
    async def presigned_upload(
        payload: UploadContractRequest,
        request: Request,
    ) -> UploadContractResponse:
        authorization = request.headers.get("authorization")
        tenant = await context(request, authorization)
        if presign is None:
            raise StorageUnavailable("Private R2 signing has not been configured")
        return await presign.authorize_upload(
            payload, user_id=tenant.user_id, tenant_id=tenant.tenant_id
        )

    @api.post(
        "/rag/query",
        response_model=HybridSearchResponse | RerankedSearchResponse,
        response_model_exclude_none=True,
    )
    async def query(
        payload: HybridSearchRequest,
        request: Request,
    ) -> HybridSearchResponse | RerankedSearchResponse:
        authorization = request.headers.get("authorization")
        tenant = await context(request, authorization)
        if retrieve is None:
            raise RetrievalUnavailable("Hybrid retrieval has not been configured")
        return await retrieve(payload, tenant)

    app.include_router(api)
    return app


def create_hybrid_retrieval(
    app: FastAPI,
    adapter: object,
    embedder: object,
    reranker: object | None = None,
) -> HybridRetriever:
    """Explicit cloud bootstrap seam. Configuration validation and secrets belong in the host."""
    del app
    return HybridRetriever(adapter, embedder, reranker)  # type: ignore[arg-type]


__all__ = ["HybridRetriever", "PresignPort", "create_app"]
