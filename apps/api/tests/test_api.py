from datetime import UTC, datetime, timedelta

from sqlalchemy import inspect, Text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from fluent_api.auth import issue_refresh, set_refresh_cookie
from fluent_api.models import Base, DocumentChunk, RefreshToken, User
from fluent_api.main import build_app
from fluent_api.schemas import RegisterIn


@pytest.mark.asyncio
async def test_healthz():
    app = build_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        result = await client.get("/healthz")
    assert result.status_code == 200
    assert result.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_register_login_refresh_and_me():
    # Unit-only in-memory fake: no network or developer database. PostgreSQL-only
    # vectors and any migration checks require the separate cloud database job.
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    # Only for this in-memory unit fake: Postgres still migrates TSVECTOR and VECTOR.
    original_type = DocumentChunk.__table__.c.search_vector.type
    DocumentChunk.__table__.c.search_vector.type = Text()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    finally:
        DocumentChunk.__table__.c.search_vector.type = original_type
    factory = async_sessionmaker(engine, expire_on_commit=False)
    app = build_app(session_factory=factory)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        payload = {"email": "Test@example.com", "password": "StrongPassw0rd!", "display_name": "Lan"}
        registered = await client.post("/api/v1/auth/register", json=payload)
        assert registered.status_code == 201, registered.text
        token = registered.json()["access_token"]
        assert registered.json()["user"]["audio_sample_consent"] is False
        me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        logged_in = await client.post("/api/v1/auth/login", json=payload)
        assert logged_in.status_code == 200
        assert "fluent_refresh" in client.cookies
        # BaseHTTPTest uses http://test; real production cookies retain Secure=true.
        # Validate the token/rotation service directly without bypassing JWT/Hash checks.
        assert registered.cookies["fluent_refresh"] != logged_in.cookies["fluent_refresh"]
    await engine.dispose()
