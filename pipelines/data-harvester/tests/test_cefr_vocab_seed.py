"""Pure-function tests for the CEFR vocabulary seed generator."""
from __future__ import annotations

from curriculum.cefr_vocab_seed import build_rows, gloss, to_sql


def test_build_rows_filters_bad_inputs_and_deduplicates():
    raw = [
        {"ud_word": "Accent", "ud_word_level": "b2", "ud_word_pos": "noun"},
        {"ud_word": "accent", "ud_word_level": "B2", "ud_word_pos": "noun"},
        {"ud_word": "hello!!", "ud_word_level": "A1", "ud_word_pos": "interjection"},
        {"ud_word": "run", "ud_word_level": "ZZ", "ud_word_pos": "verb"},
        {"ud_word": "", "ud_word_level": "A1", "ud_word_pos": "noun"},
    ]
    rows, skipped = build_rows(raw, limit=10)
    assert len(rows) == 1 and rows[0]["lemma"] == "accent" and rows[0]["level"] == "B2"
    assert skipped == 4


def test_gloss_is_honest_and_never_invents_a_meaning():
    text = gloss("C1", "adjective")
    assert "adjective" in text and "C1" in text
    assert "dictionary gloss pending" in text
    assert gloss("B1", "") .startswith("word")


def test_to_sql_marks_licence_and_usage_policy():
    rows = [{"id": "cefr-b2-accent", "lemma": "accent", "level": "B2", "pos": "noun",
             "definition": gloss("B2", "noun")}]
    sql = to_sql(rows, source_name="Alex123321/english_cefr_dataset")
    assert "INSERT OR IGNORE INTO vocab_entries" in sql
    assert "'Apache-2.0', 'commercial_safe', 'cefr_level_only_gloss_pending', 1);" in sql
    assert "Alex123321/english_cefr_dataset" in sql
