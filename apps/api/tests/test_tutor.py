"""AI tutor contracts: deterministic helpers and their HTTP surface."""
from test_foundations import ORIGIN
from test_studios import authed_studio, catalog_kwargs

from fluent_api.ai_tutor import (
    dialogue_turn,
    grammar_matches,
    phoneme_feedback,
    reading_suggestions,
    tokenize,
    words,
)
from fluent_api.enums import CEFRLevel, LicenseTier, Skill
from fluent_api.models import Lesson, LessonSegment, VocabEntry


def test_tokenize_keeps_offsets_and_contractions():
    text = "Don't  stop, it's 3 p.m.!"
    tokens = tokenize(text)
    assert [t.kind for t in tokens][:3] == ["word", "word", "punct"]
    assert "number" in {t.kind for t in tokens}
    for token in tokens:
        assert text[token.start:token.end] == token.surface
    assert tokens[0].lower == "don't"
    assert len(words("Hello, world! 42")) == 3


def test_reading_suggestions_flag_long_sentences_and_syllables():
    long_sentence = ("This is a deliberately long sentence that keeps going and going to exceed "
                     "the beginner readability budget by quite a margin indeed.")
    spans = reading_suggestions(CEFRLevel.A1, long_sentence + " Extraordinarily complicated.")
    kinds = [span.kind for span in spans]
    assert "sentence" in kinds
    assert any(span.text == "Extraordinarily" for span in spans)
    assert reading_suggestions(None, "Short.") == []
    assert reading_suggestions(CEFRLevel.C2, "Short.") == []


def test_grammar_rules_are_precise_and_never_invent_a_score():
    matches = grammar_matches("a apple. he go to i school.  There ,")
    rules = {match.rule for match in matches}
    assert {"a_vs_an", "third_person_s", "capital_i", "double_space",
            "space_before_punctuation"} <= rules
    a_an = next(match for match in matches if match.rule == "a_vs_an")
    assert a_an.replacements == ("an apple",)
    third = next(match for match in matches if match.rule == "third_person_s")
    assert third.replacements == ("he goes",)
    assert grammar_matches("This is fine.") == []


def test_phoneme_feedback_names_vietnamese_contrasts():
    assert phoneme_feedback("peace", "peace") == []
    notes = phoneme_feedback("their", "there")
    assert any(note["type"] == "spelling" for note in notes)
    ends = phoneme_feedback("called", "call")
    assert any(note["type"] == "ending" for note in ends)
    phonemes = phoneme_feedback("very", "wery")
    assert any("v" in note["message_vi"] and "w" in note["message_vi"] for note in phonemes)


def test_dialogue_turn_is_scaffolded_by_level_and_marks_itself_scripted():
    reply, engine = dialogue_turn(0, "A1", "school", "speak about my day")
    assert "school" in reply and "I am" in reply
    assert engine == "scripted:socratic-v1"
    _, engine_c1 = dialogue_turn(2, "C1", "", "")
    assert engine_c1 == "scripted:socratic-v1"


async def test_tutor_http_routes_require_auth_and_use_the_public_catalog():
    engine, factory, client, token = await authed_studio()
    try:
        async with factory() as session:
            lesson = Lesson(skill=Skill.LISTENING, cefr_level=CEFRLevel.B1,
                            stream_url="https://example.invalid/a.mp3",
                            **catalog_kwargs("Public listening on peace"))
            research = Lesson(skill=Skill.LISTENING, cefr_level=CEFRLevel.B1,
                              stream_url="https://example.invalid/r.mp3",
                              license_tier=LicenseTier.RESEARCH_NON_COMMERCIAL,
                              commercial_safe=False,
                              **catalog_kwargs("Research listening on peace"))
            entry = VocabEntry(lemma="peace", ipa="/piːs/", definition="calm",
                               cefr_level=CEFRLevel.A2, frequency_rank=120,
                               **{k: v for k, v in catalog_kwargs("vocabulary").items() if k != "title"})
            session.add_all([lesson, research, entry])
            await session.flush()
            segment = LessonSegment(lesson_id=lesson.id, start_ms=0, end_ms=1000,
                                     transcript="Their peace is gone")
            session.add(segment)
            await session.commit()
            lesson_id, segment_id = lesson.id, segment.id
        headers = {**ORIGIN, "Authorization": f"Bearer {token}"}

        # Unauthenticated callers never reach tutor logic.
        unauth = await client.post("/api/v1/tutor/text/analyze",
                                   json={"text": "a apple"}, headers=ORIGIN)
        assert unauth.status_code == 401

        analyzed = await client.post("/api/v1/tutor/text/analyze",
                                     json={"text": "a apple. he go to school.", "cefr": "A2"},
                                     headers=headers)
        assert analyzed.status_code == 200
        body = analyzed.json()
        assert body["stats"]["word_count"] >= 5
        assert any(match["rule"] == "a_vs_an" for match in body["grammar"])
        assert body["engine"] == "deterministic-rules-v1"

        feedback = await client.post("/api/v1/tutor/segment/feedback",
                                     json={"lesson_id": lesson_id, "segment_id": segment_id,
                                           "transcript": "There peace is gone"},
                                     headers=headers)
        assert feedback.status_code == 200
        fb = feedback.json()
        assert 0 < fb["score"] <= 100
        assert fb["reference"] == "Their peace is gone"
        assert fb["source_name"] == "unit-fixture"
        assert any("Their" in item or "their" in item for item in fb["feedback"])

        missing = await client.post("/api/v1/tutor/segment/feedback",
                                    json={"lesson_id": lesson_id, "segment_id": "nope",
                                          "transcript": "x"},
                                    headers=headers)
        assert missing.status_code == 404

        searched = await client.post("/api/v1/tutor/catalog/search",
                                     json={"query": "peace", "limit": 5}, headers=headers)
        assert searched.status_code == 200
        hits = searched.json()["hits"]
        assert [hit for hit in hits if hit["kind"] == "vocabulary"]
        # Research-only rows stay out of the grounded catalog.
        lesson_hits = [hit for hit in hits if hit["kind"] == "lesson"]
        assert [hit["title"] for hit in lesson_hits] == ["Public listening on peace"]

        turn = await client.post("/api/v1/tutor/dialogue/turn",
                                 json={"turn": 0, "cefr": "A1", "topic": "travel"},
                                 headers=headers)
        assert turn.status_code == 200
        assert turn.json()["available_llm"] is False
        assert turn.json()["engine"] == "scripted:socratic-v1"
    finally:
        await client.aclose()
        await engine.dispose()
