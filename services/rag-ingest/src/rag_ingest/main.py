"""Standalone local metadata contract ASGI entry point; no data backend is configured."""

from .app import create_app


async def _no_auth(_: str | None) -> object:
    raise RuntimeError("A host authentication adapter must be configured before serving requests")


app = create_app(authenticate=_no_auth)  # type: ignore[arg-type]
