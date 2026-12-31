from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore", case_sensitive=False)

    app_env: str = "test"
    database_url: str = "sqlite+aiosqlite:///:memory:"
    database_direct_url: str = ""
    jwt_secret: str = Field(default="test-only-change-me-32-characters-minimum", min_length=32)
    access_token_minutes: int = Field(default=15, ge=1, le=120)
    refresh_token_days: int = Field(default=30, ge=1, le=90)
    cookie_secure: bool = True
    cookie_samesite: str = "lax"
    web_origin: str = "http://localhost:3000"
    database_max_bytes: int = Field(default=450_000_000, le=450_000_000)
    r2_max_bytes: int = Field(default=9_500_000_000, le=9_500_000_000)
    modal_monthly_limit_usd: int = Field(default=28, le=28)
    queue_backend: str = "postgres"

    @model_validator(mode="after")
    def protect_production_secret(self) -> "Settings":
        if self.app_env == "production" and self.jwt_secret.startswith("test-only"):
            raise ValueError("JWT_SECRET must be set in production")
        if self.database_url.startswith("sqlite") and self.app_env == "production":
            raise ValueError("Production requires a cloud PostgreSQL DATABASE_URL")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
