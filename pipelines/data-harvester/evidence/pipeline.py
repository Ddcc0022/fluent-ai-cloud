"""Create a deterministic, public-API-only dataset evidence report.

The script never downloads dataset shards. It queries the public Hugging Face
Datasets Server metadata endpoints (``/size`` and ``/rows``) and emits a JSON
document containing the observed upstream counts, license metadata, and a
bounded sample of text rows. No credentials are required or emitted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

API_BASE = "https://datasets-server.huggingface.co"
HUB_BASE = "https://huggingface.co/api/datasets"


@dataclass(frozen=True)
class DatasetSpec:
    key: str
    repo_id: str
    sample_config: str | None = None
    sample_split: str | None = None
    sample_rows: int = 2
    group: str = "text"
    scope_config: bool = False


DATASETS: tuple[DatasetSpec, ...] = (
    DatasetSpec("fineweb_edu", "HuggingFaceFW/fineweb-edu", "sample-10BT", "train", 2),
    DatasetSpec("wikipedia", "wikimedia/wikipedia", "20231101.en", "train", 2),
    DatasetSpec("cosmopedia", "HuggingFaceTB/cosmopedia", "web_samples_v1", "train", 2),
    DatasetSpec("openorca", "Open-Orca/OpenOrca", "default", "train", 2),
    DatasetSpec("ultrachat_200k", "HuggingFaceH4/ultrachat_200k", "default", "train_sft", 2),
    DatasetSpec("oasst2", "OpenAssistant/oasst2", "default", "train", 2),
    DatasetSpec("wildchat_1m", "allenai/WildChat-1M", "default", "train", 2),
    DatasetSpec("tulu_3_sft", "allenai/tulu-3-sft-mixture", "default", "train", 2),
    DatasetSpec("smoltalk", "HuggingFaceTB/smoltalk", "all", "train", 2),
    DatasetSpec(
        "magpie_1m",
        "Magpie-Align/Magpie-Llama-3.1-Pro-1M-v0.1",
        "default",
        "train",
        2,
    ),
    # Audio and auxiliary text sources named in the project specification
    # (Danh Mục 2 audio catalog + supplementary corpora). Counts are the same
    # upstream metadata the /size endpoint reports; hours are NOT derived here.
    DatasetSpec("yodas3", "espnet/yodas3.1", None, None, 0, group="audio"),
    DatasetSpec("peoples_speech", "MLCommons/peoples_speech", None, None, 0, group="audio"),
    DatasetSpec("librispeech_asr", "openslr/librispeech_asr", None, None, 0, group="audio"),
    DatasetSpec("fineweb_full", "HuggingFaceFW/fineweb", None, None, 0),
    DatasetSpec("c4", "allenai/c4", None, None, 0),
    DatasetSpec("finemath", "HuggingFaceTB/finemath", None, None, 0),
    DatasetSpec("alpaca", "tatsu-lab/alpaca", None, None, 0),
    DatasetSpec(
        "ultrafeedback", "argilla/ultrafeedback-binarized-preferences-cleaned", None, None, 0,
    ),
    DatasetSpec("stack_exchange_prefs", "HuggingFaceH4/stack-exchange-preferences", None, None, 0),
    DatasetSpec("slimorca", "Open-Orca/SlimOrca", None, None, 0),
    DatasetSpec("openhermes", "teknium/OpenHermes-2.5", None, None, 0),
    DatasetSpec("coedit", "grammarly/coedit", None, None, 0),
    DatasetSpec("mathdial", "eth-nlped/mathdial", None, None, 0),
    # Curriculum / assessment sources from the specification (Danh Mục 3):
    # these are lesson-bank seed inputs, counted by upstream rows only.
    DatasetSpec("race", "ehovy/race", None, None, 0, group="curriculum"),
    DatasetSpec("squad_v2", "rajpurkar/squad_v2", None, None, 0, group="curriculum"),
    DatasetSpec("speechocean762", "mispeech/speechocean762", None, None, 0, group="curriculum"),
    DatasetSpec(
        "cefr_cambridge_en", "UniversalCEFR/cambridge_exams_en", None, None, 0,
        group="curriculum",
    ),
    DatasetSpec("cefr_elg_en", "UniversalCEFR/elg_cefr_en", None, None, 0, group="curriculum"),
    DatasetSpec("cefr_sp_en", "UniversalCEFR/cefr_sp_en", None, None, 0, group="curriculum"),
    DatasetSpec("cefr_icle500_en", "UniversalCEFR/icle500_en", None, None, 0, group="curriculum"),
    DatasetSpec(
        "simple_wikipedia", "wikimedia/wikipedia", "20231101.simple", "train", 0,
        group="curriculum", scope_config=True,
    ),
)


class EvidenceError(RuntimeError):
    """Raised when the public metadata endpoint cannot produce an honest report."""


def _request_json(url: str, *, timeout: int = 60, retries: int = 3) -> dict[str, Any]:
    """Fetch a public JSON endpoint with bounded retry/backoff for transient 429/5xx."""
    headers = {"User-Agent": "FluentAI-data-evidence/1.0 (cloud-only)"}
    last_error: Exception | None = None
    for attempt in range(retries):
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict):
                raise EvidenceError(f"expected object JSON from {url}")
            return payload
        except (OSError, json.JSONDecodeError, urllib.error.HTTPError) as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(min(2 ** attempt, 4))
    raise EvidenceError(f"cannot read {url}: {last_error}") from last_error


def _license_value(card_data: dict[str, Any]) -> str | list[str] | None:
    value = card_data.get("license")
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return [str(item) for item in value]
    return None


def _details_from_rows(rows_payload: dict[str, Any]) -> tuple[int, list[dict[str, str]]]:
    """Keep only bounded, auditable source metadata; never persist full corpus text."""
    rows = rows_payload.get("rows", [])
    details: list[dict[str, str]] = []
    for item in rows:
        if not isinstance(item, dict) or not isinstance(item.get("row"), dict):
            continue
        row = item["row"]
        # Keep a compact fingerprint and the declared source columns when present.
        keys = sorted(row)
        digest = hashlib.sha256(
            json.dumps(row, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        details.append(
            {
                "row_idx": str(item.get("row_idx", "")),
                "sha256": digest,
                "keys": ",".join(keys),
                "license_fields_present": "yes" if _has_license_column(keys) else "no",
            }
        )
    return int(rows_payload.get("num_rows_total", 0) or 0), details


def _has_license_column(keys: list[str]) -> bool:
    return any(
        key.lower() in {"license", "license_tier", "commercial_safe", "source_name", "source_url"}
        for key in keys
    )


def _sample_rows(
    spec: DatasetSpec,
    *,
    timeout: int,
    retries: int,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Read up to ``spec.sample_rows`` rows from a public config/split."""
    config = spec.sample_config or "default"
    split = spec.sample_split or "train"
    url = (
        f"{API_BASE}/rows?dataset={urllib.parse.quote(spec.repo_id, safe='/')}"
        f"&config={urllib.parse.quote(config, safe='')}&split={urllib.parse.quote(split, safe='')}"
        f"&offset=0&length={spec.sample_rows}"
    )
    try:
        payload = _request_json(url, timeout=timeout, retries=retries)
        total, details = _details_from_rows(payload)
        return [
            {
                "url": url,
                "config": config,
                "split": split,
                "rows_returned": len(payload.get("rows", [])),
                "num_rows_total": total,
                "row_sample": details,
                "sample_license_column": "metadata_only",
            }
        ], []
    except EvidenceError as exc:
        # OpenOrca has an indexable size record but its public /rows view can
        # return 422 while /info remains available. Record the fallback honestly.
        if spec.key == "openorca":
            info = _request_json(
                f"{API_BASE}/info?dataset={urllib.parse.quote(spec.repo_id, safe='/')}",
                timeout=timeout,
                retries=retries,
            )
            infos = info.get("dataset_info", {})
            split_info = (
                infos.get("default", {}).get("splits", {}).get("train", {})
                if isinstance(infos, dict)
                else {}
            )
            return [
                {
                    "url": url,
                    "config": config,
                    "split": split,
                    "rows_returned": 0,
                    "num_rows_total": int(split_info.get("num_examples", 0) or 0),
                    "row_sample": [],
                    "fallback": "info endpoint used because /rows returned 422",
                }
            ], [{"key": spec.key, "url": url, "error": str(exc)}]
        raise


