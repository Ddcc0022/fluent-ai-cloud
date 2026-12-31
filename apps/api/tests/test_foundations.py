"""Exercise new HTTP guards. SQLite in memory is a unit fake, never PostgreSQL proof."""
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import Text, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from fluent_api.auth import token_hash
from fluent_api.enums import CEFRLevel, LicenseTier, Skill
from fluent_api.main import build_app
from fluent_api.models import (
    Base,
    DocumentChunk,
    LearningAttempt,
    Lesson,
    PrivacyConsentEvent,
    RefreshToken,
    User,
    UserDocument,
    UserSrsCard,
)
from fluent_api.placement_bank import QUESTIONS
from fluent_api.quotas import require_cloud_quota

USER = {"email": "privacy@example.com", "password": "StrongPassw0rd!", "display_name": "Hoa"}
ORIGIN = {"Origin": "http://localhost:3000"}


async def make_test_app():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    old = DocumentChunk.__table__.c.search_vector.type
    DocumentChunk.__table__.c.search_vector.type = Text()
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    finally:
        DocumentChunk.__table__.c.search_vector.type = old
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def register(client):
    response = await client.post("/api/v1/auth/register", json=USER, headers=ORIGIN)
    assert response.status_code == 201
    return response.json()["access_token"]


async def test_default_catalog_rows_are_commercial_safe_and_public_filter_excludes_research():
    from sqlalchemy import or_
    engine, factory = await make_test_app()
    try:
        async with factory() as session:
            session.add_all([
                Lesson(
                    title="public", skill=Skill.READING, cefr_level=CEFRLevel.A1,
                    stream_url="https://example.invalid/public", source_name="fixture",
                    source_url="https://example.invalid/source", license="CC-BY-4.0",
                    usage_policy="commercial-ok",
                ),
                Lesson(
                    title="research", skill=Skill.READING, cefr_level=CEFRLevel.A1,
                    stream_url="https://example.invalid/research", source_name="fixture",
                    source_url="https://example.invalid/source", license="NC",
                    usage_policy="research",
                    license_tier=LicenseTier.RESEARCH_NON_COMMERCIAL, commercial_safe=False,
                ),
            ])
            await session.commit()
            clause = Lesson.public_catalog_clause()
            safe = (await session.scalars(
                select(Lesson).where(*clause)
            )).all()
            assert {row.title for row in safe} == {"public"}
            unsafe = (await session.scalars(
                select(Lesson).where(or_(
                    Lesson.license_tier != LicenseTier.COMMERCIAL_SAFE,
                    Lesson.commercial_safe.is_(False),
                ))
            )).all()
            assert {row.title for row in unsafe} == {"research"}
    finally:
        await engine.dispose()


