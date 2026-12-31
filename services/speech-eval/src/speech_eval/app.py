"""Stateless FastAPI boundary. The host owns auth, quotas, reference storage and workers."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic_settings import BaseSettings, SettingsConfigDict

from .adapters import EvaluationAdapters
from .evaluation import (
    align_lesson,
    evaluate_shadowing,
    validate_reference,
)
from .schemas import (
    AlignLessonRequest,
    AlignLessonResponse,
    AudioValidationLimits,
    CapabilitiesResponse,
    Capability,
    CapabilityState,
    EvaluateShadowingResponse,
    ReferenceSpec,
    ValidationProblem,
)
from .validation import (
    ALLOWED_CONTENT_TYPES,
    MAX_AUDIO_BYTES,
    MAX_AUDIO_DURATION_SECONDS,
    read_audio_upload,
)


class SpeechEvalSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SPEECH_EVAL_", extra="forbid")

    requested_model: str = "unconfigured"
    max_response_examples: int = 3


def _validation_field(error: dict[str, Any]) -> str | None:
    location = error.get("loc", ())
    if not location:
        return None
    return ".".join(str(part) for part in location)[:160]


async def _capabilities(
    adapters: EvaluationAdapters, calibrated: bool, requested_model: str
) -> list[Capability]:
    """Probe model adapters so a configured-but-unavailable worker is never advertised."""
    deep = (
        await _probe(adapters.aligner, adapters.aligner_probe)
        and await _probe(adapters.scorer, adapters.scorer_probe)
        and await _probe(adapters.reference_processor, adapters.reference_processor_probe)
    )
    reference_decode = await _probe(
        adapters.reference_processor, adapters.reference_processor_probe
    )
    return [
        Capability(
            name="audio_validation",
            state=CapabilityState.AVAILABLE,
            reason="MIME/container/size checks are not acoustic validation.",
        ),
        Capability(
            name="gop_pllr",
            state=CapabilityState.AVAILABLE if deep else CapabilityState.UNAVAILABLE,
            reason=None if deep else "An approved aligner/scorer worker is not connected.",
            model=requested_model if deep else None,
        ),
        Capability(
            name="f0_intensity_dtw",
            state=CapabilityState.AVAILABLE if calibrated and deep else CapabilityState.UNAVAILABLE,
            reason=(
                None
                if calibrated and deep
                else "A free self-hosted worker and its calibration evidence are required."
            ),
            model=requested_model if calibrated and deep else None,
        ),
        Capability(
            name="free_client_fallback",
            state=CapabilityState.UNAVAILABLE,
            reason="A bounded client extract is not an alias for GOP/PLLR grading.",
        ),
        Capability(
            name="forced_alignment",
            state=CapabilityState.AVAILABLE
            if reference_decode and await _probe(adapters.aligner, adapters.aligner_probe)
            else CapabilityState.UNAVAILABLE,
            reason=None if reference_decode else "No approved aligner/PCM worker is connected.",
            model=requested_model if reference_decode else None,
        ),
    ]


async def _probe(adapter: object, probe: object) -> bool:
    if adapter is None:
        return False
    if probe is None:
        return True
    try:
        return bool(await probe.available())  # type: ignore[misc]
    except Exception:
        return False


def create_app(
    *,
    adapters: EvaluationAdapters | None = None,
    settings: SpeechEvalSettings | None = None,
    calibrated: bool = False,
    check_gpu_probe: bool = False,
) -> FastAPI:
    """Inject adapters in a cloud host; their absence yields an explicit unavailable view."""
    configured = settings or SpeechEvalSettings()
    providers = adapters or EvaluationAdapters()
    limits = AudioValidationLimits(
        content_types=[*ALLOWED_CONTENT_TYPES],
        max_binary_bytes=MAX_AUDIO_BYTES,
        min_duration_s=0.05,
        max_duration_s=MAX_AUDIO_DURATION_SECONDS,
        target="16000 Hz, single-channel signed linear PCM16",
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if check_gpu_probe:
            # A local GPU probe is not evidence of an approved worker.
            await asyncio.sleep(0)
        yield

    app = FastAPI(title="Fluent speech evaluation", version="0.1.0", lifespan=lifespan)
    app.state.adapters = providers

    @app.middleware("http")
    async def request_context(request: Request, call_next: Any) -> Any:
        request.state.request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exception: HTTPException) -> JSONResponse:
        detail = exception.detail
        if isinstance(detail, dict) and isinstance(detail.get("code"), str):
            code = detail["code"]
            message = str(detail.get("message", "Invalid request."))
        else:
            code, message = "http_error", str(detail)
        return error_response(request, code, message, exception.status_code)

    @app.exception_handler(RequestValidationError)
    async def request_error(request: Request, exception: RequestValidationError) -> JSONResponse:
        first = exception.errors()[0] if exception.errors() else {}
        response = ValidationProblem(
            message="The request does not match the speech-eval contract.",
            request_id=request.state.request_id,
            field=_validation_field(first),
        )
        return JSONResponse(status_code=422, content=response.model_dump(mode="json"))

    @app.exception_handler(Exception)
    async def safe_error(request: Request, _exception: Exception) -> JSONResponse:
        # Do not echo upload bytes, filenames, credentials, or upstream tracebacks.
        return error_response(request, "provider_error", "Speech evaluation did not complete.", 500)

    @app.get("/healthz", tags=["operations"], response_model=CapabilitiesResponse)
    async def health() -> CapabilitiesResponse:
        return CapabilitiesResponse(
            capabilities=await _capabilities(providers, calibrated, configured.requested_model)
        )

    unavailable_align = {
        503: {"model": AlignLessonResponse, "description": "Explicit unavailability"},
        413: {"description": "Audio too large"},
        415: {"description": "Unsupported MIME"},
        422: {"description": "Invalid request contract"},
    }
    unavailable_eval = {
        503: {"model": EvaluateShadowingResponse, "description": "Explicit unavailability"},
        413: {"description": "Audio too large"},
        415: {"description": "Unsupported MIME"},
        422: {"description": "Invalid request contract"},
    }

    @app.post(
        "/v1/align/lesson",
        tags=["speech"],
        response_model=AlignLessonResponse,
        responses=unavailable_align,
    )
    async def align_lesson_json(request: Request, body: AlignLessonRequest) -> JSONResponse:
        """Honest unavailable result for a batch request without in-memory audio bytes."""
        return await _align_response(request, providers, configured, body, audio=None)

    @app.post(
        "/v1/align/lesson/upload",
        tags=["speech"],
        response_model=AlignLessonResponse,
        responses=unavailable_align,
    )
    @app.post(
        "/v1/align/lesson",
        tags=["speech"],
        response_model=AlignLessonResponse,
        include_in_schema=False,
    )
    async def align_lesson_upload(
        request: Request,
        lesson_id: Annotated[str, Form()],
        segment_id: Annotated[str, Form()],
        reference_text: Annotated[str, Form()],
        reference_audio_asset: Annotated[str, Form()],
        audio: Annotated[UploadFile, File()],
    ) -> JSONResponse:
        """Only uploaded bytes reach a worker. The asset field is metadata, never fetched."""
        try:
            body = AlignLessonRequest(
                lesson_id=lesson_id,
                segment_id=segment_id,
                reference_text=reference_text,
                reference_audio_asset=reference_audio_asset,
            )
        except ValueError:
            return error_response(
                request, "invalid_request", "The lesson alignment form is invalid.", 422
            )
        buffer = await read_audio_upload(audio, limits)
        return await _align_response(request, providers, configured, body, audio=buffer)

    @app.post(
        "/v1/evaluate/shadowing",
        tags=["speech"],
        response_model=EvaluateShadowingResponse,
        responses=unavailable_eval,
    )
    async def evaluate(
        request: Request,
        segment_id: Annotated[str, Form()],
        reference_text: Annotated[str, Form()],
        duration_s_text: Annotated[Any, Form(alias="duration_s")] = None,
        audio: Annotated[UploadFile | None, File()] = None,
    ) -> JSONResponse:
        if audio is None:
            return error_response(request, "invalid_request", "The audio file is required.", 422)
        try:
            duration_s = None if duration_s_text is None else float(duration_s_text)
        except (TypeError, ValueError):
            duration_s = None
        if (
            not segment_id
            or len(segment_id) > 128
            or not reference_text
            or len(reference_text) > 2000
        ):
            return error_response(
                request, "invalid_request", "Invalid segment or reference text.", 422
            )
        if any(ord(value) < 32 and value not in "\n\r\t" for value in reference_text):
            return error_response(
                request, "invalid_request", "Control characters are not allowed.", 422
            )
        if duration_s is not None and not 0.05 <= duration_s <= 30:
            return error_response(
                request, "invalid_request", "Duration is outside 0.05–30 seconds.", 422
            )
        buffer = await read_audio_upload(audio, limits)
        if buffer.content_type != "audio/webm" and buffer.content[:4] == b"RIFF":
            from .validation import inspect_wav_header

            try:
                duration = inspect_wav_header(buffer.content)
            except ValueError:
                return error_response(
                    request, "invalid_audio_container", "The WAV header is invalid.", 422
                )
            if not 0.05 <= duration <= 30:
                return error_response(
                    request, "invalid_audio_duration", "Audio is outside 0.05–30 seconds.", 422
                )
        reference_meta = None
        if providers.references is not None:
            reference_meta = await providers.references.get(segment_id, "unknown")
        reference = None
        if reference_meta is not None:
            reference = ReferenceSpec(
                segment_id=segment_id,
                reference_text=reference_text,
                words=reference_meta.words,
                duration_s=reference_meta.duration_s,
            )
            try:
                validate_reference(reference, reference_meta.reference_f0_hz)
            except ValueError:
                return error_response(
                    request, "invalid_reference", "Stored reference fails validation.", 422
                )
        response = await evaluate_shadowing(
            segment_id=segment_id,
            reference_text=" ".join(reference_text.split()),
            reference=reference,
            reference_meta=reference_meta,
            student=buffer,
            audio_validated=True,
            adapters=providers,
            request_id=request.state.request_id,
            student_duration_s=duration_s,
            requested_model=configured.requested_model,
        )
        return JSONResponse(
            status_code=503 if response.status == "unavailable" else 200,
            content=response.model_dump(mode="json"),
        )

    return app


async def _align_response(
    request: Request,
    providers: EvaluationAdapters,
    configured: SpeechEvalSettings,
    body: AlignLessonRequest,
    *,
    audio: Any,
) -> JSONResponse:
    response = await align_lesson(
        body,
        providers,
        request_id=request.state.request_id,
        audio=audio,
        audio_validated=audio is not None,
        requested_model=configured.requested_model,
    )
    return JSONResponse(
        status_code=503 if response.status == "unavailable" else 200,
        content=response.model_dump(mode="json"),
    )


def error_response(request: Request, code: str, message: str, status_code: int) -> JSONResponse:
    payload = {
        "code": code,
        "message": message[:240],
        "request_id": request.state.request_id,
    }
    return JSONResponse(status_code=status_code, content=payload)


app = create_app()
