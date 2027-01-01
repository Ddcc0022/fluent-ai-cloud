"""Pure-function tests for the Simple English Wikipedia reading seed generator."""
from __future__ import annotations

from curriculum.simple_wiki_seed import _slug, build_sql, cefr_for


def _source():
    return {
        "source_name": "wikimedia/wikipedia",
        "license": "CC BY-SA 3.0 / GFDL (Wikimedia terms; attribution + share-alike)",
        "usage_policy": "commercial_reuse_with_attribution",
    }


def test_cefr_heuristic_orders_short_and_long_texts():
    short = "The cat sat on the mat. It was happy. The sun was warm."
    long_text = (
        "Photosynthesis is a complex biological process enabling organisms to "
        "convert electromagnetic radiation into chemical energy; therefore the "
        "phenomenon requires careful experimental verification. "
    ) * 4
    assert cefr_for(short) in {"A2", "B1"}
    assert cefr_for(long_text) in {"B2", "C1"}
    assert cefr_for("") == "A1"


def test_build_sql_emits_commercial_safe_rows_and_skips_invalid():
    article = " ".join(["April is the fourth month of the year."] * 12)
    rows = [
        {"title": "April", "text": article, "url": "https://simple.wikipedia.org/wiki/April"},
        {"title": "Bad", "text": article, "url": "ftp://bad"},
        {"title": "Tiny", "text": "too short", "url": "https://simple.wikipedia.org/wiki/Tiny"},
    ]
    body, stats = build_sql(rows, _source(), limit=10)
    assert stats["rows_emitted"] == 1
    assert stats["rows_rejected"] == 2
    assert "INSERT OR IGNORE INTO lessons" in body
    assert "'commercial_safe', 'commercial_reuse_with_attribution', 1, 0);" in body
    assert "Simple English Wikipedia" in body
    assert "lesson_segments" in body


def test_slug_is_deterministic_and_bounded():
    first = _slug("April")
    assert first == _slug("April")
    assert first.startswith("simplewiki-april-") and len(first) < 120
    assert _slug("Café & résumé") != _slug("Cafe")
