import ipaddress
from functools import lru_cache
from urllib.parse import urlsplit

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
    # Empty roots are the default; the API never calls services on startup.
    service_urls: dict[str, str] = Field(default_factory=dict)
    gateway_allowed_hosts: tuple[str, ...] = Field(default_factory=tuple)
    service_gateway_timeout_seconds: float = Field(default=12, gt=0, le=30)
    gateway_requests_per_minute: int = Field(default=20, ge=1, le=120)
    # Server-side only. Never serialise settings, log a key, or return it in a response.
    google_api_key: str = Field(default="", repr=False)
    worker_proxy_token: str = Field(default="", repr=False)
    gemini_model: str = Field(default="gemini-3.5-flash-lite", max_length=80)

    @model_validator(mode="after")
    def protect_production_secret(self) -> "Settings":
        if self.app_env == "production":
            for host in self.gateway_allowed_hosts:
                if "*" in host or not host.strip() or _is_local_host(host):
                    raise ValueError("GATEWAY_ALLOWED_HOSTS must be explicit non-local hosts")
        if self.app_env == "production" and self.jwt_secret.startswith("test-only"):
            raise ValueError("JWT_SECRET must be set in production")
        if self.database_url.startswith("sqlite") and self.app_env == "production":
            raise ValueError("Production requires a cloud PostgreSQL DATABASE_URL")
        for name, raw_url in self.service_urls.items():
            if name not in {"writing", "speech", "voice", "rag"}:
                raise ValueError(f"Unknown service URL key: {name}")
            url = raw_url.strip()
            parsed = urlsplit(url)
            if parsed.netloc and not parsed.hostname:
                raise ValueError(f"{name} requires a valid host")
            if (not url or parsed.username or parsed.password or parsed.path not in {"", "/"}
                    or parsed.query or parsed.fragment):
                raise ValueError(f"{name} must be an HTTP(S) service root without credentials")
            if self.app_env == "production" and parsed.scheme != "https":
                raise ValueError(f"{name} must use HTTPS in production")
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise ValueError(f"{name} must be an HTTP(S) service root")
            if self.app_env == "production" and _is_local_host(parsed.hostname):
                raise ValueError(f"{name} rejects loopback and metadata hosts in production")
            if self.app_env == "production":
                allowed = {host.strip().lower().rstrip(".") for host in self.gateway_allowed_hosts}
                if parsed.hostname.lower().rstrip(".") not in allowed:
                    raise ValueError(f"{name} host is not in GATEWAY_ALLOWED_HOSTS")
        return self


def _is_local_host(hostname: str) -> bool:
    """Reject explicit cloud metadata, loopback and link-local literals in production."""
    name = hostname.strip("[]").rstrip(".").lower()
    if name == "localhost" or name.endswith(".localhost") or "metadata" in name:
        return True
    try:
        ip = ipaddress.ip_address(name)
    except ValueError:
        return False
    return not ip.is_global


@lru_cache
def get_settings() -> Settings:
    return Settings()
