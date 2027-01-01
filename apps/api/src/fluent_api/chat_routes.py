"""Free Gemini tutor with a deterministic, honest scripted fallback.

Only called from authenticated routes. Learner text is sent to the model provider
for this request; this module retains nothing in FastAPI (Worker D1 optionally
keeps a bounded TTL history). An absent key, provider error, timeout, empty
answer, or malformed payload yields the scripted tutor and ``available_llm=false``.
The API key is used only in the ``x-goog-api-key`` header and is never logged.
"""
from __future__ import annotations

import json
import secrets
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from httpx import AsyncClient, HTTPError

from fluent_api.ai_tutor import dialogue_turn
from fluent_api.schemas import ChatStreamIn

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models/"
LLM_ENGINE = "llm:gemini-free"
SCRIPTED_ENGINE = "scripted:socratic-v1"
SYSTEM_PROMPT = (
    "Bạn là gia sư tiếng Anh thân thiện cho người học Việt Nam. "
    "Trả lời ngắn gọn, ưu tiên tiếng Anh đơn giản phù hợp trình độ CEFR của người học. "
    "Khi người học viết sai tiếng Anh, chỉ ra lỗi và giải thích ngắn gọn bằng tiếng Việt, "
    "sau đó đưa câu sửa tự nhiên. Đến cuối câu trả lời, luôn hỏi lại một câu hỏi mở "
    "để người học tiếp tục trò chuyện. Không bịa nguồn hay điểm số. "
    "Không xuất HTML hay mã nguy hiểm. Luôn trả lời bằng văn bản thuần."
)


def _system_context(cefr: str | None, topic: str | None) -> str:
    return (
        f"{SYSTEM_PROMPT} Trình độ CEFR hiện tại: {cefr or 'B1'}. "
        f"Chủ đề buổi học: {topic or 'tiếng Anh hằng ngày'}."
    )


def _contents(
    message: str,
    history: list[tuple[str, str]] | tuple[tuple[str, str], ...] = (),
) -> list[dict[str, object]]:
    contents: list[dict[str, object]] = [
        {"role": "user" if role == "user" else "model", "parts": [{"text": content}]}
        for role, content in history[-12:]
    ]
    contents.append({"role": "user", "parts": [{"text": message}]})
    return contents


def _payload(
    message: str,
    history: tuple[tuple[str, str], ...],
    cefr: str | None,
    topic: str | None,
) -> dict[str, object]:
    return {
        "systemInstruction": {"parts": [{"text": _system_context(cefr, topic)}]},
        "contents": _contents(message, history),
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 320,
            "candidateCount": 1,
            
        },
    }


def _answer(payload: object) -> str:
    if not isinstance(payload, dict):
        return ""
    candidates = payload.get("candidates")
    if not isinstance(candidates, list):
        return ""
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        content = candidate.get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list):
            continue
        text = "".join(
            part["text"] for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ).strip()
        if text:
            return text[:8000]
    return ""


def _headers(key: str) -> dict[str, str]:
    return {"x-goog-api-key": key, "Content-Type": "application/json"}


async def gemini_answer(
    client: AsyncClient, *, key: str, model: str, message: str,
    history: tuple[tuple[str, str], ...], cefr: str, topic: str,
) -> str | None:
    if not key:
        return None
    try:
        response = await client.post(
            f"{GEMINI_BASE_URL}{model}:generateContent",
            headers=_headers(key),
            json=_payload(message, history, cefr, topic),
        )
        if response.status_code != 200:
            return None
        return _answer(response.json()) or None
    except (HTTPError, ValueError, TypeError, RuntimeError):
        return None


def scripted_reply(
    message: str, history: tuple[tuple[str, str], ...], cefr: str, topic: str,
) -> str:
    # Count persisted or caller-supplied turns so the fallback still advances.
    turn = sum(1 for role, _ in history if role == "user")
    reply, _ = dialogue_turn(turn, cefr, topic, "")
    return reply


