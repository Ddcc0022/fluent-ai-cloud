"""Audio-hours measurement: the pure arithmetic and the honest report shape."""
from __future__ import annotations

import json

from evidence.audio_hours import build_audio_hours_report, measure_yodas


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_measure_yodas_sums_mean_length_by_rows(monkeypatch):
    def fake_urlopen(request, timeout=30):
        url = request.full_url
        if "/size?" in url:
            return FakeResponse({"size": {"configs": [
                {"config": "en_metadata", "num_rows": 1000},
                {"config": "fr_metadata", "num_rows": 2000},
                {"config": "preview", "num_rows": 10},
            ]}})
        if "config=en_metadata" in url:
            return FakeResponse({"statistics": [
                {"column_name": "length", "column_statistics": {"mean": 3600000.0}},
            ]})
        if "config=fr_metadata" in url:
            return FakeResponse({"statistics": [
                {"column_name": "length", "column_statistics": {"mean": 1800000.0}},
            ]})
        raise AssertionError("unexpected url " + url)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    result = measure_yodas("example/yodas")
    # 1000 rows * 1h + 2000 rows * 0.5h = 2000 hours
    assert result["estimated_hours"] == 2000.0
    assert result["configs_counted"] == 2
    assert result["rows_counted"] == 3000


def test_report_includes_spec_claims_and_caveat(monkeypatch):
    monkeypatch.setattr(
        "evidence.audio_hours.measure_yodas",
        lambda dataset="espnet/yodas3.1": {
            "dataset": dataset, "configs_counted": 1, "configs_missing": 0,
            "rows_counted": 10, "estimated_hours": 1.0, "note": "stub",
        },
    )
    report = build_audio_hours_report()
    assert report["claimed_by_spec"]["yodas_v3_hours"] == 1100000
    assert "upstream paper claim" in report["caveat"]
    assert report["measurements"] and "estimated_hours" in report["measurements"][0]
