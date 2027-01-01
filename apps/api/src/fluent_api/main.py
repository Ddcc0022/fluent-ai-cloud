from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from fluent_api.auth import (
    COOKIE_NAME,
    access_token_for,
    authenticate,
    current_user,
    issue_refresh,
    logout_session,
    register_user,
    require_same_origin,
    rotate_refresh,
    set_refresh_cookie,
)
from fluent_api.chat_routes import register_chat_routes
from fluent_api.config import Settings, get_settings
from fluent_api.data_ledger_routes import register_data_ledger_routes
from fluent_api.db import create_engine, create_sessionmaker, db_size_bytes
from fluent_api.gateway import register_gateway_routes
from fluent_api.models import (
    DocumentChunk,
    LearningAttempt,
    PrivacyConsentEvent,
    RefreshToken,
    User,
    UserDocument,
    UserSrsCard,
    VietnamesePronunciationSample,
)
from fluent_api.placement import active_placement, save_placement_answer
from fluent_api.placement_bank import QUESTIONS
from fluent_api.schemas import (
    LoginIn,
    PlacementAnswerIn,
    PlacementAttemptOut,
    PlacementQuestionOut,
    PlacementResultOut,
    PrivacyConsentIn,
    PrivacyConsentOut,
    PrivacyDeleteIn,
    PrivacyDeleteOut,
    PrivacyStateOut,
    RegisterIn,
    TokenOut,
    UserOut,
)
from fluent_api.studios import register_studio_routes
from fluent_api.speech_routes import register_speech_routes
from fluent_api.tutor_routes import register_tutor_routes


