"""Provider/model configuration contracts. No paid fallback or model download is implicit."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Stage(StrEnum):
    VAD = "vad"
    TURN = "turn"
    STT = "stt"
    LLM = "llm"
    TTS = "tts"


class ProviderRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    stage: Stage
    provider: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=128)
    hosted_url: str | None = Field(default=None, max_length=512)
    enabled: bool = False
    gpu_required: bool = False
    streaming: bool = True
    license: str = Field(min_length=1, max_length=64)
    model_disabled: bool = False

    @model_validator(mode="after")
    def identify_target(self) -> "ProviderRecord":
        if self.enabled and self.model_disabled:
            raise ValueError("model_disabled cannot be explicitly enabled")
        if self.enabled and not self.hosted_url:
            raise ValueError("an enabled provider requires a self-hosted URL")
        if self.hosted_url and not self.hosted_url.startswith("https://"):
            raise ValueError("hosted_url must use HTTPS")
        return self


class ProviderCapabilityRegistry(BaseModel):
    """Configure-only snapshot; registration never probes, downloads, or starts a session."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    records: tuple[ProviderRecord, ...] = Field(default=(), max_length=32)

    def available(self, stage: Stage) -> tuple[ProviderRecord, ...]:
        return tuple(r for r in self.records if r.stage is stage and r.enabled)

    def unavailable(self, stage: Stage) -> bool:
        return not self.available(stage)
