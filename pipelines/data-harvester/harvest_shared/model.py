"""Wire contracts with no default commercial decision."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

SIX_LICENSE_FIELDS = frozenset(
    {"source_name", "source_url", "license", "license_tier", "usage_policy", "commercial_safe"}
)
LICENSE_TIERS = frozenset({"commercial_safe", "verify_commercial", "research_non_commercial"})
BLOCKED_SOURCE_MARKERS = (
    "oxford3000",
    "oxford5000",
    "oxford-3000",
    "oxford-5000",
    "oxford 3000",
    "oxford 5000",
    "opensubtitles",
    "youtube.com/watch",
    "youtube.com/shorts/",
    "youtu.be/",
)


class Destination(StrEnum):
    DRY_RUN = "dry-run"
    HF = "hf"
    R2 = "r2"
    POSTGRES = "postgres"


class CommercialOnly(StrEnum):
    NO = "no"
    YES = "yes"


class RejectionReason(StrEnum):
    MISSING_LICENSE = "missing_license"
    INVALID_LICENSE = "invalid_license"
    NON_COMMERCIAL = "non_commercial"
    BLOCKED_SOURCE = "blocked_source"
    GARBAGE_TEXT = "garbage_text"
    TOO_SHORT = "too_short"
    TOO_LONG = "too_long"
    DUPLICATE = "duplicate"


class HarvestRecord(BaseModel):
    """Every row emitted must carry all six trust anchors, without heuristic defaults."""

    model_config = ConfigDict(extra="allow", str_strip_whitespace=True)

    # Empty strings are included deliberately: rejecting them must not require Pydantic coercion.
    source_name: str = ""
    source_url: str = ""
    license: str = ""
    license_tier: str = ""
    usage_policy: str = ""
    commercial_safe: bool | None = None

    @field_validator("commercial_safe", mode="before")
    @classmethod
    def strict_boolean(cls, value: object) -> object:
        # No bool("false"), bool(1), or truthiness. Only literal booleans are licensed metadata.
        if value is None or isinstance(value, bool):
            return value
        raise ValueError("commercial_safe must be a literal boolean")

    @model_validator(mode="after")
    def valid_license(self) -> HarvestRecord:
        for field in SIX_LICENSE_FIELDS:
            value = getattr(self, field)
            if value is None or (isinstance(value, str) and not value.strip()):
                raise ValueError(f"missing required license field: {field}")
        if self.license_tier not in LICENSE_TIERS:
            raise ValueError("unknown license tier")
        if not isinstance(self.commercial_safe, bool):
            raise ValueError("commercial_safe must be a bare boolean")
        # Explicit metadata has to agree with itself; tier cannot upgrade a boolean.
        if self.commercial_safe and self.license_tier != "commercial_safe":
            raise ValueError("commercial_safe conflicts with license_tier")
        if not self.commercial_safe and self.license_tier == "commercial_safe":
            raise ValueError("commercial_safe conflicts with license_tier")
        if self.license_tier != "commercial_safe" and self.usage_policy != "research_only":
            raise ValueError("non-commercial tiers must use the research_only usage policy")
        return self


@runtime_checkable
class Counter(Protocol):
    def increment(self, reason: RejectionReason) -> None: ...


type RunDate = datetime
