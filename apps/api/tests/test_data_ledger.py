"""Public data-ledger contract: honest upstream metadata, never stored-row claims."""
from httpx import ASGITransport, AsyncClient
from test_foundations import make_test_app

from fluent_api.data_ledger import load_evidence, summarize_ledger
from fluent_api.main import build_app


def sample_payload():
    return {
        "generated_at": "2027-01-01T05:20:26Z",
        "status": "ok",
        "datasets": [
            {"key": "fineweb_edu", "repo_id": "HuggingFaceFW/fineweb-edu", "upstream_num_rows": 3496736741,
             "upstream_num_bytes_parquet_files": 10358470137499, "hub_license": "odc-by",
             "verified_at": "2027-01-01T05:20:26Z", "hub_revision": "abc123", "hub_gated": False},
            {"key": "wiki", "repo_id": "wikimedia/wikipedia", "upstream_num_rows": 61614907,
             "upstream_num_bytes_parquet_files": 0, "hub_license": ["cc-by-sa-3.0", "gfdl"],
             "verified_at": "2027-01-01T05:20:26Z", "hub_revision": "def456", "hub_gated": False},
        ],
        "honesty": {"upstream_rows_are_metadata": True, "cloud_rows_verified": 0,
                    "note": "Counts are upstream dataset-server metadata."},
    }


def test_summarize_ledger_totals_and_license_text():
    summary = summarize_ledger(sample_payload())
    assert summary["confirmed_rows"] == 3_496_736_741 + 61_614_907
    assert summary["cloud_rows_stored"] == 0
    assert summary["upstream_rows_are_metadata"] is True
    assert summary["dataset_count"] == 2
    assert summary["datasets"][1]["license"] == "cc-by-sa-3.0, gfdl"
    assert summary["group_rows"]["text"] == 3_496_736_741 + 61_614_907


def test_summarize_groups_audio_and_curriculum():
    payload = {"datasets": [
        {"key": "a", "repo_id": "x/a", "upstream_num_rows": 100, "group": "audio"},
        {"key": "b", "repo_id": "x/b", "upstream_num_rows": 50, "group": "curriculum"},
        {"key": "c", "repo_id": "x/c", "upstream_num_rows": 7},
    ], "honesty": {}}
    summary = summarize_ledger(payload)
    assert summary["group_rows"] == {"audio": 100, "curriculum": 50, "text": 7}
    assert summary["datasets"][0]["group"] == "audio"
    assert summary["datasets"][2]["group"] == "text"


def test_summarize_handles_missing_or_bad_rows():
    payload = {"datasets": [{"key": "x", "repo_id": "a/b", "upstream_num_rows": None}, {"key": "y", "repo_id": "c/d"}], "honesty": {}}
    summary = summarize_ledger(payload)
    assert summary["confirmed_rows"] == 0
    assert summary["datasets"][0]["rows"] is None
    assert summary["datasets"][0]["license"] == "not declared"


def test_load_evidence_returns_none_for_missing_file(tmp_path):
    assert load_evidence(tmp_path / "missing.json") is None
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert load_evidence(bad) is None


async def test_ledger_route_is_public_and_reports_honest_totals(monkeypatch, tmp_path):
    evidence = tmp_path / "latest.json"
    import json as _json
    evidence.write_text(_json.dumps(sample_payload()), encoding="utf-8")
    monkeypatch.setattr("fluent_api.data_ledger.DEFAULT_EVIDENCE_PATH", evidence)
    engine, factory = await make_test_app()
    app = build_app(session_factory=factory)
    client = AsyncClient(transport=ASGITransport(app=app), base_url="https://test")
    try:
        response = await client.get("/api/v1/data/ledger")
        assert response.status_code == 200
        body = response.json()
        assert body["confirmed_rows"] == 3_496_736_741 + 61_614_907
        assert body["cloud_rows_stored"] == 0
        assert "Hugging Face" in body["source"]
        assert body["datasets"][0]["repo_id"] == "HuggingFaceFW/fineweb-edu"
    finally:
        await client.aclose()
        await engine.dispose()


async def test_ledger_route_reports_503_without_evidence(monkeypatch, tmp_path):
    monkeypatch.setattr("fluent_api.data_ledger.DEFAULT_EVIDENCE_PATH", tmp_path / "nope.json")
    engine, factory = await make_test_app()
    app = build_app(session_factory=factory)
    client = AsyncClient(transport=ASGITransport(app=app), base_url="https://test")
    try:
        response = await client.get("/api/v1/data/ledger")
        assert response.status_code == 503
    finally:
        await client.aclose()
        await engine.dispose()


def test_summarize_audio_hours_reports_measured_and_claimed():
    from fluent_api.data_ledger import summarize_audio_hours
    payload = {
        "measurements": [{"dataset": "espnet/yodas3.1", "estimated_hours": 1066.6,
                         "rows_counted": 4076191, "configs_counted": 88, "configs_missing": 15}],
        "claimed_by_spec": {"yodas_v3_hours": 1100000},
        "caveat": "upstream paper claim",
        "note": "not a stored total",
    }
    summary = summarize_audio_hours(payload)
    assert summary["measured_hours"] == 1066.6
    assert summary["claimed_by_spec"]["yodas_v3_hours"] == 1100000
    assert "paper claim" in summary["caveat"]
    assert summarize_audio_hours(None) is None