async def test_refresh_rotation_replay_cookie_and_origin_guards():
    engine, factory = await make_test_app()
    app = build_app(session_factory=factory)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as client:
            token = await register(client)
            assert client.cookies.get("fluent_refresh")
            set_cookie = (await client.post("/api/v1/auth/login", json=USER, headers=ORIGIN)).headers[
                "set-cookie"
            ].lower()
            assert "httponly" in set_cookie and "secure" in set_cookie and "samesite=lax" in set_cookie
            login_cookie = client.cookies["fluent_refresh"]
            denied = await client.post("/api/v1/auth/refresh", headers={"Origin": "https://evil.example"})
            assert denied.status_code == 403
            rotated = await client.post("/api/v1/auth/refresh", headers=ORIGIN)
            assert rotated.status_code == 200 and client.cookies["fluent_refresh"] != login_cookie
            rotated_cookie = client.cookies["fluent_refresh"]
            replay = await client.post(
                "/api/v1/auth/refresh", headers={**ORIGIN, "Cookie": f"fluent_refresh={login_cookie}"}
            )
            assert replay.status_code == 401
            # Replaying a retired sibling revoked the session family.
            revoked_sibling = await client.post(
                "/api/v1/auth/refresh", headers={
                    **ORIGIN, "Cookie": f"fluent_refresh={rotated_cookie}",
                },
            )
            assert revoked_sibling.status_code == 401
            me_old = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert me_old.status_code == 200
            async with factory() as session:
                rows = (await session.scalars(select(RefreshToken))).all()
                current = await session.scalar(
                    select(RefreshToken.family_id).where(
                        RefreshToken.token_hash == token_hash(rotated_cookie)
                    )
                )
                assert current is not None
                assert all(row.revoked_at is not None for row in rows if row.family_id == current)
                assert len([row for row in rows if row.revoked_at is None]) == 1
            # A separate login family must not be revoked by replay in the first family.
            second_login = await client.post("/api/v1/auth/login", json=USER, headers=ORIGIN)
            assert second_login.status_code == 200
            second_cookie = client.cookies["fluent_refresh"]
            healthy = await client.post(
                "/api/v1/auth/refresh", headers={
                    **ORIGIN, "Cookie": f"fluent_refresh={second_cookie}",
                },
            )
            assert healthy.status_code == 200
            logout = await client.post(
                "/api/v1/auth/logout", headers={
                    "Authorization": f"Bearer {healthy.json()['access_token']}", **ORIGIN,
                }
            )
            assert logout.status_code == 204
            blocked = await client.get(
                "/api/v1/auth/me", headers={"Authorization": f"Bearer {healthy.json()['access_token']}"}
            )
            assert blocked.status_code == 401
    finally:
        await engine.dispose()


async def test_consent_opt_in_revocation_history_export_and_delete_are_scoped():
    engine, factory = await make_test_app()
    app = build_app(session_factory=factory)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as client:
            for input_key in ("audio_sample_consent", "consent_policy_version", "user_id", "schema"):
                payload = await client.request(
                    "OPTIONS", "/api/v1/privacy/consent",
                    headers={**ORIGIN, "Access-Control-Request-Method": "PATCH",
                             "Access-Control-Request-Headers": "Content-Type"},
                )
                assert payload.status_code == 200
            token = await register(client)
            auth = {"Authorization": f"Bearer {token}"}
            state = await client.get("/api/v1/privacy/consent", headers=auth)
            assert state.status_code == 200
            assert state.json()["audio_sample_consent"] is False
            assert len(state.json()["history"]) == 1
            bad_origin = await client.patch(
                "/api/v1/privacy/consent", json={"audio_sample_consent": True},
                headers={**auth, "Origin": "https://evil.example"},
            )
            assert bad_origin.status_code == 403
            opted_in = await client.patch(
                "/api/v1/privacy/consent", json={"audio_sample_consent": True},
                headers={**auth, **ORIGIN},
            )
            assert opted_in.status_code == 200
            revoked = await client.patch(
                "/api/v1/privacy/consent", json={"audio_sample_consent": False},
                headers={**auth, **ORIGIN},
            )
            assert revoked.status_code == 200
            assert revoked.json()["audio_sample_consent"] is False
            history = (await client.get("/api/v1/privacy/consent", headers=auth)).json()["history"]
            assert [row["audio_sample_consent"] for row in history] == [False, True, False]
            assert all(row["policy_version"] == "privacy-v1" for row in history)
            exported = await client.get("/api/v1/privacy/export", headers=auth)
            assert exported.status_code == 200
            assert exported.json()["account"]["audio_sample_consent"] is False
            assert exported.json()["owner_records"]["placement_attempts"] == []
            assert exported.json()["owner_records"]["documents"] == []
            assert "password" not in exported.text and "password_hash" not in exported.text
            assert "fluent_refresh" not in exported.text
            await client.patch(
                "/api/v1/placement/answers",
                json={"question_id": QUESTIONS[0].id, "choice": QUESTIONS[0].answer},
                headers=auth,
            )
            bad_delete = await client.request(
                "DELETE", "/api/v1/privacy/account", json={"confirmation": "no"}, headers=auth
            )
            assert bad_delete.status_code == 422
            async with factory() as session:
                user_id = await session.scalar(select(User.id))
                assert user_id
                document = UserDocument(
                    user_id=user_id, filename="sample.txt", object_key="prod/sample",
                    mime_type="text/plain", size_bytes=12,
                    license_tier=LicenseTier.COMMERCIAL_SAFE,
                )
                session.add(document)
                await session.flush()
                session.add_all([
                    UserSrsCard(user_id=user_id, vocab_entry_id="vocab"),
                    DocumentChunk(
                        document_id=document.id, user_id=user_id, ordinal=0, text="sample",
                        license_tier=LicenseTier.COMMERCIAL_SAFE,
                    ),
                    PrivacyConsentEvent(user_id=user_id, audio_sample_consent=False),
                    LearningAttempt(user_id=user_id, kind="placement"),
                    RefreshToken(
                        user_id=user_id, family_id="family", token_hash="hash",
                        expires_at=datetime.now(UTC) + timedelta(days=1),
                    ),
                ])
                await session.commit()
            deleted = await client.request(
                "DELETE", "/api/v1/privacy/account", json={"confirmation": "DELETE MY DATA"},
                headers={**auth, **ORIGIN},
            )
            assert deleted.status_code == 200 and deleted.json()["deleted"] is True
            assert (await client.get("/api/v1/auth/me", headers=auth)).status_code == 401
            async with factory() as session:
                assert await session.scalar(select(User)) is None
                assert await session.scalar(select(RefreshToken)) is None
                assert await session.scalar(select(UserDocument)) is None
                assert await session.scalar(select(DocumentChunk)) is None
                assert await session.scalar(select(UserSrsCard)) is None
                assert await session.scalar(select(PrivacyConsentEvent)) is None
                assert await session.scalar(select(LearningAttempt)) is None
    finally:
        await engine.dispose()


