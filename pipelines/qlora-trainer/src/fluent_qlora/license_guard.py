"""Fail-closed licensing and provenance checks; no network or dataset access."""

from __future__ import annotations

import re
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

LicenseTier = Literal["commercial_safe", "verify_commercial", "research_non_commercial"]

_BLOCKED_NAMES = (
    "oxford 3000",
    "oxford 5000",
    "opensubtitles",
    "xtts-v2",
    "breeze tts 2",
    "ten vad",
    "piper",
    "unsloth studio",
    "llama 4",
    "mistral large 4",
)
_SAFE_EXPRESSION = re.compile(
    r"^(?:CC0-1\.0|MIT|Apache-2\.0|BSD-[234]-Clause|CC-BY-4\.0|CC-BY-SA-4\.0)$",
    re.IGNORECASE,
)


def blocked_source_name(value: str) -> str | None:
    """Return the hard-blocked source rule that matches, if any."""

    normalized = " ".join(re.split(r"[-_/]+", value.casefold()))
    for blocked in _BLOCKED_NAMES:
        if normalized == blocked or normalized.startswith(f"{blocked} ") or blocked in normalized:
            return blocked
    return None


def verified_commercial_license(expression: str) -> bool:
    """Allow common reviewed commercial expressions; unknown copies stay blocked."""

    parts = [part.strip() for part in expression.split(" OR ")]
    return bool(parts) and all(_SAFE_EXPRESSION.fullmatch(part) for part in parts)


def public_https_url(value: str) -> bool:
    parsed = urlsplit(value)
    return (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and not parsed.username
        and not parsed.password
        and parsed.port is None
        and not parsed.path.startswith("//")
        and not value.endswith("/")
    )


NonBlank = Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]


class LicenseMetadata(BaseModel):
    """Exact six-column data licensing contract for training rows and manifests."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    source_name: NonBlank
    source_url: NonBlank
    license: NonBlank
    license_tier: LicenseTier
    usage_policy: NonBlank
    commercial_safe: bool

    @model_validator(mode="after")
    def validate_license_claims(self) -> LicenseMetadata:
        blocked = blocked_source_name(self.source_name)
        if blocked:
            raise ValueError(f"blocked-student-or-model-source:{blocked}")
        if not public_https_url(self.source_url):
            raise ValueError("license-source-url-must-be-public-https")
        if self.commercial_safe != (self.license_tier == "commercial_safe"):
            raise ValueError("commercial-safe-flag-mismatches-license-tier")
        if self.commercial_safe and not verified_commercial_license(self.license):
            raise ValueError("commercial-source-requires-reviewed-commercial-expression")
        return self

    def training_blockers(self) -> list[str]:
        problems: list[str] = []
        if self.license_tier != "commercial_safe" or not self.commercial_safe:
            problems.append("license-not-commercial-safe")
        if not getattr(self, "rights_verified", False):
            problems.append("rights-not-human-verified")
        return problems


class DatasetRecord(LicenseMetadata):
    """One normalized conversation plus the six source/license fields."""

    rights_verified: bool = False
    id: NonBlank
    split: Literal["train", "eval"]
    messages: list[ChatMessage] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_messages(self) -> DatasetRecord:
        if len(self.messages) < 2:
            raise ValueError("conversation-requires-at-least-two-messages")
        if self.messages[0].role != "user" or self.messages[-1].role != "assistant":
            raise ValueError("conversation-must-start-user-and-end-assistant")
        return self


class ChatMessage(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    role: Literal["system", "user", "assistant"]
    content: NonBlank


DatasetRecord.model_rebuild()

__all__ = [
    "ChatMessage",
    "DatasetRecord",
    "LicenseMetadata",
    "blocked_source_name",
    "public_https_url",
    "verified_commercial_license",
]
