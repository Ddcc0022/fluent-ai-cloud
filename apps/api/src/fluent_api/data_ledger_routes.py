"""Public, read-only status route for the verified dataset ledger."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from fluent_api.data_ledger import (
    load_audio_hours,
    load_evidence,
    summarize_audio_hours,
    summarize_ledger,
)


def register_data_ledger_routes(app) -> None:
    router = APIRouter(prefix="/api/v1/data", tags=["data-ledger"])

    @router.get("/ledger")
    async def data_ledger(evidence_path: str | None = None) -> dict[str, object]:
        # The path is never taken from the request: it is fixed to the
        # repository artifact so a caller cannot make the API read arbitrary files.
        del evidence_path
        payload = load_evidence()
        if payload is None:
            raise HTTPException(status_code=503, detail="Dataset evidence has not been generated")
        summary = summarize_ledger(payload)
        summary["audio_hours"] = summarize_audio_hours(load_audio_hours())
        return summary

    app.include_router(router)
