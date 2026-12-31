"""Injectable FastAPI boundary for routing, secured RAG, and non-provisioning call plans."""

from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException

from fluent_voice.capabilities import ProviderCapabilityRegistry
from fluent_voice.models import (
    ClientRouteRequest,
    RagSearchRequest,
    RagSearchResponse,
    RouteDecision,
)
from fluent_voice.orchestration import CallPlan, CallPlanBuilder, CallPlanRequest
from fluent_voice.rag import RagServiceUnavailable, VoiceRag
from fluent_voice.routing import CallRouter


def create_app(*, rag: VoiceRag, registry: ProviderCapabilityRegistry) -> FastAPI:
    """Build an injectable service. The gateway must supply authenticated caller identity."""
    app = FastAPI(title="Fluent Voice Contract", version="0.1.0")
    app.state.rag = rag
    app.state.registry = registry

    @app.get("/health")
    async def health() -> dict[str, str | bool]:
        enabled = {
            stage.value: bool(registry.available(stage)) for stage in CallPlanBuilder.STATES
        }
        return {
            "status": "ok",
            "service": "fluent-voice",
            "providers_enabled": all(enabled.values()),
        }

    @app.post("/v1/route", response_model=RouteDecision)
    async def route(request: ClientRouteRequest) -> RouteDecision:
        return CallRouter.route(request)

    def caller_id(x_user_id: Annotated[str | None, Header()] = None) -> str:
        """Test/gateway stand-in. Production auth must use verified server sessions."""
        if not x_user_id:
            raise HTTPException(
                status_code=401,
                detail={"code": "voice_auth_required", "message": "authenticated caller required"},
            )
        return x_user_id

    @app.post("/v1/rag/search", response_model=RagSearchResponse)
    async def search(
        request: RagSearchRequest,
        user_id: Annotated[str, Depends(caller_id)],
    ) -> RagSearchResponse:
        # Identity comes from the gateway, never from an unverified browser-supplied field.
        if request.scope.user_id != user_id:
            raise HTTPException(
                status_code=403,
                detail={"code": "rag_scope_forbidden", "message": "scope identity mismatch"},
            )
        try:
            return await rag.search(request)
        except RagServiceUnavailable as exc:
            raise HTTPException(
                status_code=503,
                detail={"code": "rag_unavailable", "message": str(exc)},
            ) from exc

    @app.post("/v1/call/plans", response_model=CallPlan)
    async def plan(
        request: CallPlanRequest,
        user_id: Annotated[str, Depends(caller_id)],
    ) -> CallPlan:
        if request.scope.user_id != user_id:
            raise HTTPException(
                status_code=403,
                detail={"code": "call_scope_forbidden", "message": "scope identity mismatch"},
            )
        return CallPlanBuilder.build(request, registry)

    return app
