from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from fluent_api.config import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    connect_args = {}
    if settings.database_url.startswith("postgresql"):
        connect_args = {"statement_cache_size": 0, "prepared_statement_cache_size": 0}
    return create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        connect_args=connect_args,
        pool_size=3 if settings.database_url.startswith("postgresql") else 0,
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
