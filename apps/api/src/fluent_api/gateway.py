"""Authenticated core-API seam for self-hosted Prompt 5–8 services.

The browser only speaks to this app and never supplies internal identity headers.
The seam does not invent scores or call paid providers; unconfigured or invalid
upstream responses become explicit unavailable results.
"""

from dataclasses import dataclass
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from fluent_api.ai_tutor import grammar_matches
from fluent_api.auth import require_same_origin
from fluent_api.config import Settings
from fluent_api.models import User
from fluent_api.schemas import (
    GatewayCapabilityOut,
    GatewayReadinessOut,
    RagSearchIn,
    VoiceRouteIn,
    WritingDeepGradeIn,
    WritingDeepGradeOut,
    WritingQuickCheckIn,
    WritingQuickCheckOut,
)


@dataclass
class GatewayResponse:
    status: Literal["ready", "unavailable"]
    payload: dict[str, object]


def _unavailable(service: str, code: str = "not_configured") -> GatewayResponse:
    return GatewayResponse(status="unavailable", payload={
        "available": False, "service": service, "code": code,
        "message": f"{service} service is unavailable",
    })


def local_writing_quick_check(text: str) -> "WritingQuickCheckOut":
    """Deterministic rule-based quick check that runs inside the core API.

    Mirrors the `WritingQuickCheckOut` contract so the studio can highlight and
    apply fixes without a remote LanguageTool instance. It never claims the
    LanguageTool service answered: `grammar.code` says `local_rules`.
    """
    from fluent_api.schemas import (
        ServiceAvailabilityOut,
        WritingMatchOut,
        WritingQuickCheckOut,
        WritingStatsOut,
    )
    from fluent_api.tutor_routes import text_stats

    matches: list[WritingMatchOut] = []
    for match in grammar_matches(text):
        if match.end > len(text) or match.end <= match.start:
            continue
        replacements = [item for item in match.replacements if item][:5]
        matches.append(WritingMatchOut(
            offset=match.start,
            length=match.end - match.start,
            message=match.message_vi,
            short_message=match.rule,
            replacements=replacements,
            context=match.evidence[:120],
            rule_id=f"core.{match.rule}",
            rule_description=match.rule.replace("_", " "),
            rule_type="grammar",
            highlight_color="orange",
        ))
    return WritingQuickCheckOut(
        matches=matches[:200],
        stats=WritingStatsOut.model_validate(text_stats(text)),
        grammar=ServiceAvailabilityOut(
            available=True, code="local_rules",
            message="Checked by the core API deterministic rules (not LanguageTool).",
        ),
    )

def _service_name(service: str) -> Literal["writing", "speech", "voice", "rag"]:
    return service  # type: ignore[return-value]


def _health_url(base: str, service: str) -> str:
    path = "/health" if service == "voice" else "/healthz"
    return f"{base.rstrip('/')}{path}"


def _health_capabilities(service: str, payload: object) -> list[GatewayCapabilityOut]:
    capabilities: list[GatewayCapabilityOut] = []
    if isinstance(payload, dict):
        if service == "writing" and isinstance(payload.get("capabilities"), list):
            for item in payload["capabilities"]:
                if (isinstance(item, dict) and isinstance(item.get("available"), bool)
                        and isinstance(item.get("name"), str)
                        and item["name"] in {"quick_check", "deep_grade"}):
                    capabilities.append(GatewayCapabilityOut(
                        name=item["name"], available=item["available"],
                        state="ready" if item["available"] else "unavailable",
                    ))
        if service == "speech" and isinstance(payload.get("capabilities"), list):
            for item in payload["capabilities"]:
                if (isinstance(item, dict) and isinstance(item.get("state"), str)
                        and item["state"] in {"available", "unavailable"}
                        and isinstance(item.get("name"), str)):
                    available = item["state"] == "available"
                    capabilities.append(GatewayCapabilityOut(
                        name=item["name"], available=available,
                        state="ready" if available else "unavailable",
                    ))
        elif service == "voice" and isinstance(payload.get("providers_enabled"), bool):
            available = payload["providers_enabled"]
            capabilities.append(GatewayCapabilityOut(
                name="voice_session", available=available,
                state="ready" if available else "unavailable",
            ))
    return capabilities


