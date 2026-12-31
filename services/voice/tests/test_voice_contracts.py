"""In-memory fakes only: no network, weights, audio, or database."""

import pytest
from pydantic import ValidationError

from fluent_voice import (
    Branch,
    CallPlanBuilder,
    CallPlanRequest,
    CallRouter,
    CallScope,
    CallScopeMode,
    CapabilitySnapshot,
    ClientRouteRequest,
    ProviderCapabilityRegistry,
    ProviderRecord,
    RagMatch,
    RagSearchRequest,
    RagSearchResult,
    Stage,
    Transport,
    VoiceRag,
    create_app,
)
from fluent_voice.rag import RagServiceUnavailable


def scope(mode: CallScopeMode = CallScopeMode.GLOBAL_KNOWLEDGE) -> CallScope:
    options = {}
    if mode is CallScopeMode.LESSON_ONLY:
        options["lesson_id"] = "lesson-1"
    if mode is CallScopeMode.USER_DOCS:
        options["document_ids"] = ("doc-1",)
    return CallScope(user_id="user-a", mode=mode, **options)


def record(stage: Stage, name: str, enabled: bool = True, **overrides) -> ProviderRecord:
    values = {
        "stage": stage,
        "provider": "self-hosted",
        "model": name,
        "hosted_url": "https://voice.example.org/v1",
        "enabled": enabled,
        "license": "verified-public-build",
    }
    values.update(overrides)
    return ProviderRecord(**values)


def full_registry() -> ProviderCapabilityRegistry:
    return ProviderCapabilityRegistry(
        records=(
            record(Stage.VAD, "silero"),
            record(Stage.TURN, "smart-turn-v3"),
            record(Stage.STT, "whisper"),
            record(Stage.LLM, "qwen3-8b"),
            record(Stage.TTS, "kokoro-82m"),
        )
    )


def test_default_cloud_route_never_downloads_on_ios_desktop_mobile() -> None:
    for platform in ("ios", "android", "windows", "linux"):
        decision = CallRouter.route(ClientRouteRequest(platform=platform))
        assert decision.branch is Branch.CLOUD_WEBRTC
        assert decision.transport == "webrtc"
        assert decision.model_download_bytes == 0
        assert decision.explicit_user_choice is False


def test_ios_user_agent_is_detected_and_blocks_local_opt_in() -> None:
    decision = CallRouter.route(
        ClientRouteRequest(
            platform="ios",
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)",
            local_requested=True,
            local_opt_in=True,
        )
    )
    assert decision.branch is Branch.CLOUD_WEBRTC
    assert decision.model_download_bytes == 0
    assert decision.explicit_user_choice is True


@pytest.mark.parametrize(
    "request_values",
    [
        {"platform": "ios"},
        {"platform": "windows", "available_memory_mb": 2048},
        {"platform": "linux", "local_local_memory_gb": 2.0},
    ],
)
def test_insufficient_or_ios_device_falls_back_even_if_local_requested(
    request_values: dict,
) -> None:
    decision = CallRouter.route(
        ClientRouteRequest(**request_values, local_requested=True, local_opt_in=True)
    )
    assert decision.branch is Branch.CLOUD_WEBRTC
    assert decision.model_download_bytes == 0
    assert decision.fallback_chain == (Branch.CLOUD_WEB_SPEECH,)


def test_desktop_needs_both_opt_in_switches_for_local_downloads() -> None:
    for values in ({}, {"local_requested": True}, {"local_opt_in": True}):
        decision = CallRouter.route(ClientRouteRequest(platform="windows", **values))
        assert decision.branch is Branch.CLOUD_WEBRTC
        assert decision.model_download_bytes == 0
    accepted = CallRouter.route(
        ClientRouteRequest(platform="windows", local_requested=True, local_opt_in=True)
    )
    assert accepted.branch is Branch.OPT_IN_LOCAL
    assert accepted.model_download_bytes > 0
    assert accepted.explicit_user_choice is True
    assert accepted.transport is None


def registry_records_where_llm_is_disabled() -> tuple[ProviderRecord, ...]:
    return tuple(
        record(item.stage, item.model, enabled=item.stage is not Stage.LLM)
        for item in full_registry().records
    )