def build_app(
    *,
    db_url: str | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    gateway_client: AsyncClient | None = None,
    settings_override: Settings | None = None,
) -> FastAPI:
    base = settings_override or get_settings()
    settings = base if db_url is None else base.model_copy(update={"database_url": db_url})
    engine = None if session_factory is not None else create_engine(settings)
    factory = session_factory if session_factory is not None else create_sessionmaker(engine)  # type: ignore[arg-type]

    async def session_dep(request: Request) -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    SessionDep = Annotated[AsyncSession, Depends(session_dep)]
    CurrentUser = Annotated[User, Depends(current_user)]

    async def ensure_account(session: AsyncSession, claims: User, *, check_session: bool = True) -> User:
        account = await session.get(User, claims.id)
        session_id = getattr(claims, "_session_id", None)
        if account is None or not session_id:
            raise HTTPException(status_code=401, detail="User no longer exists")
        if check_session:
            active = await session.scalar(
                select(RefreshToken.id).where(
                    RefreshToken.user_id == account.id,
                    RefreshToken.family_id == session_id,
                    RefreshToken.expires_at > datetime.now(UTC),
                )
            )
            if active is None:
                raise HTTPException(status_code=401, detail="Access session is not active")
        return account

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        if gateway_client is not None:
            await gateway_client.aclose()
        if engine is not None:
            await engine.dispose()

    if gateway_client is None:
        gateway_client = AsyncClient(follow_redirects=False)

    async def gateway_client_dep() -> AsyncIterator[AsyncClient]:
        yield gateway_client

    app = FastAPI(title="Fluent AI API", lifespan=lifespan)
    app.state.session_factory = factory
    app.add_middleware(CORSMiddleware, allow_origins=[settings.web_origin], allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])

    @app.middleware("http")
    async def request_context(request: Request, call_next):  # type: ignore[no-untyped-def]
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        if not response.headers.get("content-type", "").startswith("text/event-stream"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(HTTPException)
    async def error_envelope(request: Request, exc: HTTPException):  # type: ignore[no-untyped-def]
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=exc.status_code,
                            content={"error": {"code": f"http_{exc.status_code}", "message": str(exc.detail)}},
                            headers={"X-Request-ID": request.state.request_id})

    async def ensure_db_capacity(session: AsyncSession) -> None:
        if engine is not None and await db_size_bytes(engine) >= settings.database_max_bytes:
            raise HTTPException(status_code=507, detail="Cloud DB quota reached")
        if session.bind and session.bind.dialect.name == "postgresql":
            used = await session.scalar(text("SELECT pg_database_size(current_database())"))
            if int(used or 0) >= settings.database_max_bytes:
                raise HTTPException(status_code=507, detail="Cloud DB quota reached")

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz(session: SessionDep) -> dict[str, object]:
        from sqlalchemy import text
        await session.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected", "cloud_only": True}

    @app.post("/api/v1/auth/register", response_model=TokenOut, status_code=201)
    async def register(payload: RegisterIn, response: Response, session: SessionDep) -> TokenOut:
        await ensure_db_capacity(session)
        user = await register_user(session, payload)
        family_id = str(uuid4())
        raw = await issue_refresh(session, user, settings, family_id=family_id)
        set_refresh_cookie(response, raw, settings)
        return TokenOut(access_token=access_token_for(user, settings, family_id), user=UserOut.model_validate(user))

    @app.post("/api/v1/auth/login", response_model=TokenOut)
    async def login(payload: LoginIn, request: Request, response: Response,
                    session: SessionDep) -> TokenOut:
        user = await authenticate(session, payload)
        family_id = str(uuid4())
        raw = await issue_refresh(session, user, settings, family_id=family_id)
        set_refresh_cookie(response, raw, settings)
        return TokenOut(access_token=access_token_for(user, settings, family_id), user=UserOut.model_validate(user))

    @app.post("/api/v1/auth/refresh", response_model=TokenOut)
    async def refresh(request: Request, response: Response, session: SessionDep) -> TokenOut:
        next_raw, user = await rotate_refresh(session, request, settings)
        set_refresh_cookie(response, next_raw, settings)
        family_id = getattr(user, "_refresh_family", None)
        # rotate_refresh returns the active family in the token carrier below.
        return TokenOut(access_token=access_token_for(user, settings, family_id), user=UserOut.model_validate(user))

    @app.post("/api/v1/auth/logout", status_code=204)
    async def logout(request: Request, response: Response, session: SessionDep,
                     claims: CurrentUser) -> None:
        account = await ensure_account(session, claims, check_session=False)
        session_id = claims._session_id  # type: ignore[attr-defined]
        await logout_session(session, account.id, session_id, request.cookies.get(COOKIE_NAME))
        response.delete_cookie(COOKIE_NAME, path="/api/v1/auth")
        response.headers["Cache-Control"] = "no-store"

    @app.get("/api/v1/auth/me", response_model=UserOut)
    async def me(claims: CurrentUser, session: SessionDep) -> UserOut:
        user = await ensure_account(session, claims)
        return UserOut.model_validate(user)

    @app.get("/api/v1/privacy/consent", response_model=PrivacyStateOut)
    async def privacy_state(claims: CurrentUser, session: SessionDep) -> PrivacyStateOut:
        user = await ensure_account(session, claims)
        history = (await session.scalars(
            select(PrivacyConsentEvent).where(PrivacyConsentEvent.user_id == user.id)
            .order_by(PrivacyConsentEvent.created_at.desc()).limit(100)
        )).all()
        return PrivacyStateOut(
            audio_sample_consent=user.audio_sample_consent,
            policy_version=user.consent_policy_version,
            consent_recorded_at=user.consent_recorded_at,
            history=[PrivacyConsentOut.model_validate(row) for row in history],
        )

    @app.patch("/api/v1/privacy/consent", response_model=PrivacyConsentOut)
    async def privacy_consent(payload: PrivacyConsentIn, request: Request,
                              claims: CurrentUser, session: SessionDep) -> PrivacyConsentOut:
        require_same_origin(request, settings)
        await ensure_db_capacity(session)
        user = await ensure_account(session, claims)
        now = datetime.now(UTC)
        user.audio_sample_consent = payload.audio_sample_consent
        user.consent_policy_version = payload.policy_version
        user.consent_recorded_at = now
        event = PrivacyConsentEvent(
            user_id=user.id, audio_sample_consent=payload.audio_sample_consent,
            policy_version=payload.policy_version, action="set", created_at=now,
        )
        session.add(event)
        await session.commit()
        await session.refresh(event)
        return PrivacyConsentOut.model_validate(event)

    @app.get("/api/v1/privacy/export")
    async def privacy_export(claims: CurrentUser, session: SessionDep) -> JSONResponse:
        user = await ensure_account(session, claims)
        consents = (await session.scalars(
            select(PrivacyConsentEvent).where(PrivacyConsentEvent.user_id == user.id)
            .order_by(PrivacyConsentEvent.created_at)
        )).all()
        docs = (await session.scalars(
            select(UserDocument).where(UserDocument.user_id == user.id)
        )).all()
        # Whitelist and user-scope every field: never export login secrets or another
        # account's content.
        payload = {
            "schema_version": "fluent-export-v1",
            "account": UserOut.model_validate(user).model_dump(mode="json"),
            "owner_records": {
                "placement_attempts": [
                    {"status": row.status, "scoring_data": row.scoring_data}
                    for row in (await session.scalars(
                        select(LearningAttempt)
                        .where(LearningAttempt.user_id == user.id)
                        .order_by(LearningAttempt.created_at)
                    )).all()
                ],
                "srs_cards": [
                    {"vocab_entry_id": row.vocab_entry_id,
                     "interval_days": row.interval_days, "repetitions": row.repetitions}
                    for row in (await session.scalars(
                        select(UserSrsCard).where(UserSrsCard.user_id == user.id)
                    )).all()
                ],
                "documents": [
                    {"id": row.id, "filename": row.filename, "object_key": row.object_key,
                     "mime_type": row.mime_type, "size_bytes": row.size_bytes}
                    for row in docs
                ],
                "document_chunks": [
                    {"document_id": row.document_id, "ordinal": row.ordinal, "text": row.text}
                    for row in (await session.scalars(
                        select(DocumentChunk).where(DocumentChunk.user_id == user.id)
                        .order_by(DocumentChunk.document_id, DocumentChunk.ordinal).limit(500)
                    )).all()
                ],
                "pronunciation_samples": [
                    {"target_phoneme": row.target_phoneme, "duration_ms": row.duration_ms,
                     "status": row.status}
                    for row in (await session.scalars(
                        select(VietnamesePronunciationSample)
                        .where(VietnamesePronunciationSample.user_id == user.id)
                    )).all()
                ],
            },
            "consent_history": [PrivacyConsentOut.model_validate(row).model_dump(mode="json")
                                for row in consents],
        }
        response = JSONResponse(payload)
        response.headers["Content-Disposition"] = 'attachment; filename="fluent-account.json"'
        return response

    @app.delete("/api/v1/privacy/account", response_model=PrivacyDeleteOut)
    async def privacy_delete(payload: PrivacyDeleteIn, request: Request,
                             claims: CurrentUser, session: SessionDep) -> PrivacyDeleteOut:
        require_same_origin(request, settings)
        user = await ensure_account(session, claims)
        owner_models = (
            UserSrsCard, DocumentChunk, UserDocument, LearningAttempt,
            PrivacyConsentEvent, VietnamesePronunciationSample, RefreshToken,
        )
        owned: list[object] = []
        for model in owner_models:
            owned.extend((await session.scalars(
                select(model).where(model.user_id == user.id)
            )).all())
        # ORM delete order is deliberate: children before documents/users and works
        # without foreign-key cascades. Object-store garbage collection is a later RAG task.
        for row in owned:
            await session.delete(row)
        await session.delete(user)
        await session.commit()
        return PrivacyDeleteOut(deleted=True, deleted_records=1 + len(owned))

    async def current_account(
        session: SessionDep,
        claims: Annotated[User, Depends(current_user)],
    ) -> User:
        return await ensure_account(session, claims)

    gateway_requests: dict[str, list[float]] = {}
    app.state.rate_keys = gateway_requests

    async def limit_gateway_calls(session: AsyncSession, request: Request, service: str) -> None:
        # Bounded per-instance limiter keyed by the already verified owner claim.
        # Durable provider throttling must be injected before paid/heavy services.
        import hashlib
        import time
        del session
        owner_key = getattr(request.state, "gateway_user_id", None)
        if not owner_key:
            raise HTTPException(status_code=401, detail="Owner session required")
        # The endpoint and helper use the verified account id; a token fingerprint
        # is never part of this key. Digest output is a fixed 64-char lookup key.
        user_id = hashlib.sha256((str(owner_key) + ":" + service).encode()).hexdigest()
        now = time.monotonic()
        recent = [stamp for stamp in gateway_requests.get(user_id, []) if now - stamp < 60]
        if len(recent) >= settings.gateway_requests_per_minute:
            raise HTTPException(status_code=429, detail="Too many service requests")
        recent.append(now)
        gateway_requests[user_id] = recent

    register_speech_routes(app, account_dep=current_account, settings=settings)

    register_gateway_routes(
        app,
        session_dep=session_dep,
        account_dep=current_account,
        limit_dep=limit_gateway_calls,
        settings=settings,
        client_dep=gateway_client_dep,
    )

    register_studio_routes(
        app, session_dep=session_dep, account_dep=current_account,
        capacity_dep=ensure_db_capacity,
    )

    register_tutor_routes(
        app, session_dep=session_dep, account_dep=current_account,
        settings=settings, client_dep=gateway_client_dep,
    )

    async def current_account_for_chat(
        session: SessionDep,
        claims: Annotated[User, Depends(current_user)],
    ) -> User:
        return await ensure_account(session, claims)

    async def chat_limit(request: Request, _session: SessionDep,
                         account: Annotated[User, Depends(current_account_for_chat)]) -> None:
        request.state.gateway_user_id = account.id
        await limit_gateway_calls(_session, request, "chat")

    register_chat_routes(
        app, account_dep=current_account_for_chat, limit_dep=chat_limit,
        settings=settings, client_dep=gateway_client_dep,
    )



    register_data_ledger_routes(app)

    @app.get("/api/v1/placement/current", response_model=PlacementAttemptOut)
    async def placement_current(claims: CurrentUser, session: SessionDep) -> PlacementAttemptOut:
        user = await ensure_account(session, claims)
        attempt = await active_placement(session, user.id)
        answers = (attempt.scoring_data or {}).get("answers", {})
        index = min(len(answers) if isinstance(answers, dict) else 0, len(QUESTIONS) - 1)
        q = QUESTIONS[index]
        return PlacementAttemptOut(question=PlacementQuestionOut(id=q.id, level=q.level.value, prompt=q.prompt, choices=list(q.choices)),
                                   position=index + 1, total=len(QUESTIONS))

    @app.patch("/api/v1/placement/answers", response_model=PlacementResultOut | dict[str, bool])
    async def placement_answer(payload: PlacementAnswerIn, claims: CurrentUser,
                               session: SessionDep):
        user = await ensure_account(session, claims)
        result = await save_placement_answer(session, user.id, payload.question_id, payload.choice, submit=payload.submit)
        if result is None:
            return {"saved": True}
        return PlacementResultOut(correct=result[0], total=len(QUESTIONS), cefr_level=result[1].value)

    return app


app = build_app()
