"""Validated contracts for the Prompt 8 service; outputs are plain structured fields."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from fluent_voice.capabilities import ProviderRecord


class Branch(StrEnum):
    CLOUD_WEBRTC = "cloud_webrtc"
    OPT_IN_LOCAL = "opt_in_local"
    CLOUD_WEB_SPEECH = "cloud_web_speech"


class CallScopeMode(StrEnum):
    LESSON_ONLY = "lesson_only"
    USER_DOCS = "user_docs"
    GLOBAL_KNOWLEDGE = "global_knowledge"


class CallScope(BaseModel):
    """Verified server identity plus explicit scope; no implicit body-only authorization."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: str = Field(min_length=1, max_length=128)
    mode: CallScopeMode
    lesson_id: str | None = Field(default=None, min_length=1, max_length=128)
    document_ids: tuple[str, ...] = Field(default=(), max_length=10)

    @model_validator(mode="after")
    def require_scope_resource(self) -> "CallScope":
        if self.mode is CallScopeMode.LESSON_ONLY and self.lesson_id is None:
            raise ValueError("lesson_id is required for lesson_only")
        if self.mode is CallScopeMode.USER_DOCS and not self.document_ids:
            raise ValueError("document_ids is required for user_docs")
        if self.mode is not CallScopeMode.USER_DOCS and self.document_ids:
            raise ValueError("document_ids are only valid for user_docs")
        if len(set(self.document_ids)) != len(self.document_ids):
            raise ValueError("document_ids must be unique")
        return self


class RagSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    scope: CallScope
    query: str = Field(min_length=1, max_length=2_000)
    limit: int = Field(default=3, ge=1, le=3)


class RagMatch(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    chunk_id: str = Field(min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=8_000)
    citation: str = Field(min_length=1, max_length=512)
    score: float = Field(allow_inf_nan=False)


class RagSearchResult(BaseModel):
    """Adapter DTO; the service, not the source, enforces the three-item response."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    scope: CallScope
    matches: tuple[RagMatch, ...] = Field(default=())


class RagSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    scope: CallScope
    matches: tuple[RagMatch, ...] = Field(max_length=3)
    status: Literal["ok", "unavailable"] = "ok"
    message: str = ""


class CapabilitySnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    providers: tuple[ProviderRecord, ...] = Field(default=(), max_length=32)


class ClientRouteRequest(BaseModel):
    """A browser supplies device capability facts, not a server identity."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    platform: Literal["ios", "android", "windows", "macos", "linux", "unknown"] = "unknown"
    user_agent: str = Field(default="", max_length=512)
    available_memory_mb: int | None = Field(default=None, ge=0, le=1_000_000)
    network_online: bool = True
    local_requested: bool = False
    local_opt_in: bool = False
    local_local_memory_gb: float | None = Field(default=None, ge=0.0, le=64.0)

    @model_validator(mode="after")
    def detect_ios_from_agent(self) -> "ClientRouteRequest":
        if self.platform == "unknown":
            agent = self.user_agent.lower()
            if any(token in agent for token in ("iphone", "ipad", "mac os x", "macintosh")):
                raise ValueError("iOS platform was not identified locally")
        return self


class RouteDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    branch: Branch
    transport: Literal["webrtc", "browser_speech"] | None
    model_download_bytes: int = 0
    explicit_user_choice: bool = False
    fallback_chain: tuple[Branch, ...] = ()
    reason: str


class CapabilityReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    stage: Literal["vad", "turn", "stt", "llm", "tts"]
    state: Literal["available", "unavailable"]
    provider: str | None = None
    notes: str | None = None
