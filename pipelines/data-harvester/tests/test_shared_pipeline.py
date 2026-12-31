from __future__ import annotations

import pytest
from pydantic import ValidationError

from harvest_shared import HarvestRecord, RejectionReason
from harvest_shared.catalog import Catalogue, CatalogueRecord
from harvest_shared.checkpoint import Checkpoint
from harvest_shared.cloud import (
    CloudObject,
    DestinationRefused,
    HFSink,
    PostgresSink,
    R2PutSink,
    R2Sink,
)
from harvest_shared.dedup import BoundedDedup
from harvest_shared.model import SIX_LICENSE_FIELDS, Destination
from harvest_shared.stream import PrefixFilteredRows, ReadOnlyDatasetLoader, SourceFile
from harvest_shared.writer import RowWriter
from tests.fixtures import METADATA, TEXT, CloudMemoryStore, row


def test_schema_requires_all_six_fields_and_literal_boolean() -> None:
    assert HarvestRecord.model_validate(METADATA).commercial_safe is True
    for field in SIX_LICENSE_FIELDS:
        raw = dict(METADATA)
        raw.pop(field)
        with pytest.raises(ValidationError):
            HarvestRecord.model_validate(raw)
    for invalid in ("true", "false", 1, 0, None):
        with pytest.raises(ValidationError):
            HarvestRecord.model_validate({**METADATA, "commercial_safe": invalid})


def test_tier_and_boolean_cannot_upgrade_each_other() -> None:
    with pytest.raises(ValidationError):
        HarvestRecord.model_validate({**METADATA, "license_tier": "verify_commercial"})
    with pytest.raises(ValidationError):
        HarvestRecord.model_validate(
            {**METADATA, "commercial_safe": False, "usage_policy": "research_only"}
        )
    research = HarvestRecord.model_validate(
        {
            **METADATA,
            "license_tier": "research_non_commercial",
            "usage_policy": "research_only",
            "commercial_safe": False,
        }
    )
    assert not research.commercial_safe


def test_filter_rejections_clean_text_and_hash_dedup() -> None:
    writer = RowWriter()
    assert writer.accept(row(1), TEXT) is not None
    assert writer.accept(row(2), TEXT) is None
    assert writer.accept(row(3, source_name="x", source_url=""), TEXT) is None
    assert writer.accept(row(4), "too short") is None
    assert writer.accept(row(5), "bad\ufffdtext" + "x" * 80) is None
    assert writer.accept(row(6, source_url="https://www.oxford3000.com/"), TEXT) is None
    assert writer.rejected[RejectionReason.DUPLICATE] == 1
    assert writer.rejected[RejectionReason.MISSING_LICENSE] == 1
    assert writer.rejected[RejectionReason.TOO_SHORT] == 1
    assert writer.rejected[RejectionReason.GARBAGE_TEXT] == 1
    assert writer.rejected[RejectionReason.BLOCKED_SOURCE] == 1
    assert writer.emitted == 1


def test_bounded_dedup_and_cloud_checkpoint_resume() -> None:
    store = CloudMemoryStore()
    checkpoint = Checkpoint(Destination.HF, "synthetic", store)
    checkpoint.state.cursor = {"row": 2, "revision": "arg"}
    checkpoint.state.processed = 2
    checkpoint.state.seen = ["f" * 64]
    checkpoint.save()
    resumed = Checkpoint(Destination.HF, "synthetic", store).load()
    assert resumed.cursor == {"row": 2, "revision": "arg"}
    assert resumed.seen == ["f" * 64]
    assert resumed.processed == 2
    dedup = BoundedDedup(max_fingerprints=1)
    assert dedup.add("first")
    with pytest.raises(OverflowError):
        dedup.add("second")


