from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from ai_corpus.live_job import (
    ALLOWLIST,
    checked_source,
    cloud_read_smoke,
    job_main,
    run_live,
    source_text,
)
from ai_corpus.manifest import load_manifest
from harvest_shared.checkpoint import ScanCheckpoint
from tests.fixtures import TEXT, CloudMemoryStore


class FakeRows:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows, self.calls = rows, []

    def shuffle(self, *, seed: int, buffer_size: int) -> FakeRows:
        self.calls.append(("shuffle", seed, buffer_size))
        return self

    def take(self, limit: int) -> FakeRows:
        self.calls.append(("take", limit))
        self.rows = self.rows[:limit]
        return self

    def __iter__(self) -> Any:
        return iter(self.rows)


@dataclass
class FakeHub(CloudMemoryStore):
    card: str
    rows: list[dict[str, Any]]

    def get_text(self, path: str, *, revision: str) -> str:
        assert path.endswith("/README.md")
        assert revision in path
        return self.card

    def stream_files(self, **kwargs: Any) -> FakeRows:
        self.calls = kwargs
        assert kwargs["format"] == "parquet"
        assert not any(name.endswith(".py") for name in kwargs["files"])
        return FakeRows(self.rows)


def test_two_allowlisted_sources_reconcile_with_tiny_fixture_stream() -> None:
    allowlist = load_manifest(ALLOWLIST)
    fine = checked_source(allowlist, "fineweb_10bt")
    chat = checked_source(allowlist, "ultrachat_sft")
    assert fine["repo_id"] == "HuggingFaceFW/fineweb-edu"
    assert chat["repo_id"] == "HuggingFaceH4/ultrachat_200k"
    assert fine["license"] and chat["license"]

    status = CloudMemoryStore()
    report = run_live(
        source_ids=["fineweb_10bt"],
        limit=2,
        hub=FakeHub(
            "license: odc-by\n", [{"text": TEXT, "id": "a", "url": "https://example.invalid/a"}] * 2
        ),
        checkpoint_store=status,
        commercial_only=True,
        run_id="synthetic",
    )
    item = report["sources"][0]
    assert item["rows_read"] == 2
    assert item["rows_emitted"] == 1
    assert item["rows_cloud_verified"] == 0
    assert item["rejections"] == {"duplicate": 1}
    assert item["checkpoint_committed"] is True
    assert report["cloud_rows_verified"] == 0
    assert list(status.objects) == ["checkpoints/synthetic-fineweb_10bt.json"]
    assert ScanCheckpoint.from_json(status.read(list(status.objects)[0])).done is True

    messages = [{"role": "user", "content": TEXT}, {"role": "assistant", "content": "A response."}]
    chat_report = run_live(
        source_ids=["ultrachat_sft"],
        limit=1,
        hub=FakeHub("license: mit\n", [{"messages": messages}]),
        checkpoint_store=status,
        commercial_only=True,
    )
    assert chat_report["sources"][0]["rows_emitted"] == 1
    assert chat_report["cloud_rows_verified"] == 0


def test_live_job_is_narrow_and_requires_commercial_choice() -> None:
    allowlist = load_manifest(ALLOWLIST)
    with pytest.raises(ValueError):
        checked_source(allowlist, "not-in-allowlist")
    with pytest.raises(ValueError):
        run_live(
            source_ids=["fineweb_10bt"],
            limit=0,
            hub=object(),
            checkpoint_store=object(),
            commercial_only=True,
        )
    with pytest.raises(ValueError):
        run_live(
            source_ids=["fineweb_10bt"],
            limit=1,
            hub=object(),
            checkpoint_store=object(),
            commercial_only=False,
        )
    with pytest.raises(RuntimeError):
        job_main()
    with pytest.raises(ValueError):
        cloud_read_smoke(source_id="not-in-allowlist", limit=1, commercial_only=True)
    with pytest.raises(ValueError):
        cloud_read_smoke(source_id="fineweb_10bt", limit=0, commercial_only=True)


def test_source_projection_drops_unvetted_chat_metadata_and_rejects_bad_url() -> None:
    source = checked_source(load_manifest(ALLOWLIST), "ultrachat_sft")
    assert source_text(source, {"messages": [{"role": "user", "content": TEXT}]}) is not None
    assert source_text(source, {"messages": [], "header": {"ip": "private"}}) is None
    fine = checked_source(load_manifest(ALLOWLIST), "fineweb_10bt")
    assert source_text(fine, {"text": TEXT, "id": "a", "url": "javascript:x"}) is None
    assert (
        source_text(fine, {"text": TEXT, "id": "a", "url": "https://example.invalid/a"}) is not None
    )


def test_license_marker_covers_declared_families() -> None:
    from ai_corpus.live_job import license_marker
    assert license_marker("MIT") == "license: mit"
    assert license_marker("ODC-By 1.0") == "license: odc-by"
    assert license_marker("CC BY-SA 3.0") == "creativecommons.org/licenses/by-sa"
    with pytest.raises(ValueError):
        license_marker("proprietary")


def test_simple_wikipedia_adapter_maps_title_and_url() -> None:
    allowlist = load_manifest(ALLOWLIST)
    source = checked_source(allowlist, "simple_wikipedia")
    assert source["repo_id"] == "wikimedia/wikipedia"
    row = {"title": "April", "text": "April is a month.", "url": "https://simple.wikipedia.org/wiki/April"}
    selected = source_text(source, row)
    assert selected is not None
    text, ident, url = selected
    assert text == "April is a month." and ident == "simplewiki:April"
    assert url.startswith("https://simple.wikipedia.org/")
    # Missing or non-http fields are rejected, never guessed.
    assert source_text(source, {"title": "X", "text": "t", "url": "ftp://x"}) is None
    assert source_text(source, {"text": "t", "url": "https://x"}) is None