def test_offline_and_disabled_free_gpu_routes_are_explicit_unavailable_fallbacks() -> None:
    offline = CallRouter.route(ClientRouteRequest(network_online=False))
    assert offline.branch is Branch.CLOUD_WEB_SPEECH
    assert offline.transport == "browser_speech"
    assert offline.model_download_bytes == 0
    disabled = CallRouter.route(
        ClientRouteRequest(),
        CapabilitySnapshot(providers=registry_records_where_llm_is_disabled()),
    )
    assert disabled.branch is Branch.CLOUD_WEB_SPEECH
    assert disabled.transport == "browser_speech"


def test_call_scope_requires_resource_and_rejects_extra_identity_fields() -> None:
    for mode in (CallScopeMode.LESSON_ONLY, CallScopeMode.USER_DOCS):
        with pytest.raises(ValidationError):
            CallScope.model_validate({"user_id": "user-a", "mode": mode.value})
    with pytest.raises(ValidationError):
        CallScope(user_id="user-a", mode=CallScopeMode.LESSON_ONLY, document_ids=("doc-1",))
    with pytest.raises(ValidationError):
        CallScope(user_id="user-a", mode=CallScopeMode.GLOBAL_KNOWLEDGE, document_ids=("doc-1",))
    with pytest.raises(ValidationError):
        CallScope.model_validate(
            {"user_id": "user-a", "mode": "global_knowledge", "document_ids": ["doc-1"]}
        )
    with pytest.raises(ValidationError):
        CallScope(user_id="user-a", mode=CallScopeMode.USER_DOCS, document_ids=("one", "one"))


def test_provider_registry_requires_host_and_never_enables_missing_free_gpu() -> None:
    with pytest.raises(ValidationError):
        record(Stage.LLM, "qwen3-8b", hosted_url=None)
    with pytest.raises(ValidationError):
        record(Stage.LLM, "qwen3-8b", hosted_url="http://insecure.example.org")
    with pytest.raises(ValidationError):
        record(Stage.LLM, "qwen3-8b", model_disabled=True)
    default = record(Stage.LLM, "qwen3-8b", enabled=False)
    assert default.enabled is False
    assert ProviderCapabilityRegistry(records=(default,)).unavailable(Stage.LLM)


def test_call_plan_reports_unavailable_stages_without_fake_success() -> None:
    registry = ProviderCapabilityRegistry(
        records=tuple(r for r in full_registry().records if r.stage is not Stage.TTS)
    )
    plan = CallPlanBuilder.build(CallPlanRequest(scope=scope()), registry)
    assert plan.state == "unavailable"
    assert plan.pipeline_order == ()
    assert plan.fallback_branch == "cloud_web_speech"
    assert {report.stage for report in plan.stages if report.state == "unavailable"} == {"tts"}
    assert plan.message == "no enabled self-hosted providers for tts"


def test_call_plan_preserves_smallwebrtc_or_livekit_and_barge_in_hooks() -> None:
    plan = CallPlanBuilder.build(
        CallPlanRequest(scope=scope(), transport=Transport.LIVEKIT),
        full_registry(),
    )
    assert plan.state == "planned"
    assert plan.transport is Transport.LIVEKIT
    assert plan.pipeline_order == (
        "SileroVADAnalyzer",
        "PipecatSmartTurnV3",
        "whisper",
        "qwen3-8b",
        "kokoro-82m",
        "livekit",
    )
    assert plan.cancellation_frame == "UPSTREAM cancel frame"
    assert plan.max_scaledown_window_seconds == 60
    assert plan.rag_status_limit == 3
    assert plan.telemetry_spans == ("VAD", "Smart Turn", "STT", "LLM", "TTS", "WebRTC")


def test_request_bounds_and_plain_text_rag_contract() -> None:
    with pytest.raises(ValidationError):
        RagSearchRequest(scope=scope(), query="present perfect", limit=4)
    with pytest.raises(ValidationError):
        CallPlanRequest(scope=scope(), voice_speed=1.25)
    with pytest.raises(ValidationError):
        CallPlanRequest(scope=scope(), voice_speed=0.5)
    assert RagMatch.model_validate(
        {"chunk_id": "1", "text": "plain text only", "citation": "doc#p1", "score": 0.75}
    ).citation == "doc#p1"
    assert RagSearchResult(scope=scope(), matches=()).matches == ()