def test_catalog_routes_non_commercial_away_from_public() -> None:
    store = CloudMemoryStore()
    public = Catalogue(Destination.R2, "public", store, "jsonl")
    research = Catalogue(Destination.R2, "research_only", store, "jsonl")
    safe = CatalogueRecord(
        **METADATA,
        text=TEXT,
        cefr="A2",
        content_hash="a" * 64,
        source_revision="rev",
        record_id="synthetic-1",
    )
    research_row = CatalogueRecord(
        **{
            **METADATA,
            "license_tier": "verify_commercial",
            "usage_policy": "research_only",
            "commercial_safe": False,
        },
        text=TEXT,
        cefr="B1",
        content_hash="b" * 64,
        source_revision="rev",
        record_id="synthetic-2",
    )
    assert public.route(safe) == "public"
    assert research.route(research_row) == "research_only"
    with pytest.raises(ValueError):
        public.checked([research_row])
    obj = research.batch([research_row])
    assert obj.key.startswith("research_only/")
    with pytest.raises(ValueError):
        research.checked([safe])


def test_sinks_fail_closed_without_cloud_adapter() -> None:
    for sink in (HFSink(), R2Sink(), PostgresSink()):
        with pytest.raises(DestinationRefused):
            sink.put_many([CloudObject("part.jsonl", b"{}\n")])


def test_parquet_and_jsonl_sink_memory_roundtrip() -> None:
    from pyarrow import parquet as pq

    from tests.fixtures import jsonl_bytes, parquet_bytes

    store = CloudMemoryStore()
    for fmt, writer in [("parquet", parquet_bytes), ("jsonl", jsonl_bytes)]:
        catalogue = Catalogue(Destination.HF, "public", store, fmt)
        record = CatalogueRecord(
            **METADATA,
            text=TEXT,
            cefr="A2",
            content_hash="c" * 64,
            source_revision="rev",
            record_id="synthetic-3",
        )
        obj = catalogue.batch([record])
        store.put_many([obj])
        found = store.read(obj.key)
        assert found == writer([record.to_dict()])
        if fmt == "parquet":
            table = pq.read_table(__import__("io").BytesIO(found))
            assert table.column_names[:6] == list(METADATA)
            assert table.num_rows == 1


def test_r2_write_adapter_requires_namespace_and_cap() -> None:
    class FakePut:
        def __init__(self) -> None:
            self.calls: list[dict] = []

        def put_object(self, **kwargs: object) -> None:
            self.calls.append(kwargs)

    fake = FakePut()
    sink = R2PutSink(client=fake, bucket="fixture", prefix="public/", budget_bytes=1024)
    assert sink.put_many([CloudObject("public/a.jsonl", b"1234")]) == 1
    with pytest.raises(ValueError):
        sink.put_many([CloudObject("research_only/b.jsonl", b"1234")])
    with pytest.raises(OverflowError):
        sink.put_many([CloudObject("public/b.jsonl", b"x" * 1021)])
    assert len(fake.calls) == 1

    with pytest.raises(ValueError):
        R2PutSink(client=fake, bucket="fixture", prefix="public/", budget_bytes=9_500_000_000)


def test_stream_contract_restricts_files_and_orders_shuffle_before_take(monkeypatch) -> None:
    from importlib import import_module

    module = import_module("harvest_shared.stream")
    with pytest.raises(ValueError):
        ReadOnlyDatasetLoader().read(
            [SourceFile("legacy.py", "parquet")], streaming=True, split="train"
        )
    with pytest.raises(ValueError):
        ReadOnlyDatasetLoader().read(
            [SourceFile("data.parquet", "parquet")], streaming=False, split="train"
        )

    def fake_load_dataset(name, *, data_files, split, streaming, trust_remote_code):
        assert name == "parquet"
        assert data_files == {"train": ["data.parquet"]}
        assert streaming and trust_remote_code is False
        from tests.fixtures import BoundedIterable

        return BoundedIterable([row(1), row(2)])

    monkeypatch.setattr(module, "load_dataset", fake_load_dataset)
    result = ReadOnlyDatasetLoader().read(
        [SourceFile("data.parquet", "parquet")], streaming=True, split="train"
    )
    bounded = PrefixFilteredRows(result).bounded(limit=1)
    assert result.calls == [("shuffle", (42, 10_000)), ("take", 1)]
    assert len(list(bounded)) == 1
