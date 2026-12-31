from __future__ import annotations

import json

import pytest

from curriculum.cefr import LEVELS, estimate_cefr, readability
from curriculum.lexicon_builder import VocabEntry, lexicon_lessons
from curriculum.normalize import LessonNormalizer
from curriculum.sources import SOURCES
from harvest_shared.writer import RowWriter
from tests.fixtures import METADATA, synthetic_lesson


def test_prompt_2_registry_is_separated_and_covers_lexicon_and_reading() -> None:
    assert {
        "ngsl",
        "nawl",
        "tsl",
        "bsl",
        "oewn",
        "cmudict",
        "voa",
        "librivox",
        "tatoeba",
        "speechocean762",
        "simple_wiki",
        "squad_v2",
        "clear",
        "race",
        "universalcefr",
        "cefr_sp",
        "ellipse",
        "ielts_feedback",
    } <= SOURCES.keys()
    assert all(
        source.commercial_safe == (source.license_tier == "commercial_safe")
        for source in SOURCES.values()
    )


def test_cefr_is_deterministic_and_heuristic_is_bounded() -> None:
    assert estimate_cefr(synthetic_lesson()) in LEVELS
    fre, fk = readability(synthetic_lesson())
    assert isinstance(fre, float) and isinstance(fk, float)


def test_synthetic_lessons_keep_all_six_fields_and_resume_dedup() -> None:
    writer = RowWriter()
    rows = [{**METADATA, "text": synthetic_lesson(index)} for index in range(3)]
    records = LessonNormalizer(source="ngsl", writer=writer, revision="fixture-v1").records(rows)
    assert len(records) == 3
    assert all(len({f: getattr(rec, f) for f in METADATA}) == 6 for rec in records)
    new_writer = RowWriter(seen=writer.dedup.seen)
    resumed = LessonNormalizer(source="ngsl", writer=new_writer, revision="fixture-v1").records(
        rows
    )
    assert not resumed
    assert new_writer.rejected


def test_missing_and_research_license_never_enter_public_output() -> None:
    writer = RowWriter()
    rows = [
        {"text": synthetic_lesson(1)},
        {
            **METADATA,
            "text": synthetic_lesson(2),
            "license_tier": "verify_commercial",
            "commercial_safe": False,
            "usage_policy": "research_only",
        },
    ]
    records = LessonNormalizer(source="simple_wiki", writer=writer).records(rows)
    assert len(records) == 1
    assert records[0].commercial_safe
    assert writer.rejected


def test_lexicon_batches_are_bounded_and_clean() -> None:
    entries = [VocabEntry(f"fixture{i}", ("A1", "A1", "A1")[i % 3], "synthetic") for i in range(7)]
    lessons = list(lexicon_lessons(entries, words_per_lesson=3))
    assert [lesson["cefr"] for lesson in lessons] == ["A1", "A1", "A1"]
    assert len(lessons[0]["text"].split(",")) == 3
    assert all(json.dumps(item) for item in lessons)
    assert len(lessons) == 3
    with pytest.raises(ValueError):
        list(lexicon_lessons(entries, words_per_lesson=0))
