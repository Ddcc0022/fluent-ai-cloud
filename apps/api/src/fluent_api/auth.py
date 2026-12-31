import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Response
from fastapi.security import HTTPBearer, OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from fluent_api.config import Settings, get_settings
from fluent_api.models import RefreshToken, User
from fluent_api.schemas import LoginIn, RegisterIn

PH = PasswordHasher()
COOKIE_NAME = "fluent_refresh"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")



def token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def jwt_for(user_id: str, settings: Settings) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": user_id, "iat": now, "exp": now + timedelta(minutes=settings.access_token_minutes)},
        settings.jwt_secret,
        algorithm="HS256",
    )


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
    if await session.scalar(select(User.id).where(User.email == payload.email)):
        raise HTTPException(status_code=409, detail="Email already registered")
    user = User(
        email=payload.email, display_name=payload.display_name,
        password_hash=PH.hash(payload.password), locale=payload.locale,
        audio_sample_consent=payload.audio_sample_consent,
        consent_policy_version="privacy-v1",
        consent_recorded_at=datetime.now(UTC),
    )
    session.add(user)
    await session.commit()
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
    return User(id=claims["sub"], email="", password_hash="", display_name="", locale="vi")


async def authenticated_user(
    token_claims: User = Depends(current_user), session: AsyncSession = Depends(lambda: None)
) -> User:
    # The router supplies the actual request-scoped session to avoid nested dependencies.
    return token_claims
