from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from fluent_api.config import Settings


def asyncpg_database_url(database_url: str) -> str:
    """Remove libpq-only flags that asyncpg rejects (e.g. Neon channel_binding)."""
    if not database_url.startswith("postgresql+asyncpg://"):
        return database_url
    parts = urlsplit(database_url)
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in {"channel_binding", "sslmode"}
    ]
    if "ssl" not in {key.lower() for key, _ in query}:
        query.append(("ssl", "require"))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def create_engine(settings: Settings) -> AsyncEngine:
    connect_args = {}
    engine_args: dict[str, object] = {}
    if settings.database_url.startswith("postgresql"):
        connect_args = {"statement_cache_size": 0, "prepared_statement_cache_size": 0}
        engine_args["pool_size"] = 3
    return create_async_engine(
        asyncpg_database_url(settings.database_url),
        pool_pre_ping=True,
        connect_args=connect_args,
        **engine_args,
    )


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def db_size_bytes(engine: AsyncEngine) -> int:
    """Return the live PostgreSQL database size; non-Postgres test engines get 0."""
    if engine.dialect.name != "postgresql":
        return 0
    async with engine.connect() as connection:
        value = await connection.scalar(text("SELECT pg_database_size(current_database())"))
    return int(value or 0)
