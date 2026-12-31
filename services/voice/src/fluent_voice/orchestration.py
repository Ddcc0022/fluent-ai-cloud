"""Pipecat transport-neutral call-plan contract; this module opens no WebRTC sessions."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from fluent_voice.capabilities import ProviderCapabilityRegistry, ProviderRecord, Stage
from fluent_voice.models import CallScope, CapabilityReport


class Transport(StrEnum):
    SMALL_WEBRTC = "small_webrtc"
    LIVEKIT = "livekit"


class CallPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    scope: CallScope
    transport: Transport = Transport.SMALL_WEBRTC
    voice_speed: float = Field(default=1.0, ge=0.8, le=1.0)
    native_s2s_requested: bool = False


class CallPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    state: str
    transport: Transport | None = None
    pipeline_order: tuple[str, ...]
    cancellation_frame: str = "UPSTREAM cancel frame"
    max_scaledown_window_seconds: int = Field(default=60, ge=1, le=60)
    rag_status_limit: int = Field(default=3, ge=1, le=3)
    stages: tuple[CapabilityReport, ...] = Field(max_length=5)
    telemetry_spans: tuple[str, ...] = ("VAD", "Smart Turn", "STT", "LLM", "TTS", "WebRTC")
    fallback_branch: str | None = None
    message: str = ""


class CallPlanBuilder:
    STATES = (Stage.VAD, Stage.TURN, Stage.STT, Stage.LLM, Stage.TTS)

    @classmethod
    def build(cls, request: CallPlanRequest, registry: ProviderCapabilityRegistry) -> CallPlan:
        reports = tuple(
            cls._report(stage, registry.available(stage)) for stage in cls.STATES
        )
        missing = [report.stage for report in reports if report.state == "unavailable"]
        if missing:
            return CallPlan(
                state="unavailable",
                pipeline_order=(),
                stages=reports,
                fallback_branch="cloud_web_speech",
                message="no enabled self-hosted providers for " + ", ".join(missing),
            )
        return CallPlan(
            state="planned",
            transport=request.transport,
            pipeline_order=(
                "SileroVADAnalyzer",
                "PipecatSmartTurnV3",
                registry.available(Stage.STT)[0].model,
                registry.available(Stage.LLM)[0].model,
                registry.available(Stage.TTS)[0].model,
                request.transport.value,
            ),
            stages=reports,
        )

    @staticmethod
    def _report(stage: Stage, available: tuple[ProviderRecord, ...]) -> CapabilityReport:
        if available:
            selected = available[0]
            return CapabilityReport(
                stage=stage.value,
                state="available",
                provider=f"{selected.provider}/{selected.model}",
                notes="configured self-hosted capability; not probed",
            )
        return CapabilityReport(
            stage=stage.value,
            state="unavailable",
            notes="no enabled self-hosted provider; no paid or hidden fallback",
        )
