"""Authenticated, zero-retention speech endpoints.

The server never stores the uploaded bytes. Until an ASR worker is configured,
valid requests receive an explicit unavailable envelope (except the
``not_configured`` shape requested for the call fallback) so clients never
mistake silence for a transcript.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile

from fluent_api.auth import require_same_origin
from fluent_api.config import Settings

MAX_AUDIO_BYTES = 10 * 1024 * 1024
AUDIO_TYPES = frozenset({"audio/mpeg", "audio/wav", "audio/webm", "audio/ogg"})


def _not_configured() -> dict[str, object]:
    return {
        "available": False,
        "service": "speech",
        "code": "not_configured",
        "message": "speech service is unavailable",
    }


def _recognize_unavailable(code: str) -> dict[str, object]:
    return {
        **_not_configured(),
        "code": code,
        "transcript": None,
        "confidence": None,
        "engine": "none",
    }


def _feedback_unavailable(code: str) -> dict[str, object]:
    return {
        **_not_configured(),
        "code": code,
        "diff": [],
        "coaching": [],
        "engine": "none",
    }


def register_speech_routes(app, *, account_dep, settings: Settings) -> None:
    """Register the Phase 3 speech routes against the app's owner dependency."""
    router = APIRouter(prefix="/api/v1/speech", tags=["speech"])
    account_marker = Depends(account_dep)

    async def valid_audio(audio: UploadFile) -> tuple[bytes, str | None]:
        """Return only a size/type-checked buffer; the caller never persists it."""
        if audio.content_type not in AUDIO_TYPES:
            return b"", "invalid_audio_type"
        body = await audio.read(MAX_AUDIO_BYTES + 1)
        if not body or len(body) > MAX_AUDIO_BYTES:
            return b"", "invalid_audio_size"
        return body, None

    @router.post("/recognize")
    async def speech_recognize(
        request: Request,
        audio: Annotated[UploadFile, File()],
        account=account_marker,
    ) -> dict[str, object]:
        require_same_origin(request, settings)
        body, invalid = await valid_audio(audio)
        if invalid:
            return _recognize_unavailable(invalid)
        del body  # zero-retention: the buffer is only validated, never stored
        if not account.audio_sample_consent:
            return _recognize_unavailable("audio_consent_required")
        # No ASR model is configured in this deployment. Return the stable
        # fallback contract rather than inventing a transcript or confidence.
        return _recognize_unavailable("not_configured")

    @router.post("/feedback")
    async def speech_feedback(
        request: Request,
        audio: Annotated[UploadFile, File()],
        reference_text: Annotated[str, Form(max_length=2_000)],
        account=account_marker,
    ) -> dict[str, object]:
        require_same_origin(request, settings)
        body, invalid = await valid_audio(audio)
        if invalid:
            return _feedback_unavailable(invalid)
        del body  # zero-retention: the buffer is only validated, never stored
        if not account.audio_sample_consent:
            return _feedback_unavailable("audio_consent_required")
        if not reference_text.strip():
            return _feedback_unavailable("invalid_request")
        # Deterministic word diff requires an ASR transcript, which is not
        # available here; never fabricate a diff or a score.
        return _feedback_unavailable("not_configured")

    app.include_router(router)