class FakeSource:
    def __init__(self, result: RagSearchResult, owned: set[tuple[str, str]] | None = None) -> None:
        self.result = result
        self.owned = owned or set()
        self.calls = 0
        self.checks: list[tuple[str, str]] = []

    async def search(self, request: RagSearchRequest) -> RagSearchResult:
        self.calls += 1
        return self.result

    async def user_document(self, owner_user_id: str, document_id: str) -> bool:
        self.checks.append((owner_user_id, document_id))
        return (owner_user_id, document_id) in self.owned


@pytest.mark.asyncio
async def test_rag_returns_top_three_with_stable_tie_break_and_citations() -> None:
    candidates = tuple(
        RagMatch(
            chunk_id=chunk_id,
            text=f"Plain text {chunk_id}",
            citation=f"content/{chunk_id}#p1",
            score=score,
        )
        for chunk_id, score in (("z", 0.5), ("b", 0.9), ("c", 0.9), ("a", 0.4))
    )
    request = RagSearchRequest(scope=scope(), query="grammar")
    rag = VoiceRag(FakeSource(RagSearchResult(scope=scope(), matches=candidates)))
    response = await rag.search(request)
    assert [match.chunk_id for match in response.matches] == ["b", "c", "z"]
    assert response.matches[0].citation == "content/b#p1"
    assert isinstance(response.matches[0].text, str)


@pytest.mark.asyncio
async def test_user_docs_enforces_caller_ownership_without_global_fallback() -> None:
    request = RagSearchRequest(scope=scope(CallScopeMode.USER_DOCS), query="my document")
    denied = FakeSource(RagSearchResult(scope=scope(), matches=()))
    with pytest.raises(RagServiceUnavailable, match="not owned"):
        await VoiceRag(denied).search(request)
    assert denied.checks == [("user-a", "doc-1")]
    assert denied.calls == 0

    allowed = FakeSource(
        RagSearchResult(scope=request.scope, matches=()),
        owned={("user-a", "doc-1")},
    )
    assert (await VoiceRag(allowed).search(request)).matches == ()
    assert allowed.calls == 1


@pytest.mark.asyncio
async def test_rag_rejects_provider_scope_mismatch() -> None:
    request = RagSearchRequest(scope=scope(), query="lesson content")
    source = FakeSource(RagSearchResult(scope=scope(), matches=()))
    source.result = RagSearchResult(scope=scope(CallScopeMode.LESSON_ONLY), matches=())
    with pytest.raises(RagServiceUnavailable, match="mismatched scope"):
        await VoiceRag(source).search(request)
    assert source.calls == 1


@pytest.mark.asyncio
async def test_fastapi_checks_identity_and_rag_unavailability() -> None:
    from fastapi.testclient import TestClient

    request_scope = scope()
    body = {"scope": request_scope.model_dump(mode="json"), "query": "present perfect"}
    source = FakeSource(RagSearchResult(scope=request_scope, matches=()))
    app = create_app(rag=VoiceRag(source), registry=ProviderCapabilityRegistry())
    with TestClient(app) as client:
        assert client.post("/v1/rag/search", json=body).status_code == 401
        assert (
            client.post("/v1/rag/search", json=body, headers={"x-user-id": "user-b"}).status_code
            == 403
        )
        assert (
            client.post("/v1/rag/search", json=body, headers={"x-user-id": "user-a"}).status_code
            == 200
        )
        assert client.get("/health").json()["providers_enabled"] is False
        plan = client.post(
            "/v1/call/plans",
            headers={"x-user-id": "user-a"},
            json={"scope": request_scope.model_dump(mode="json")},
        )
        assert plan.json()["state"] == "unavailable"

        source.result = RagSearchResult(
            scope=request_scope.model_copy(update={"user_id": "user-b"}), matches=()
        )
        unavailable = client.post(
            "/v1/rag/search", json=body, headers={"x-user-id": "user-a"}
        )
        assert unavailable.status_code == 503
        assert unavailable.json()["detail"]["code"] == "rag_unavailable"
    assert source.calls == 2
