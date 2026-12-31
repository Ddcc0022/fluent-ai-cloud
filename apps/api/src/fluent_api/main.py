from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
import secrets
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from typing import Annotated
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from fluent_api.auth import (
    COOKIE_NAME, authenticate, current_user, issue_refresh, jwt_for, register_user,
    set_refresh_cookie, token_hash,
)
from fluent_api.config import get_settings
from fluent_api.db import create_engine, create_sessionmaker, db_size_bytes
from fluent_api.models import RefreshToken, User
from fluent_api.placement import active_placement, save_placement_answer
from fluent_api.placement_bank import QUESTIONS
from fluent_api.schemas import (
    LoginIn, PlacementAnswerIn, PlacementAttemptOut, PlacementQuestionOut, PlacementResultOut,
    RegisterIn, TokenOut, UserOut,
)
from fluent_api.enums import CEFRLevel


def build_app(*, db_url: str | None = None, session_factory: async_sessionmaker[AsyncSession] | None = None) -> FastAPI:
    settings = get_settings() if db_url is None else get_settings().model_copy(update={"database_url": db_url})
    engine = None if session_factory is not None else create_engine(settings)
    factory = session_factory if session_factory is not None else create_sessionmaker(engine)  # type: ignore[arg-type]

    async def session_dep(request: Request) -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    SessionDep = Annotated[AsyncSession, Depends(session_dep)]
    CurrentUser = Annotated[User, Depends(current_user)]

    async def ensure_account(session: AsyncSession, claims: User) -> User:
        account = await session.get(User, claims.id)
        if account is None:
            raise HTTPException(status_code=401, detail="User no longer exists")
        return account

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        if engine is not None:
            await engine.dispose()

    app = FastAPI(title="Fluent AI API", lifespan=lifespan)
    app.state.session_factory = factory
    app.add_middleware(CORSMiddleware, allow_origins=[settings.web_origin], allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])

    @app.middleware("http")
    async def request_context(request: Request, call_next):  # type: ignore[no-untyped-def]
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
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
            await session.connection()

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
        raw = await issue_refresh(session, user, settings)
        set_refresh_cookie(response, raw, settings)
        return TokenOut(access_token=jwt_for(user.id, settings), user=UserOut.model_validate(user))

    @app.post("/api/v1/auth/login", response_model=TokenOut)
    async def login(payload: LoginIn, request: Request, response: Response,
                    session: SessionDep) -> TokenOut:
        user = await authenticate(session, payload)
        raw = await issue_refresh(session, user, settings)
        set_refresh_cookie(response, raw, settings)
        return TokenOut(access_token=jwt_for(user.id, settings), user=UserOut.model_validate(user))

    @app.post("/api/v1/auth/refresh", response_model=TokenOut)
    async def refresh(request: Request, response: Response, session: SessionDep) -> TokenOut:
        origin = request.headers.get("origin")
        if origin and origin != settings.web_origin:
            raise HTTPException(status_code=403, detail="Origin is not allowed")
        raw = request.cookies.get(COOKIE_NAME)
        if not raw:
            raise HTTPException(status_code=401, detail="Missing refresh token")
        row = await session.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash(raw)).with_for_update())
        if not row:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        if row.revoked_at is not None:
            await session.execute(update(RefreshToken).where(RefreshToken.family_id == row.family_id)
                                  .values(revoked_at=datetime.now(UTC)))
            await session.commit()
            raise HTTPException(status_code=401, detail="Refresh token reused")
        if row.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC):
            raise HTTPException(status_code=401, detail="Refresh token expired")
        user = await session.get(User, row.user_id)
        row.revoked_at = datetime.now(UTC)
        next_raw = secrets.token_urlsafe(48)
        next_row = RefreshToken(user_id=row.user_id, token_hash=token_hash(next_raw),
                                family_id=row.family_id,
                                expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days))
        session.add(next_row)
        await session.flush()
        row.replaced_by = next_row.id
        await session.commit()
        set_refresh_cookie(response, next_raw, settings)
        assert user is not None
        return TokenOut(access_token=jwt_for(user.id, settings), user=UserOut.model_validate(user))

    @app.post("/api/v1/auth/logout", status_code=204)
    async def logout(request: Request, response: Response, session: SessionDep) -> None:
        raw = request.cookies.get(COOKIE_NAME)
        if raw:
            row = await session.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash(raw)))
            if row and row.revoked_at is None:
                row.revoked_at = datetime.now(UTC)
                await session.commit()
        response.delete_cookie(COOKIE_NAME, path="/api/v1/auth")

    @app.get("/api/v1/auth/me", response_model=UserOut)
    async def me(claims: CurrentUser, session: SessionDep) -> UserOut:
        user = await ensure_account(session, claims)
        return UserOut.model_validate(user)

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