async def test_placement_and_revoked_access_guard():
    engine, factory = await make_test_app()
    app = build_app(session_factory=factory)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as client:
            token = await register(client)
            auth = {"Authorization": f"Bearer {token}"}
            first = await client.get("/api/v1/placement/current", headers=auth)
            assert first.status_code == 200 and first.json()["question"]["level"] == "A1"
            assert (await client.patch(
                "/api/v1/placement/answers", json={"question_id": "not-a-question", "choice": 0},
                headers=auth,
            )).status_code == 422
            for index, question in enumerate(QUESTIONS):
                response = await client.patch(
                    "/api/v1/placement/answers",
                    json={"question_id": question.id, "choice": question.answer,
                          "submit": index == len(QUESTIONS) - 1},
                    headers=auth,
                )
                assert response.status_code == 200, response.text
            assert response.json()["cefr_level"] == "C2"
            assert (await client.get("/api/v1/auth/me", headers=auth)).json()["cefr_level"] == "C2"
            async with factory() as session:
                row = await session.scalar(select(RefreshToken).where(RefreshToken.revoked_at.is_(None)))
                assert row is not None
                row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
                await session.commit()
            assert (await client.get("/api/v1/auth/me", headers=auth)).status_code == 401
    finally:
        await engine.dispose()


async def test_quota_guard_fails_closed_but_in_memory_fake_is_not_postgres_evidence():
    with pytest.raises(HTTPException) as exceeded:
        require_cloud_quota(450_000_000, 450_000_000)
    assert exceeded.value.status_code == 507
    # This is only an in-memory HTTP test, not a claim about PostgreSQL quota measurement.
    engine, factory = await make_test_app()
    app = build_app(session_factory=factory)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as client:
            token = await register(client)
            auth = {"Authorization": f"Bearer {token}"}
            async with factory() as session:
                row = await session.scalar(select(RefreshToken).where(RefreshToken.revoked_at.is_(None)))
                assert row is not None
                row.expires_at = datetime.now(UTC) + timedelta(days=1)
                await session.commit()
            assert (await client.get("/api/v1/auth/me", headers=auth)).status_code == 200
            assert engine.dialect.name == "sqlite"
    finally:
        await engine.dispose()
