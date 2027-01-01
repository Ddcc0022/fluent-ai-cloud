"""Tests for the Phase 3 zero-retention speech endpoints."""
from httpx import Response
from test_gateway import authed_gateway


async def _authed():
    return await authed_gateway(upstream=lambda _request: Response(200), service_urls={})


async def test_recognize_validates_auth_type_size_and_consent_then_returns_honest_shape():
    engine, _, client, token = await _authed()
    try:
        auth = {"Authorization": f"Bearer {token}", "Origin": "http://localhost:3000"}
        files = {"audio": ("sample.wav", b"RIFF" + b"0" * 16, "audio/wav")}

        assert (await client.post("/api/v1/speech/recognize", files=files)).status_code == 401
        assert (await client.post(
            "/api/v1/speech/recognize", json={"audio": "x"}, headers=auth,
        )).status_code == 422
        no_consent = await client.post("/api/v1/speech/recognize", files=files, headers=auth)
        assert no_consent.status_code == 200
        assert no_consent.json() == {
            "available": False, "service": "speech", "code": "audio_consent_required",
            "message": "speech service is unavailable", "transcript": None,
            "confidence": None, "engine": "none",
        }
        bad_type = await client.post(
            "/api/v1/speech/recognize",
            files={"audio": ("x.txt", b"x", "text/plain")}, headers=auth,
        )
        assert bad_type.json()["code"] == "invalid_audio_type"
        too_big = await client.post(
            "/api/v1/speech/recognize",
            files={"audio": ("big.wav", b"x" * (10 * 1024 * 1024 + 1), "audio/wav")},
            headers=auth,
        )
        assert too_big.json()["code"] == "invalid_audio_size"
        consent = await client.patch(
            "/api/v1/privacy/consent", json={"audio_sample_consent": True}, headers=auth,
        )
        assert consent.status_code == 200
        recognized = await client.post("/api/v1/speech/recognize", files=files, headers=auth)
        assert recognized.status_code == 200
        assert recognized.json() == {
            "available": False, "service": "speech", "code": "not_configured",
            "message": "speech service is unavailable", "transcript": None,
            "confidence": None, "engine": "none",
        }
    finally:
        await client.aclose()
        await engine.dispose()


async def test_feedback_shape_is_explicit_unavailable_and_has_no_invented_score():
    engine, _, client, token = await _authed()
    try:
        auth = {"Authorization": f"Bearer {token}", "Origin": "http://localhost:3000"}
        files = {"audio": ("sample.wav", b"RIFF" + b"0" * 16, "audio/wav")}
        no_consent = await client.post(
            "/api/v1/speech/feedback", files=files, data={"reference_text": "hello"}, headers=auth,
        )
        assert no_consent.status_code == 200
        assert no_consent.json()["code"] == "audio_consent_required"
        assert no_consent.json()["diff"] == [] and no_consent.json()["engine"] == "none"

        await client.patch("/api/v1/privacy/consent", json={"audio_sample_consent": True}, headers=auth)
        feedback = await client.post(
            "/api/v1/speech/feedback", files=files, data={"reference_text": "hello"}, headers=auth,
        )
        assert feedback.status_code == 200
        body = feedback.json()
        assert body == {
            "available": False, "service": "speech", "code": "not_configured",
            "message": "speech service is unavailable", "diff": [], "coaching": [],
            "engine": "none",
        }
        assert "score" not in body
        empty_ref = await client.post(
            "/api/v1/speech/feedback", files=files, data={"reference_text": " "}, headers=auth,
        )
        assert empty_ref.json()["code"] == "invalid_request"
    finally:
        await client.aclose()
        await engine.dispose()