async def service_readiness(
    settings: Settings, service: str, client: httpx.AsyncClient,
) -> GatewayReadinessOut:
    name = _service_name(service)
    base = settings.service_urls.get(service, "").strip()
    if not base:
        return GatewayReadinessOut(service=name, available=False, capabilities=[
            GatewayCapabilityOut(name=name, available=False, state="unconfigured")
        ])
    try:
        response = await client.get(
            _health_url(base, service), timeout=settings.service_gateway_timeout_seconds,
        )
        if response.status_code != 200:
            return GatewayReadinessOut(service=name, available=False, capabilities=[])
        capabilities = _health_capabilities(service, response.json())
        if capabilities:
            return GatewayReadinessOut(service=name,
                                       available=all(row.available for row in capabilities),
                                       capabilities=capabilities)
    except (httpx.HTTPError, ValueError, TypeError):
        pass
    return GatewayReadinessOut(service=name, available=False, capabilities=[
        GatewayCapabilityOut(name=service, available=False, state="unavailable")
    ])


def register_gateway_routes(
    app, *, session_dep, account_dep, limit_dep, settings: Settings,
    client_dep,
) -> None:
    SessionDep = Annotated[AsyncSession, Depends(session_dep)]
    AccountDep = Annotated[User, Depends(account_dep)]
    ClientDep = Annotated[httpx.AsyncClient, Depends(client_dep)]
    router = APIRouter(prefix="/api/v1", tags=["service-gateway"])

    def output_for(output, unavailable: GatewayResponse) -> object:
        if output is WritingQuickCheckOut:
            return WritingQuickCheckOut.model_validate({
                "matches": [],
                "stats": {"word_count": 0, "sentence_count": 0,
                          "average_sentence_length": 0, "type_token_ratio": 0,
                          "cefr_distribution": {level: 0 for level in
                                                ("A1", "A2", "B1", "B2", "C1", "C2")},
                          "repeated_words": []},
                "grammar": unavailable.payload,
            })
        return WritingDeepGradeOut.model_validate(unavailable.payload)

    async def available_endpoint(
        session: AsyncSession, request: Request, client: httpx.AsyncClient,
        service: str, path: str, body: dict[str, object], output, account: User,
    ) -> object:
        require_same_origin(request, settings)
        request.state.gateway_user_id = account.id
        await limit_dep(session, request, service)
        base = settings.service_urls.get(service, "").strip()
        if not base:
            return output_for(output, _unavailable(service))
        try:
            response = await client.post(
                f"{base.rstrip('/')}{path}", json=body,
                headers={"X-Request-ID": request.state.request_id},
                timeout=settings.service_gateway_timeout_seconds,
            )
            if response.status_code not in {200, 201} or len(response.content) > 1_000_000:
                return output_for(output, _unavailable(service, "upstream_unavailable"))
            payload = response.json()
            if service == "writing" and path.endswith("/quick-check"):
                # The gateway is the final guard for LanguageTool offsets. An
                # upstream out-of-range match must not reach an editor highlight.
                text_length = len(str(body["text"]))
                if isinstance(payload, dict) and isinstance(payload.get("matches"), list):
                    for match in payload["matches"]:
                        if (not isinstance(match, dict) or not isinstance(match.get("offset"), int)
                                or not isinstance(match.get("length"), int)
                                or match["offset"] < 0 or match["length"] < 1
                                or match["offset"] + match["length"] > text_length):
                            return output_for(output, _unavailable(service, "invalid_upstream_offsets"))
            if service == "writing" and path.endswith("/deep-grade"):
                if payload is not None and not isinstance(payload, dict):
                    raise TypeError("invalid writing response")
                if isinstance(payload, dict) and payload.get("available") is True and not payload.get("grade"):
                    return output_for(output, _unavailable(service, "invalid_upstream_grade"))
            return output.model_validate(payload)
        except (httpx.HTTPError, ValidationError, ValueError, TypeError, KeyError):
            return output_for(output, _unavailable(service, "upstream_unavailable"))

    @app.get("/api/v1/services/{service}/readiness", response_model=GatewayReadinessOut)
    async def readiness(service: Literal["writing", "speech", "voice", "rag"],
                        client: ClientDep, account: AccountDep) -> GatewayReadinessOut:
        # Identity is verified by the core API. Upstream health is server-only,
        # bounded, and never forwarded browser credentials or an inferred score.
        del account
        return await service_readiness(settings, service, client)

    @app.post("/api/v1/writing/quick-check", response_model=WritingQuickCheckOut)
    async def writing_quick_check(payload: WritingQuickCheckIn, request: Request,
                                  session: SessionDep, account: AccountDep,
                                  client: ClientDep) -> WritingQuickCheckOut:
        result = await available_endpoint(
            session, request, client, "writing", "/api/v1/writing/quick-check",
            payload.model_dump(), WritingQuickCheckOut, account,
        )
        # The self-hosted LanguageTool service is optional. When it is not
        # configured (or unreachable) the core API still answers with its own
        # deterministic rule check, labelled as such so nothing is misrepresented.
        if isinstance(result, WritingQuickCheckOut) and not result.grammar.available:
            return local_writing_quick_check(payload.text)
        return result  # type: ignore[return-value]

    @app.post("/api/v1/writing/deep-grade", response_model=WritingDeepGradeOut)
    async def writing_deep_grade(payload: WritingDeepGradeIn, request: Request,
                                 session: SessionDep, account: AccountDep,
                                 client: ClientDep) -> WritingDeepGradeOut:
        return await available_endpoint(
            session, request, client, "writing", "/api/v1/writing/deep-grade",
            payload.model_dump(), WritingDeepGradeOut, account,
        )  # type: ignore[return-value]



    async def proxy_service(
        request: Request, session: AsyncSession, client: httpx.AsyncClient,
        service: str, path: str, payload: dict[str, object], account: User,
    ) -> dict[str, object]:
        """Bounded pass-through using the verified account as its only owner key."""
        require_same_origin(request, settings)
        request.state.gateway_user_id = account.id
        await limit_dep(session, request, service)
        base = settings.service_urls.get(service, "").strip()
        if not base:
            return _unavailable(service).payload
        try:
            response = await client.post(
                f"{base.rstrip('/')}{path}", json=payload,
                headers={"X-Request-ID": request.state.request_id},
                timeout=settings.service_gateway_timeout_seconds,
            )
            if response.status_code not in {200, 201} or len(response.content) > 1_000_000:
                return _unavailable(service, "upstream_unavailable").payload
            body = response.json()
            if not isinstance(body, dict):
                raise TypeError("invalid upstream body")
            if (body.get("available") is True and service in {"speech", "rag", "voice"}
                    and not any(body.get(key) for key in
                                ("status", "scores", "alignment", "hits", "decision", "branch"))
                    and "hits" not in body):
                # A bare available flag without result data is not success.
                return _unavailable(service, "invalid_upstream_response").payload
            return body
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            return _unavailable(service, "upstream_unavailable").payload

    @router.post("/speech/evaluate")
    async def speech_evaluate(
        request: Request, session: SessionDep, account: AccountDep,
        client: ClientDep, audio: Annotated[UploadFile, File()],
        segment_id: Annotated[str, Form(max_length=120)],
        reference_text: Annotated[str, Form(max_length=2_000)],
    ) -> dict[str, object]:
        # The multipart form is a body schema rather than a JSON query contract.
        # Owner auth executes first; extra browser fields are ignored by FastAPI.
        require_same_origin(request, settings)
        body = await audio.read(10 * 1024 * 1024 + 1)
        if audio.content_type not in {"audio/mpeg", "audio/wav", "audio/webm", "audio/ogg"}:
            return _unavailable("speech", "invalid_audio_type").payload
        if not body or len(body) > 10 * 1024 * 1024:
            return _unavailable("speech", "invalid_audio_size").payload
        if not account.audio_sample_consent:
            return _unavailable("speech", "audio_consent_required").payload
        if not segment_id.strip() or not reference_text.strip():
            return _unavailable("speech", "invalid_request").payload
        # The services/speech-eval contract is JSON and cannot consume raw audio
        # bytes. Fail closed until a deployed worker consumes the verified buffer.
        return _unavailable("speech", "model_unavailable").payload

    @router.post("/rag/search")
    async def rag_search(payload: RagSearchIn, request: Request,
                         session: SessionDep, account: AccountDep,
                         client: ClientDep) -> dict[str, object]:
        # `global_knowledge` is not exposed to callers; only server-owned
        # retrieval configuration can permit it. User docs are owner-bound.
        if payload.scope not in {"lesson_only", "user_docs"}:
            return _unavailable("rag", "invalid_scope").payload
        # Owner ID is attached below from the server-authenticated account; a
        # second account cannot claim either this or another account's documents.
        if payload.scope not in {"lesson_only", "user_docs"}:
            return _unavailable("rag", "invalid_scope").payload
        return await proxy_service(
            request, session, client, "rag", "/v1/rag/query",
            {**payload.model_dump(), "owner_id": account.id}, account,
        )
    @router.post("/voice/route")
    async def voice_route(payload: VoiceRouteIn, request: Request,
                          session: SessionDep, account: AccountDep,
                          client: ClientDep) -> dict[str, object]:
        return await proxy_service(
            request, session, client, "voice", "/v1/route", payload.model_dump(), account,
        )
    app.include_router(router)
