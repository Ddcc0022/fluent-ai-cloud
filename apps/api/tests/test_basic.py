import pytest
from httpx import ASGITransport, AsyncClient

from fluent_api.main import build_app
from fluent_api.placement_bank import QUESTIONS
from fluent_api.retry import retry_cloud_operation


@pytest.mark.asyncio
async def test_health_structure():
    app = build_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.headers["x-request-id"]


@pytest.mark.asyncio
async def test_retry_a_connection_failure():
    tries = 0

    async def operation():
        nonlocal tries
        tries += 1
        if tries < 2:
            raise ConnectionError("database starting")
        return "woke"

    assert await retry_cloud_operation(operation) == "woke"
    assert tries == 2


def test_placement_bank_is_a_to_c2():
    levels = {question.level.value for question in QUESTIONS}
    assert levels == {"A1", "A2", "B1", "B2", "C1", "C2"}
