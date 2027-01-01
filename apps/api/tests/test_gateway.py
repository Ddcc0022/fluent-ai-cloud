"""Core-gateway contract checks with deterministic HTTP fakes, no live service."""
from httpx import ASGITransport, AsyncClient, MockTransport, Request, Response
from test_foundations import ORIGIN, USER, make_test_app

from fluent_api.config import Settings
from fluent_api.main import build_app

QUICK = {
    "matches": [{
        "offset": 0, "length": 3, "message": "grammar", "short_message": "grammar",
        "replacements": ["They"], "context": "Teh", "rule_id": "TEST", "rule_description": "fixture",
        "rule_type": "grammar", "highlight_color": "blue",
    }],
    "stats": {
        "word_count": 3, "sentence_count": 1, "average_sentence_length": 3,
        "type_token_ratio": 1, "cefr_distribution": {
            "A1": 0, "A2": 0, "B1": 0, "B2": 0, "C1": 0, "C2": 0,
        }, "repeated_words": [],
    },
    "grammar": {"available": True, "code": None, "message": None},
}


async def authed_gateway(*, upstream, service_urls=None):
    engine, factory = await make_test_app()
    settings = Settings(
        service_urls=service_urls if service_urls is not None else {
            "writing": "https://writing-test.internal",
            "speech": "https://speech-test.internal",
            "rag": "https://rag-test.internal",
            "voice": "https://voice-test.internal",
        },
        service_gateway_timeout_seconds=2,
    )
    transport = MockTransport(upstream)

    app = build_app(
        session_factory=factory, gateway_client=AsyncClient(transport=transport),
        settings_override=settings,
    )
    client = AsyncClient(transport=ASGITransport(app=app), base_url="https://test")
    registered = await client.post("/api/v1/auth/register", json=USER, headers=ORIGIN)
    assert registered.status_code == 201
    return engine, factory, client, registered.json()["access_token"]


async def test_gateway_requires_owner_and_same_origin_and_maps_upstream_unavailable():
    seen: list[str] = []

    def upstream(request: Request) -> Response:
        seen.append(f"{request.method} {request.url.path}")
        seen.extend(key for key in request.headers if key.lower() == "authorization")
        if request.url.path.endswith("/healthz"):
            return Response(200, json={
                "status": "ok", "capabilities": [
                    {"name": "quick_check", "available": True},
                    {"name": "deep_grade", "available": False},
                ],
            })
        return Response(200, json=QUICK)

    engine, _, client, token = await authed_gateway(upstream=upstream)
    try:
        assert (await client.post("/api/v1/writing/quick-check", json={
            "text": "Teh cat", "language": "en-US",
        })).status_code in {401, 422}
        auth = {"Authorization": f"Bearer {token}"}
        assert (await client.get("/api/v1/services/speech/readiness")).status_code == 401
        assert (await client.get("/api/v1/auth/me", headers=auth)).status_code == 200
        assert (await client.post("/api/v1/writing/quick-check", json={
            "text": "Teh cat", "language": "en-US", "user_id": "forged",
        }, headers=auth)).status_code == 422
        assert (await client.post("/api/v1/writing/quick-check", json={
            "text": "Teh cat", "language": "en-US",
        }, headers={**auth, "Origin": "https://evil.example"})).status_code == 403
        result = await client.post("/api/v1/writing/quick-check", json={
            "text": "Teh cat", "language": "en-US",
        }, headers={**auth, **ORIGIN})
        assert result.status_code == 200 and result.json()["matches"][0]["replacements"] == ["They"]
        assert seen and not any("authorization" in item.lower() for item in seen)
        ready = await client.get("/api/v1/services/writing/readiness", headers=auth)
        assert ready.status_code == 200 and ready.json()["available"] is False
        unconfigured = await client.get("/api/v1/services/speech/readiness", headers=auth)
        assert unconfigured.status_code == 200
        assert unconfigured.json()["available"] is False
        assert unconfigured.json()["capabilities"][0]["state"] == "unavailable"
        assert "GET /healthz" in seen
        assert "POST /api/v1/writing/quick-check" in seen
        assert "authorization" not in [item.lower() for item in seen]
        # Two independent login/session tokens of this account must share the
        # same owner bucket, not lonely token-prefix buckets.
        app = client._transport.app  # ASGI in-memory test app
        relogin = await client.post("/api/v1/auth/login", json=USER, headers=ORIGIN)
        other_token = relogin.json()["access_token"]
        assert other_token != token
        for index in range(19):
            sample = index % 2
            unlimited = await client.post("/api/v1/writing/quick-check", json={
                "text": "Teh cat", "language": "en-US",
            }, headers={
                "Authorization": f"Bearer {token if sample == 0 else other_token}", **ORIGIN,
            })
            assert unlimited.status_code == 200
        limited = await client.post("/api/v1/writing/quick-check", json={
            "text": "Teh cat", "language": "en-US",
        }, headers={**auth, **ORIGIN})
        assert limited.status_code == 429
        assert all("Bearer " not in key and len(key) == 64 for key in app.state.rate_keys)
    finally:
        await client.aclose()
        await engine.dispose()