def chunk_text(text: str, size: int = 160) -> list[str]:
    """Split on whitespace so clients receive a small real text stream."""
    chunks: list[str] = []
    rest = text.strip()
    while rest:
        if len(rest) <= size:
            chunks.append(rest)
            break
        cut = rest.rfind(" ", 0, size + 1)
        if cut <= 0:
            cut = size
        chunks.append(rest[:cut])
        rest = rest[cut:].lstrip()
    return chunks or [""]


async def stream_answer(
    text: str, *, engine: str, available_llm: bool,
) -> AsyncIterator[str]:
    """Yield SSE wire strings. Last frame always carries engine/availability."""
    for index, chunk in enumerate(chunk_text(text)):
        if index:
            yield "\r\n"
        yield f'data: {json.dumps({"delta": chunk}, ensure_ascii=False)}\r\n'
    done = {"done": True, "engine": engine, "available_llm": available_llm}
    yield "\r\n"
    yield f"data: {json.dumps(done, ensure_ascii=False)}\r\n\r\n"


def sse_response_headers() -> dict[str, str]:
    return {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-store",
        "X-Accel-Buffering": "no",
    }


def register_chat_routes(app, *, account_dep, limit_dep, settings, client_dep) -> None:
    """Register chat frames after auth/rate-limit so a provider failure falls back."""
    router = APIRouter(tags=["chat-tutor"])
    account_marker = Depends(account_dep)
    client_marker = Depends(client_dep)
    limit_marker = Depends(limit_dep)

    @router.post("/api/v1/chat/stream")
    async def chat_stream(
        payload: ChatStreamIn,
        request: Request,
        account=account_marker,
        client: AsyncClient = client_marker,
        _limit: None = limit_marker,
    ) -> StreamingResponse:
        del account, _limit
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") != settings.web_origin.rstrip("/"):
            raise HTTPException(status_code=403, detail="Origin is not allowed")
        history = tuple((item.role, item.content) for item in payload.history)
        answer = await gemini_answer(
            client, key=settings.google_api_key, model=settings.gemini_model,
            message=payload.message, history=history, cefr=payload.cefr, topic=payload.topic,
        )
        if answer:
            return StreamingResponse(
                stream_answer(answer, engine=LLM_ENGINE, available_llm=True),
                media_type="text/event-stream; charset=utf-8",
                headers=sse_response_headers(),
            )
        text = scripted_reply(payload.message, history, payload.cefr, payload.topic)
        return StreamingResponse(
            stream_answer(text, engine=SCRIPTED_ENGINE, available_llm=False),
            media_type="text/event-stream; charset=utf-8",
            headers=sse_response_headers(),
        )

    @router.post("/api/v1/chat/nonstream")
    async def chat_nonstream(
        payload: ChatStreamIn,
        request: Request,
        client: AsyncClient = client_marker,
    ) -> dict[str, object]:
        """Same engine decision as /chat/stream but a single JSON reply.

        Used by the Cloudflare Worker when Gemini rejects its colo location
        (HK 400 user location not supported); Worker keeps its own D1 history.
        """
        supplied = (request.headers.get("x-worker-proxy") or "").strip()
        expected = settings.worker_proxy_token
        if not expected or not secrets.compare_digest(supplied, expected):
            raise HTTPException(status_code=401, detail="Worker proxy token required")
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") != settings.web_origin.rstrip("/"):
            raise HTTPException(status_code=403, detail="Origin is not allowed")
        history = tuple((item.role, item.content) for item in payload.history)
        answer = await gemini_answer(
            client, key=settings.google_api_key, model=settings.gemini_model,
            message=payload.message, history=history, cefr=payload.cefr, topic=payload.topic,
        )
        if answer:
            return {"reply": answer, "engine": LLM_ENGINE, "available_llm": True}
        return {
            "reply": scripted_reply(payload.message, history, payload.cefr, payload.topic),
            "engine": SCRIPTED_ENGINE, "available_llm": False,
        }

    app.include_router(router)
