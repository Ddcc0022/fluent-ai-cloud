"""Validated, versioned contract for speech-evaluation endpoints."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Score = Annotated[float, Field(ge=0, le=100)]
Second = Annotated[float, Field(ge=0)]
WordId = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CapabilityState(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class Capability(StrictModel):
    name: Literal[
        "audio_validation",
        "forced_alignment",
        "gop_pllr",
        "f0_intensity_dtw",
        "free_client_fallback",
    ]
    state: CapabilityState
    reason: str | None = Field(default=None, min_length=1, max_length=240)
    model: str | None = Field(default=None, min_length=1, max_length=128)
    probe: bool = False

    @model_validator(mode="after")
    def unavailable_has_reason(self) -> Capability:
        if self.state is CapabilityState.UNAVAILABLE and not self.reason:
            raise ValueError("an unavailable capability must explain why it is unavailable")
        return self


class FallbackNote(StrictModel):
    """Do not present the free/client path as calibrated model scoring."""

    kind: Literal["explicit_unavailable", "free_only"]
    available: bool
    summary_vi: str = Field(min_length=1, max_length=600)
    limitations: list[str] = Field(min_length=1, max_length=12)


class ProviderStatus(StrictModel):
    requested_model: str
    model_available: bool
    calibration_verified: bool
    audio_is_normalized_16k_mono_pcm: bool
    capability: Capability
    fallback: FallbackNote


class CapabilitiesResponse(StrictModel):
    contract_version: Literal["2026-12-31"] = "2026-12-31"
    capabilities: list[Capability]
    paid_api_used: Literal[False] = False
    external_audio_downloads: Literal[False] = False
    local_model_storage: Literal[False] = False
    accuracy_claim: Literal["not_validated"] = "not_validated"


class WordAlignment(StrictModel):
    id: WordId
    text: str = Field(min_length=1, max_length=80)
    ipa: str = Field(min_length=1, max_length=120)
    start_s: Second
    end_s: Second
    confidence: Annotated[float, Field(ge=0, le=1)]

    @model_validator(mode="after")
    def ordered_interval(self) -> WordAlignment:
        if self.end_s <= self.start_s:
            raise ValueError("word end_s must be after start_s")
        return self


class ReferenceSpec(StrictModel):
    segment_id: str = Field(min_length=1, max_length=128)
    reference_text: str = Field(min_length=1, max_length=2000)
    words: list[WordAlignment] = Field(min_length=1, max_length=120)
    duration_s: Second = Field(gt=0, le=300)


class AlignLessonRequest(StrictModel):
    lesson_id: str = Field(min_length=1, max_length=128)
    segment_id: str = Field(min_length=1, max_length=128)
    reference_text: str = Field(min_length=1, max_length=2000)
    reference_audio_asset: str = Field(min_length=1, max_length=512)
    reference_words: list[WordAlignment] = Field(default_factory=list, max_length=120)

    @model_validator(mode="after")
    def text_and_bounds(self) -> AlignLessonRequest:
        reference = " ".join(self.reference_text.split())
        if len(reference) > 2000:
            raise ValueError("reference_text is longer than the 2000-character limit")
        ids = [word.id for word in self.reference_words]
        if len(ids) != len(set(ids)):
            raise ValueError("reference word ids must be unique")
        for word in self.reference_words:
            if word.text.lower().strip(".,!?;:\"'()[]") not in reference.lower():
                raise ValueError(f"word {word.id} is not in reference_text")
        return self


class AlignLessonResponse(StrictModel):
    contract_version: Literal["2026-12-31"] = "2026-12-31"
    status: Literal["aligned", "unavailable"]
    lesson_id: str
    segment_id: str
    alignment: list[WordAlignment]
    reference_f0_hz: list[Annotated[float, Field(gt=0, le=2000)]]
    f0_frame_hz: Annotated[float, Field(gt=0, le=1000)] | None
    normalized_duration_s: Second | None
    provider: ProviderStatus
    error: ServiceError | None = None

    @model_validator(mode="after")
    def availability_is_consistent(self) -> AlignLessonResponse:
        if self.status == "unavailable" and (self.alignment or self.error is None):
            raise ValueError("unavailable alignment has no alignment and needs an error")
        if self.status == "aligned" and (not self.alignment or self.error is not None):
            raise ValueError("aligned response needs alignment and no error")
        if len(self.reference_f0_hz) != len(self.alignment) and self.status == "aligned":
            raise ValueError("reference_f0_hz must follow the aligned word grid")
        return self


class PhonemeAssessment(StrictModel):
    symbol: str = Field(min_length=1, max_length=24)
    start_s: Second
    end_s: Second
    gop_pllr: float = Field(description="Log-likelihood ratio from a working acoustic model")
    score: Score
    status: Literal["assessed", "fallback"]

    @model_validator(mode="after")
    def ordered_interval(self) -> PhonemeAssessment:
        if self.end_s <= self.start_s:
            raise ValueError("phoneme end_s must be after start_s")
        return self


class WordAssessment(StrictModel):
    id: WordId
    text: str = Field(min_length=1, max_length=80)
    ipa: str = Field(min_length=1, max_length=120)
    start_s: Second
    end_s: Second
    score: Score
    gop_pllr: float
    status: Literal["assessed", "fallback"]
    phonemes: list[PhonemeAssessment] = Field(min_length=1, max_length=32)
    coaching_vi: str | None = Field(default=None, max_length=500)


class Scores(StrictModel):
    accuracy: Score
    fluency: Score
    completeness: Score
    stress: Score
    overall: Score


class PitchPoint(StrictModel):
    t_s: Second
    reference_hz: Annotated[float, Field(gt=0, le=2000)] | None
    student_hz: Annotated[float, Field(gt=0, le=2000)] | None


class PitchTrack(StrictModel):
    """F0 is excluded during unvoiced frames, never filled with synthetic speech."""

    frame_hz: Annotated[float, Field(gt=0, le=1000)]
    points: list[PitchPoint] = Field(max_length=30_000)
    student_f0_hz: list[Annotated[float, Field(gt=0, le=2000)]] = Field(max_length=30_000)
    dtw_path: list[tuple[int, int]] = Field(max_length=60_000)


class EvaluateShadowingResponse(StrictModel):
    contract_version: Literal["2026-12-31"] = "2026-12-31"
    status: Literal["scored", "unavailable"]
    segment_id: str
    words: list[WordAssessment]
    scores: Scores | None
    intonation: Score | None
    wpm: float | None = Field(default=None, ge=0, le=1000)
    pitch: PitchTrack | None
    coaching_vi: list[str] = Field(max_length=12)
    provider: ProviderStatus
    error: ServiceError | None = None

    @model_validator(mode="after")
    def availability_is_consistent(self) -> EvaluateShadowingResponse:
        if self.status == "unavailable" and (self.scores is not None or self.error is None):
            raise ValueError("an unavailable evaluation has no scores and needs an error")
        if self.status == "scored":
            required = (len(self.words), self.scores, self.intonation, self.pitch)
            if self.error is not None or not all(required):
                raise ValueError("a scored evaluation needs every score, word, pitch and no error")
        return self


class ServiceError(StrictModel):
    code: Literal[
        "service_unavailable",
        "model_unavailable",
        "external_audio_download_blocked",
        "audio_processing_unavailable",
        "provider_error",
    ]
    message: str = Field(min_length=1, max_length=240)
    request_id: str = Field(min_length=1, max_length=64)


class ValidationProblem(StrictModel):
    code: Literal["invalid_request"]
    message: str = Field(min_length=1, max_length=240)
    request_id: str
    field: str | None = Field(default=None, max_length=160)


class AudioValidationLimits(StrictModel):
    content_types: list[str]
    max_binary_bytes: int
    min_duration_s: float
    max_duration_s: float
    target: str


class RetrievedAlignmentOut(StrictModel):
    """Prealigned lesson data needed for an evaluation request."""

    words: list[WordAlignment] = Field(min_length=1, max_length=120)
    duration_s: Second = Field(gt=0, le=300)
    reference_f0_hz: list[Annotated[float, Field(gt=0, le=2000)]] = Field(max_length=120)
    f0_frame_hz: Annotated[float, Field(gt=0, le=1000)] | None
    calibrated: bool
    reference_audio_asset: str = Field(min_length=1, max_length=512)
    audio_reference_url: str | None = None