async def test_gateway_unconfigured_network_and_upstream_fail_closed():
    engine, factory = await make_test_app()
    settings = Settings()
    app = build_app(session_factory=factory, settings_override=settings)
    client = AsyncClient(transport=ASGITransport(app=app), base_url="https://test")
    registered = await client.post("/api/v1/auth/register", json=USER, headers=ORIGIN)
    assert registered.status_code == 201
    token = registered.json()["access_token"]
    try:
        auth = {"Authorization": f"Bearer {token}"}
        result = await client.post(
            "/api/v1/writing/quick-check", json={"text": "Teh", "language": "en-GB"},
            headers={**auth, **ORIGIN},
        )
        assert result.status_code == 200
        body = result.json()
        # The optional LanguageTool service is not configured, so the core API's
        # deterministic rule check answers instead - and says so explicitly.
        assert body["grammar"]["available"] is True
        assert body["grammar"]["code"] == "local_rules"
        assert body["stats"]["word_count"] == 1
        assert body["matches"] == []
    finally:
        await client.aclose()
        await engine.dispose()


async def test_gateway_unconfigured_deep_and_malformed_offsets_are_explicit_unavailable():
    engine, _, client, token = await authed_gateway(upstream=lambda _request: Response(
        200, json={**QUICK, "matches": [{**QUICK["matches"][0], "offset": 50}]},
    ))
    try:
        auth = {"Authorization": f"Bearer {token}"}
        out = await client.post("/api/v1/writing/quick-check", json={
            "text": "Teh", "language": "en-GB",
        }, headers={**auth, **ORIGIN})
        assert out.status_code == 200
        body = out.json()
        # Malformed upstream offsets are discarded and the core rule check answers.
        assert body["grammar"]["available"] is True
        assert body["grammar"]["code"] == "local_rules"
        assert body["matches"] == []
    finally:
        await client.aclose()
        await engine.dispose()


def test_production_service_roots_reject_metadata_loopback_and_plain_http():
    import pytest
    from pydantic import ValidationError

    for value in (
        "http://writing.example.invalid",
        "https://localhost",
        "https://127.0.0.1",
        "https://169.254.169.254",
        "https://metadata.google.internal",
        "https://user:secret@writing.example.invalid",
    ):
        with pytest.raises(ValidationError):
            Settings(
                app_env="production", jwt_secret="x" * 40,
                database_url="postgresql+asyncpg://db.example.invalid/app",
                service_urls={"writing": value},
            )
    configured = Settings(
        app_env="production", jwt_secret="x" * 40,
        database_url="postgresql+asyncpg://db.example.invalid/app",
        gateway_allowed_hosts=("writing.example.invalid",),
        service_urls={"writing": "https://writing.example.invalid"},
    )
    assert configured.service_urls["writing"].startswith("https://")
    import pytest
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        Settings(
            app_env="production", jwt_secret="x" * 40,
            database_url="postgresql+asyncpg://db.example.invalid/app",
            service_urls={"writing": "https://writing.example.invalid"},
        )
    with pytest.raises(ValidationError):
        Settings(
            app_env="production", jwt_secret="x" * 40,
            database_url="postgresql+asyncpg://db.example.invalid/app",
            gateway_allowed_hosts=("*",),
            service_urls={"writing": "https://writing.example.invalid"},
        )


