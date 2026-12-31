import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from fluent_api.config import Settings, get_settings
from fluent_api.models import PrivacyConsentEvent, RefreshToken, User
from fluent_api.schemas import LoginIn, RegisterIn

PH = PasswordHasher()
COOKIE_NAME = "fluent_refresh"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")



def token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def jwt_for(user_id: str, settings: Settings, *, session_id: str | None = None) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": user_id, "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    if session_id:
        payload["sid"] = session_id
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def access_token_for(user: User, settings: Settings, family_id: str) -> str:
    return jwt_for(user.id, settings, session_id=family_id)


def require_same_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != settings.web_origin.rstrip("/"):
        raise HTTPException(status_code=403, detail="Origin is not allowed")


async def rotate_refresh(session: AsyncSession, request: Request, settings: Settings) -> tuple[str, User]:
    """Atomically consume the opaque session; replay revokes its complete family."""
    require_same_origin(request, settings)
    raw = request.cookies.get(COOKIE_NAME)
    if not raw:
        raise HTTPException(status_code=401, detail="Missing refresh token")
    row = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash(raw)).with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    now = datetime.now(UTC)
    expired = row.expires_at.replace(tzinfo=UTC) <= now
    if row.revoked_at is not None:
        now = datetime.now(UTC)
        await session.execute(
            update(RefreshToken).where(
                RefreshToken.family_id == row.family_id,
                RefreshToken.revoked_at.is_(None),
            ).values(revoked_at=now)
        )
        await session.commit()
        raise HTTPException(status_code=401, detail="Refresh token reused")
    if expired:
        await session.execute(
            update(RefreshToken).where(
                RefreshToken.family_id == row.family_id,
                RefreshToken.revoked_at.is_(None),
            ).values(revoked_at=now)
        )
        await session.commit()
        raise HTTPException(status_code=401, detail="Refresh token expired")
    user = await session.get(User, row.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User no longer exists")
    family_id = row.family_id
    next_raw = secrets.token_urlsafe(48)
    next_row = RefreshToken(
        user_id=row.user_id, token_hash=token_hash(next_raw), family_id=row.family_id,
        expires_at=now + timedelta(days=settings.refresh_token_days),
    )
    session.add(next_row)
    row.revoked_at = now
    await session.flush()
    row.replaced_by = next_row.id
    await session.commit()
    user._refresh_family = family_id
    return next_raw, user


async def logout_session(session: AsyncSession, user_id: str, family_id: str, raw: str | None) -> None:
    ids = [family_id]
    if raw:
        sibling = await session.scalar(
            select(RefreshToken.family_id).where(RefreshToken.token_hash == token_hash(raw))
        )
        if sibling and sibling not in ids:
            ids.append(sibling)
    await session.execute(
        update(RefreshToken).where(
            RefreshToken.user_id == user_id, RefreshToken.family_id.in_(ids),
            RefreshToken.revoked_at.is_(None),
        ).values(revoked_at=datetime.now(UTC))
    )
    await session.commit()
    active_ids = ids
    for row in (await session.scalars(
        select(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.family_id.in_(active_ids))
    )).all():
        await session.delete(row)
    await session.commit()


def current_settings() -> Settings:
    return get_settings()


def set_refresh_cookie(response: Response, raw: str, settings: Settings) -> None:
    response.set_cookie(
        COOKIE_NAME, raw, max_age=settings.refresh_token_days * 86400,
        httponly=True, secure=settings.cookie_secure, samesite=settings.cookie_samesite,
        path="/api/v1/auth",
    )


async def issue_refresh(session: AsyncSession, user: User, settings: Settings,
                        family_id: str | None = None) -> str:
    raw = secrets.token_urlsafe(48)
    session.add(
        RefreshToken(
            user_id=user.id, token_hash=token_hash(raw),
            family_id=family_id or str(__import__("uuid").uuid4()),
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
        )
    )
    await session.commit()
    return raw


async def register_user(session: AsyncSession, payload: RegisterIn) -> User:
    now = datetime.now(UTC)
    user = User(
        email=payload.email, display_name=payload.display_name,
        password_hash=PH.hash(payload.password), locale=payload.locale,
        audio_sample_consent=payload.audio_sample_consent,
        consent_policy_version="privacy-v1", consent_recorded_at=now,
    )
    session.add(user)
    await session.flush()
    session.add(PrivacyConsentEvent(
        user_id=user.id, audio_sample_consent=payload.audio_sample_consent,
        policy_version="privacy-v1", action="register", created_at=now,
    ))
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Email already registered") from exc
    await session.refresh(user)
    return user


async def authenticate(session: AsyncSession, payload: LoginIn) -> User:
    user = await session.scalar(select(User).where(User.email == payload.email))
    dummy_hash = PH.hash("not-a-real-user-password")
    try:
        valid = PH.verify(user.password_hash if user else dummy_hash, payload.password)
    except VerifyMismatchError:
        valid = False
    if user is None or not valid:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return user


def current_user(access_token: Annotated[str, Depends(oauth2_scheme)]) -> User:
    if not access_token:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        claims = jwt.decode(access_token, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid access token") from exc
    if not claims.get("sub") or not claims.get("sid"):
        raise HTTPException(status_code=401, detail="Invalid access token")
    user = User(id=claims["sub"], email="", password_hash="", display_name="", locale="vi")
    # This is only a typed transport carrier. The route reads a session-scoped active
    # account and checks the sid before using any authorization data.
    user._session_id = claims["sid"]
    return user


async def authenticated_user(
    token_claims: User = Depends(current_user), session: AsyncSession = Depends(lambda: None)
) -> User:
    # The router supplies the actual request-scoped session to avoid nested dependencies.
    return token_claims
