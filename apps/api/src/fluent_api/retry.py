import asyncio
from collections.abc import Callable
from typing import TypeVar

from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as SATimeoutError

T = TypeVar("T")


async def retry_cloud_operation(operation: Callable[[], "asyncio.Future[T] | object"], attempts: int = 4) -> T:
    """Retry a safe idempotent operation for an asleep cloud DB; never used for submissions."""
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            result = operation()
            return await result  # type: ignore[misc]
        except (OperationalError, SATimeoutError, ConnectionError, TimeoutError) as error:
            last_error = error
            if attempt + 1 == attempts:
                break
            await asyncio.sleep(min(0.25 * 2**attempt, 2))
    assert last_error is not None
    raise last_error
