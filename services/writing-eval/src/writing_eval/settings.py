"""Endpoint-integrated configuration with no credentials or model paths."""

from __future__ import annotations

from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(ValueError):
    """Configuration is supplied but unsafe or malformed."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WRITING_", extra="forbid")

    languagetool_url: str | None = Field(default=None, max_length=500, repr=False)
    llm_base_url: str | None = Field(default=None, max_length=500, repr=False)
    llm_model: str = Field(default="self-hosted-writing-grader", max_length=200)
    llm_api_key: str | None = Field(default=None, max_length=500, repr=False)
    request_timeout_seconds: float = Field(default=20.0, gt=0, le=60)

    @field_validator("languagetool_url", "llm_base_url", "llm_api_key")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def validate_endpoints(self) -> Settings:
        for field_name in ("languagetool_url", "llm_base_url"):
            url = getattr(self, field_name)
            if not url:
                continue
            parsed = urlsplit(url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise ConfigurationError(f"{field_name} must be an HTTP(S) URL")
            if parsed.username or parsed.password or parsed.query or parsed.fragment:
                raise ConfigurationError(
                    f"{field_name} must not contain credentials, query, or fragment"
                )
        return self
