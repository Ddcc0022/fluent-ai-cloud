"""Chat SSE + tutor dialogue contracts with HTTP fakes; never live Gemini."""
import json

from httpx import ASGITransport, AsyncClient, MockTransport, Request, Response
from test_foundations import ORIGIN, USER, make_test_app

from fluent_api.config import Settings
from fluent_api.main import build_app

SECRET = "fixture-key-never-exposed-123"


def frames(raw: str) -> list[dict[str, object]]:
    return [json.loads(line[6:]) for line in raw.splitlines() if line.startswith("data: ")]


async def authed_chat(*, handler=None, google_api_key=""):
    engine, factory = await make_test_app()
    seen: list[tuple[str, str, dict[str, str], dict[str, object]]] = []

    def upstream(request: Request) -> Response:
        raw = request.read()
        seen.append((request.method, str(request.url), dict(request.headers), json.loads(raw) if raw else {}))
        if handler:
            return handler(request)
        return Response(200, json={"candidates": [{"content": {"parts": [{"text": "Let's practise! What happened next?"}]}}]})

    settings = Settings(google_api_key=google_api_key, gemini_model="gemini-3.5-flash-lite")
    client = AsyncClient(
        transport=ASGITransport(app=build_app(
            session_factory=factory,
            gateway_client=AsyncClient(transport=MockTransport(upstream)),
            settings_override=settings,
        )),
        base_url="https://test",
    )
    registered = await client.post("/api/v1/auth/register", json=USER, headers=ORIGIN)
    assert registered.status_code == 201
    return engine, client, {"Authorization": f"Bearer {registered.json()['access_token']}"}, seen


async def test_chat_without_key_is_scripted_sse_and_never_calls_provider():
    engine, client, auth, seen = await authed_chat()
    try:
        assert (await client.post("/api/v1/chat/stream", json={"message": "hello"})).status_code == 401
        response = await client.post("/api/v1/chat/stream", json={
            "message": "I go to school yesterday", "cefr": "A1", "topic": "school",
            "history": [{"role": "user", "content": "Hi"}],
        }, headers={**auth, **ORIGIN})
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["cache-control"] == "no-cache, no-store"
        stream = frames(response.text)
        assert all("delta" in item for item in stream[:-1])
        assert stream[-1] == {"done": True, "engine": "scripted:socratic-v1", "available_llm": False}
        assert "school" in "".join(str(item.get("delta", "")) for item in stream)
        assert seen == []
    finally:
        await client.aclose()
        await engine.dispose()


async def test_chat_mock_gemini_uses_header_model_system_prompt_and_history():
    engine, client, auth, seen = await authed_chat(google_api_key=SECRET)
    try:
        response = await client.post("/api/v1/chat/stream", json={
            "message": "Did you like the trip?", "cefr": "B2", "topic": "travel",
            "history": [{"role": "assistant", "content": "Tell me about your trip."}],
        }, headers={**auth, **ORIGIN})
        assert response.status_code == 200
        assert response.text.isascii()
        stream = frames(response.text)
        assert stream[-1] == {"done": True, "engine": "llm:gemini-free", "available_llm": True}
        assert "practise" in "".join(str(item.get("delta", "")) for item in stream)
        assert len(seen) == 1
        method, url, headers, body = seen[0]
        assert method == "POST"
        assert url == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
        assert headers.get("x-goog-api-key") == SECRET
        assert "authorization" not in {key.lower() for key in headers}
        assert "gia sư" in str(body["systemInstruction"]["parts"][0]["text"])
        assert "B2" in str(body["systemInstruction"]["parts"][0]["text"])
        assert body["contents"] == [
            {"role": "model", "parts": [{"text": "Tell me about your trip."}]},
            {"role": "user", "parts": [{"text": "Did you like the trip?"}]},
        ]
        assert SECRET not in response.text

        tutor = await client.post("/api/v1/tutor/dialogue/turn", json={
            "turn": 0, "cefr": "B2", "topic": "travel", "goal": "ask for a detail",
        }, headers={**auth, **ORIGIN})
        assert tutor.status_code == 200
        assert tutor.json()["engine"] == "llm:gemini-free"
        assert tutor.json()["available_llm"] is True
        assert "practise" in tutor.json()["reply"]
    finally:
        await client.aclose()
        await engine.dispose()


async def test_chat_provider_failure_and_empty_answer_fall_back_and_bad_payload_is_rejected():
    engine, client, auth, seen = await authed_chat(
        google_api_key=SECRET,
        handler=lambda request: Response(503, json={"error": {"message": "quota"}}),
    )
    try:
        bad = await client.post("/api/v1/chat/stream", json={"message": " ", "history": [
            {"role": "assistant", "content": "Hi", "forged": True},
        ]}, headers={**auth, **ORIGIN})
        assert bad.status_code == 422
        response = await client.post("/api/v1/chat/stream", json={"message": "Hello"},
                                     headers={**auth, **ORIGIN})
        assert response.status_code == 200
        assert frames(response.text)[-1] == {
            "done": True, "engine": "scripted:socratic-v1", "available_llm": False,
        }
        assert len(seen) == 1
        turn = await client.post("/api/v1/tutor/dialogue/turn", json={"turn": 0},
                                 headers={**auth, **ORIGIN})
        assert turn.status_code == 200 and turn.json()["available_llm"] is False
    finally:
        await client.aclose()
        await engine.dispose()