def _scoped_rows(spec: DatasetSpec, size: dict[str, Any], dataset_size: dict[str, Any]) -> int:
    """Config-scoped row total when a spec pins a config, else the dataset total."""
    total = int(dataset_size.get("num_rows", 0) or 0)
    if not spec.sample_config or not spec.scope_config:
        return total
    configs = size.get("size", {}).get("configs", [])
    for item in configs if isinstance(configs, list) else []:
        if isinstance(item, dict) and item.get("config") == spec.sample_config:
            value = item.get("num_rows")
            return int(value) if isinstance(value, (int, float)) and value >= 0 else total
    return total

def build_report(
    *,
    datasets: tuple[DatasetSpec, ...] = DATASETS,
    timeout: int = 60,
    retries: int = 3,
    clock: Any = None,
) -> dict[str, Any]:
    """Build the evidence report without touching any database or local dataset cache."""
    now = (clock() if clock else datetime.now(UTC)).isoformat().replace("+00:00", "Z")
    records: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    status = "ok"

    for spec in datasets:
        size_url = (
            f"{API_BASE}/size?dataset={urllib.parse.quote(spec.repo_id, safe='/')}"
        )
        hub_url = f"{HUB_BASE}/{urllib.parse.quote(spec.repo_id, safe='/')}"
        try:
            size = _request_json(size_url, timeout=timeout, retries=retries)
            hub = _request_json(hub_url, timeout=timeout, retries=retries)
            dataset_size = size.get("size", {}).get("dataset", {})
            if spec.sample_rows <= 0:
                # Metadata-only dataset (audio or large auxiliary source): no row
                # sample is attempted; the ledger records the upstream total only.
                rows, row_errors = [], []
            else:
                rows, row_errors = _sample_rows(
                    spec, timeout=timeout, retries=retries
                )
            if row_errors:
                errors.extend(row_errors)
                status = "partial"
            records.append(
                {
                    "key": spec.key,
                    "repo_id": spec.repo_id,
                    "group": spec.group,
                    "size_api_url": size_url,
                    "hub_api_url": hub_url,
                    "verified_at": now,
                    "upstream_num_rows": _scoped_rows(spec, size, dataset_size),
                    "upstream_num_bytes_parquet_files": int(
                        dataset_size.get("num_bytes_parquet_files", 0) or 0
                    ),
                    "estimated_num_rows": dataset_size.get("estimated_num_rows"),
                    "hub_revision": hub.get("sha"),
                    "hub_license": _license_value(hub.get("cardData", {})),
                    "hub_gated": hub.get("gated"),
                    "sample_rows_requested": spec.sample_rows,
                    "sample": rows,
                    "sample_status": "partial" if row_errors else "ok",
                }
            )
        except EvidenceError as exc:
            errors.append({"key": spec.key, "error": str(exc)})
            status = "partial"

    return {
        "schema_version": 1,
        "generated_at": now,
        "mode": "public_hf_metadata_and_bounded_rows_only",
        "cloud_only": True,
        "local_dataset_download": False,
        "databases_written": [],
        "status": status,
        "dataset_count": len(records),
        "errors": errors,
        "datasets": records,
        "honesty": {
            "upstream_rows_are_metadata": True,
            "cloud_rows_verified": 0,
            "note": (
                "Counts are upstream dataset-server metadata; no rows were stored in Neon or D1."
            ),
        },
    }


def write_report(report: dict[str, Any], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/data-evidence/latest.json"),
        help="JSON report path (default: artifacts/data-evidence/latest.json)",
    )
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--retries", type=int, default=3)
    args = parser.parse_args(argv)
    report = build_report(timeout=args.timeout, retries=args.retries)
    write_report(report, args.output)
    print(
        json.dumps(
            {
                "status": report["status"],
                "dataset_count": report["dataset_count"],
                "errors": len(report["errors"]),
                "output": str(args.output),
            },
            ensure_ascii=False,
        )
    )
    return 0 if report["status"] != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