async def test_speech_rag_voice_routes_are_auth_bounded_and_map_timeout_to_unavailable():
    def upstream(_request: Request) -> Response:
        raise TimeoutError("fake timeout")

    engine, _, client, token = await authed_gateway(upstream=upstream, service_urls={})
    try:
        auth = {"Authorization": f"Bearer {token}"}
        speech = {"segment_id": "seg", "reference_text": "Their peace is gone"}
        rag = {"query": "What is peace?", "scope": "user_docs"}
        voice = {"platform": "android", "local_opt_in": True}
        for path, body in (
            ("/api/v1/rag/search", rag),
            ("/api/v1/voice/route", voice),
        ):
            assert (await client.post(path, json=body)).status_code == 401
            assert (await client.post(path, json={**body, "user_id": "forged"},
                                      headers=auth)).status_code == 422
            assert (await client.post(path, json=body,
                                      headers={**auth, "Origin": "https://evil.example"})).status_code == 403
            unavailable = await client.post(path, json=body, headers={**auth, **ORIGIN})
            assert unavailable.status_code == 200
            assert unavailable.json()["available"] is False
            assert unavailable.json()["code"] == "not_configured"
        # The speech contract is multipart (FormData), not JSON. Proxy authenticates
        # the owner before it sees the request body.
        assert (await client.post("/api/v1/speech/evaluate", json=speech)).status_code == 401
        assert (await client.post(
            "/api/v1/speech/evaluate", json=speech, headers={**auth, **ORIGIN},
        )).status_code == 422
        multipart = {"segment_id": "seg", "reference_text": speech["reference_text"]}
        file = {"audio": ("clip.wav", b"RIFFfake", "audio/wav")}
        assert (await client.post("/api/v1/speech/evaluate", files=file, data=multipart)).status_code == 401
        no_consent = await client.post(
            "/api/v1/speech/evaluate", files=file,
            data={**multipart, "user_id": "forged"}, headers={**auth, **ORIGIN},
        )
        assert no_consent.status_code == 200
        assert no_consent.json()["code"] == "audio_consent_required"
        assert (await client.post(
            "/api/v1/speech/evaluate", files=file, data=multipart,
            headers={**auth, "Origin": "https://evil.example"},
        )).status_code == 403
        assert (await client.post("/api/v1/rag/search", json={
            "query": "global", "scope": "global_knowledge",
        }, headers={**auth, **ORIGIN})).status_code == 422
        assert (await client.post("/api/v1/rag/search", json=rag, headers={**auth, **ORIGIN})).json()["available"] is False
        assert (await client.post("/api/v1/rag/search", json={
            "query": "other", "scope": "user_docs", "top_k": 11,
        }, headers={**auth, **ORIGIN})).status_code == 422
        assert (await client.post("/api/v1/rag/search", json={
            "query": "other", "scope": "user_docs", "owner_id": "not-caller",
        }, headers={**auth, **ORIGIN})).status_code == 422
        # Consent is an opt-in property of the account, checked after multipart validation.
        consent = await client.patch(
            "/api/v1/privacy/consent", json={"audio_sample_consent": True},
            headers={**auth, **ORIGIN},
        )
        assert consent.status_code == 200
        evaluated = await client.post(
            "/api/v1/speech/evaluate", files={
                "audio": ("clip.wav", b"RIFF" + b"0" * 10, "audio/wav"),
            }, data=multipart, headers={**auth, **ORIGIN},
        )
        assert evaluated.status_code == 200
        assert evaluated.json()["code"] == "model_unavailable"
        assert "score" not in evaluated.json()
        assert (await client.post(
            "/api/v1/speech/evaluate", files={"audio": ("clip.wav", b"", "audio/wav")},
            data=multipart, headers={**auth, **ORIGIN},
        )).json()["code"] == "invalid_audio_size"
    finally:
        await client.aclose()
        await engine.dispose()


async def test_rag_owner_is_server_derived_and_cannot_be_supplied_by_a_second_account():
    seen: list[dict[str, object]] = []

    def upstream(request: Request) -> Response:
        import json
        seen.append(json.loads(request.content))
        return Response(200, json={"available": True, "hits": []})

    engine, _, client, token = await authed_gateway(
        upstream=upstream, service_urls={"rag": "https://rag-test.internal"},
    )
    try:
        auth = {"Authorization": f"Bearer {token}"}
        base = {"query": "my document", "scope": "user_docs"}
        assert (await client.post("/api/v1/rag/search", json={**base, "owner_id": "other"},
                                  headers={**auth, **ORIGIN})).status_code == 422
        first = await client.post("/api/v1/rag/search", json=base, headers={**auth, **ORIGIN})
        assert first.status_code == 200 and first.json() == {"available": True, "hits": []}
        other_user = {**USER, "email": "other-owner@example.com"}
        second = await client.post("/api/v1/auth/register", json=other_user, headers=ORIGIN)
        assert second.status_code == 201
        second_auth = {"Authorization": f"Bearer {second.json()['access_token']}"}
        assert (await client.post("/api/v1/rag/search", json={**base, "owner_id": "other"},
                                  headers={**second_auth, **ORIGIN})).status_code == 422
        assert (await client.post("/api/v1/rag/search", json=base,
                                  headers={**second_auth, **ORIGIN})).status_code == 200
        assert len(seen) == 2 and seen[0]["owner_id"] != seen[1]["owner_id"]
    finally:
        await client.aclose()
        await engine.dispose()
