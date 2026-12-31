"""FastAPI boundary. Callers add authentication and persistence in their own API."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from .adapters import DeepGradeClient, LanguageToolClient
from .schemas import DeepGradeResponse, GradeRequest, QuickCheckRequest, QuickCheckResponse
from .settings import Settings


def create_app(
    settings: Settings | None = None, http_client: httpx.AsyncClient | None = None
) -> FastAPI:
    configured = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if http_client is not None:
            app.state.http_client = http_client
            yield
            return
        # Only outbound calls to the configured endpoints; this is not a local data store.
        async with httpx.AsyncClient(follow_redirects=False) as client:
            app.state.http_client = client
            yield

    app = FastAPI(title="Writing evaluation adapters", version="0.1.0", lifespan=lifespan)
    app.state.http_client = http_client
    app.state.settings = configured

    def get_http_client(request: Request) -> httpx.AsyncClient:
        return request.app.state.http_client

    @app.exception_handler(Exception)
    async def safe_error(_request: Request, exception: Exception) -> JSONResponse:
        # Do not return upstream bodies, request text, credentials or exception chains.
        return JSONResponse(
            status_code=500,
            content={
                "code": "internal_error",
                "message": "Writing evaluation could not complete the request.",
                "request_id": "unavailable",
            },
        )

    @app.get("/healthz", tags=["operations"])
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "capabilities": [
                {"name": "quick_check", "available": bool(configured.languagetool_url)},
                {"name": "deep_grade", "available": bool(configured.llm_base_url)},
            ],
        }

    @app.post(
        "/api/v1/writing/quick-check",
        response_model=QuickCheckResponse,
        tags=["writing"],
    )
    async def quick_check(
        body: QuickCheckRequest,
        client: httpx.AsyncClient = Depends(get_http_client),
    ) -> QuickCheckResponse:
        adapter = LanguageToolClient(
            client=client,
            base_url=configured.languagetool_url,
            timeout=configured.request_timeout_seconds,
        )
        return await adapter.check(body)

    @app.post(
        "/api/v1/writing/deep-grade",
        response_model=DeepGradeResponse,
        tags=["writing"],
    )
    async def deep_grade(
        body: GradeRequest,
        client: httpx.AsyncClient = Depends(get_http_client),
    ) -> DeepGradeResponse:
        adapter = DeepGradeClient(
            client=client,
            base_url=configured.llm_base_url,
            model=configured.llm_model,
            api_key=configured.llm_api_key,
            timeout=configured.request_timeout_seconds,
        )
        return await adapter.grade(body)

    return app


app = create_app()
