"""Read-only public ledger of upstream dataset metadata verified by the
cloud-only evidence job (`artifacts/data-evidence/latest.json`).

The ledger never claims rows are stored in Fluent AI databases: it reports
what the Hugging Face dataset-server answered on the last verification run,
with the honesty flags the evidence pipeline wrote.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_EVIDENCE_PATH = (
    Path(__file__).resolve().parents[4] / "artifacts" / "data-evidence" / "latest.json"
)

MAX_DATASETS = 60


def load_evidence(path: Path | None = None) -> dict[str, Any] | None:
    """Return the parsed evidence JSON or None when it is missing/invalid."""
    target = path or DEFAULT_EVIDENCE_PATH
    try:
        raw = target.read_text(encoding="utf-8")
        payload = json.loads(raw)
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("datasets"), list):
        return None
    return payload


def summarize_ledger(payload: dict[str, Any]) -> dict[str, Any]:
    """Shape the ledger for the browser with explicit totals and honesty flags."""
    datasets: list[dict[str, Any]] = []
    confirmed_rows = 0
    group_rows: dict[str, int] = {}
    for item in payload.get("datasets", [])[:MAX_DATASETS]:
        if not isinstance(item, dict):
            continue
        rows = item.get("upstream_num_rows")
        rows_int = int(rows) if isinstance(rows, (int, float)) and rows >= 0 else None
        if rows_int is not None:
            confirmed_rows += rows_int
        license_value = item.get("hub_license")
        if isinstance(license_value, list):
            license_text = ", ".join(str(part) for part in license_value)
        elif isinstance(license_value, str):
            license_text = license_value
        else:
            license_text = "not declared"
        group = str(item.get("group", "text") or "text")[:20]
        if rows_int is not None:
            group_rows[group] = group_rows.get(group, 0) + rows_int
        datasets.append({
            "key": str(item.get("key", ""))[:80],
            "group": group,
            "repo_id": str(item.get("repo_id", ""))[:200],
            "rows": rows_int,
            "parquet_bytes": int(item.get("upstream_num_bytes_parquet_files") or 0),
            "license": license_text[:160],
            "verified_at": str(item.get("verified_at", ""))[:40],
            "hub_revision": str(item.get("hub_revision") or "")[:80],
            "hub_gated": bool(item.get("hub_gated", False)),
        })
    honesty = payload.get("honesty") if isinstance(payload.get("honesty"), dict) else {}
    return {
        "generated_at": str(payload.get("generated_at", ""))[:40],
        "status": str(payload.get("status", "unknown"))[:20],
        "dataset_count": len(datasets),
        "confirmed_rows": confirmed_rows,
        "group_rows": group_rows,
        "cloud_rows_stored": int(honesty.get("cloud_rows_verified") or 0),
        "upstream_rows_are_metadata": bool(honesty.get("upstream_rows_are_metadata", True)),
        "note": str(honesty.get("note", ""))[:400],
        "datasets": datasets,
        "source": "Hugging Face datasets-server /size + Hub API (public metadata only)",
    }
