from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from evidence import pipeline


def _fake_request(url: str, *, timeout: int = 60, retries: int = 3) -> dict[str, Any]:
    del timeout, retries
    if "/size?" in url:
        return {"size": {"dataset": {"num_rows": 123, "num_bytes_parquet_files": 456}}}
    if "/rows?" in url:
        return {
            "num_rows_total": 123,
            "rows": [
                {
                    "row_idx": 0,
                    "row": {"text": "sample", "id": "x", "url": "https://example.invalid"},
                }
            ],
        }
    if url.endswith("/api/datasets/example/repo"):
        return {"sha": "abc", "cardData": {"license": "mit"}, "gated": False}
    raise AssertionError(f"unexpected URL: {url}")


def test_build_report_has_evidence_only_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pipeline, "_request_json", _fake_request)
    spec = pipeline.DatasetSpec("example", "example/repo", "default", "train", 2)
    fixed = datetime(2027, 1, 1, tzinfo=UTC)

    report = pipeline.build_report(datasets=(spec,), clock=lambda: fixed)

    assert report["status"] == "ok"
    assert report["cloud_only"] is True
    assert report["local_dataset_download"] is False
    assert report["databases_written"] == []
    assert report["honesty"]["cloud_rows_verified"] == 0
    dataset = report["datasets"][0]
    assert dataset["upstream_num_rows"] == 123
    assert dataset["hub_license"] == "mit"
    assert dataset["sample"][0]["rows_returned"] == 1
    assert dataset["sample_status"] == "ok"
    sample = dataset["sample"][0]["row_sample"][0]
    assert sample["row_idx"] == "0"
    assert len(sample["sha256"]) == 64
    assert "license_fields_present" in sample


def test_partial_sample_is_reported_without_inventing_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_request(url: str, *, timeout: int = 60, retries: int = 3) -> dict[str, Any]:
        del timeout, retries
        if "/size?" in url:
            return {"size": {"dataset": {"num_rows": 4_233_923, "num_bytes_parquet_files": 1}}}
        if "/rows?" in url:
            raise pipeline.EvidenceError("HTTP Error 422: Unprocessable Content")
        if "/info?" in url:
            return {
                "dataset_info": {
                    "default": {"splits": {"train": {"num_examples": 4_233_923}}}
                }
            }
        if url.endswith("/api/datasets/Open-Orca/OpenOrca"):
            return {"sha": "deadbeef", "cardData": {"license": "mit"}, "gated": False}
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr(pipeline, "_request_json", fake_request)
    spec = pipeline.DatasetSpec("openorca", "Open-Orca/OpenOrca", "default", "train", 2)
    report = pipeline.build_report(datasets=(spec,))

    assert report["status"] == "partial"
    assert report["errors"][0]["key"] == "openorca"
    dataset = report["datasets"][0]
    assert dataset["sample_status"] == "partial"
    assert dataset["sample"][0]["rows_returned"] == 0
    assert dataset["sample"][0]["num_rows_total"] == 4_233_923
    assert dataset["sample"][0]["row_sample"] == []


def test_openorca_info_fallback_keeps_dataset_count(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_request(url: str, *, timeout: int = 60, retries: int = 3) -> dict[str, Any]:
        del timeout, retries
        if "/size?" in url:
            return {"size": {"dataset": {"num_rows": 4_233_923}}}
        if "/rows?" in url:
            raise pipeline.EvidenceError("HTTP Error 422")
        if "/info?" in url:
            return {"dataset_info": {"default": {"splits": {"train": {"num_examples": 4_233_923}}}}}
        if url.endswith("/api/datasets/Open-Orca/OpenOrca"):
            return {"sha": "deadbeef", "cardData": {"license": "mit"}}
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr(pipeline, "_request_json", fake_request)
    spec = pipeline.DatasetSpec("openorca", "Open-Orca/OpenOrca", "default", "train", 2)
    report = pipeline.build_report(datasets=(spec,))
    assert report["dataset_count"] == 1
    assert report["datasets"][0]["upstream_num_rows"] == 4_233_923
    assert report["datasets"][0]["sample"][0]["fallback"]


def test_write_report_creates_parent(tmp_path) -> None:
    output = tmp_path / "nested" / "latest.json"
    pipeline.write_report({"status": "ok"}, output)
    assert output.read_text(encoding="utf-8").startswith('{\n  "status": "ok"')
