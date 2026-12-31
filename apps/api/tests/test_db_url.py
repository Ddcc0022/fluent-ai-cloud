from fluent_api.db import asyncpg_database_url


def test_neon_url_drops_asyncpg_unsupported_channel_binding():
    url = "postgresql+asyncpg://user:secret@neon.example/db?channel_binding=require&sslmode=require"
    normalized = asyncpg_database_url(url)
    assert "channel_binding" not in normalized
    assert "sslmode" not in normalized
    assert "ssl=require" in normalized
    assert normalized.startswith("postgresql+asyncpg://user:secret@neon.example/db?")


def test_existing_ssl_and_non_asyncpg_urls_are_preserved():
    assert asyncpg_database_url("sqlite+aiosqlite:///:memory:") == "sqlite+aiosqlite:///:memory:"
    assert asyncpg_database_url("postgresql+asyncpg://u:p@host/db?ssl=verify-full") == (
        "postgresql+asyncpg://u:p@host/db?ssl=verify-full"
    )
