"""Prompt 4 HTTP and pure grading tests; SQLite in memory is explicitly a fake."""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from test_foundations import ORIGIN, USER, make_test_app

from fluent_api.dictation import dictation_hints, grade_dictation
from fluent_api.enums import CEFRLevel, LicenseTier, Skill
from fluent_api.main import build_app
from fluent_api.models import (
    Lesson,
    LessonSegment,
    ReadingQuestion,
    User,
    UserSrsCard,
    VocabEntry,
)
from fluent_api.reading_questions import ORIGINAL_QUESTIONS, QUESTIONS


async def authed_studio():
    engine, factory = await make_test_app()
    app = build_app(session_factory=factory)
    client = AsyncClient(transport=ASGITransport(app=app), base_url="https://test")
    registered = await client.post("/api/v1/auth/register", json=USER, headers=ORIGIN)
    assert registered.status_code == 201, registered.text
    return engine, factory, client, registered.json()["access_token"]


async def test_memory_sqlite_is_an_explicit_unit_fake():
    engine, factory = await make_test_app()
    app = build_app(session_factory=factory)
    assert app.state.session_factory is factory
    async with factory() as session:
        assert session.bind is not None and session.bind.dialect.name == "sqlite"
    await engine.dispose()


def catalog_kwargs(name: str, **overrides):
    values = {
        "title": name, "source_name": "unit-fixture", "source_url": "https://example.invalid/source",
        "license": "CC-BY-4.0", "usage_policy": "commercial-ok",
    }
    values.update(overrides)
    return values


def test_myers_diff_exact_missing_extra_and_phonetic_errors_with_vi_feedback():
    result = grade_dictation("Their peace is gone", "There piece is goes")
    assert result.score == 25.0
    assert {part.kind for part in result.difference} == {"correct", "mismatch", "extra", "missing"}
    assert sum(len(part.value.split()) for part in result.difference) == 5
    assert any("đồng âm" in item and "their" in item for item in result.feedback)
    assert any("âm cuối" in item and "gone" in item for item in result.feedback)
    missing = grade_dictation("She called twice", "She twice")
    assert any(part.kind == "missing" for part in missing.difference)
    assert missing.score == 66.67
    assert grade_dictation("One, two!", "one two").score == 100.0
    hints = dictation_hints("Their peace")
    assert hints["level"] == 0 and hints["max_level"] == 2
    assert set(hints) == {"level", "hint", "ipa", "max_level"}


async def test_catalog_routes_are_commercial_safe_and_studio_grade_requires_auth():
    engine, factory, client, token = await authed_studio()
    try:
        async with factory() as session:
            lesson = Lesson(
                skill=Skill.LISTENING, cefr_level=CEFRLevel.B1, stream_url="https://example.invalid/a.mp3",
                **catalog_kwargs("Public listening"),
            )
            research = Lesson(
                skill=Skill.LISTENING, cefr_level=CEFRLevel.B1, stream_url="https://example.invalid/r.mp3",
                **catalog_kwargs("Research listening", license_tier=LicenseTier.RESEARCH_NON_COMMERCIAL,
                                 commercial_safe=False),
            )
            reading = Lesson(
                skill=Skill.READING, cefr_level=CEFRLevel.A2,
                stream_url="https://example.invalid/read",
                **catalog_kwargs("A public reading"),
            )
            session.add_all([lesson, research, reading])
            await session.flush()
            segment = LessonSegment(
                lesson_id=lesson.id, start_ms=0, end_ms=1000, transcript="Their peace is gone",
            )
            session.add(segment)
            reading_segment = LessonSegment(
                lesson_id=reading.id, start_ms=0, end_ms=1000,
                transcript="A public reading example.",
            )
            session.add(reading_segment)
            entry = VocabEntry(
                lemma="peace", ipa="/piːs/", definition="calm",
                audio_url="https://example.invalid/peace.mp3", cefr_level=CEFRLevel.A2,
                frequency_rank=120, **{k: v for k, v in catalog_kwargs("vocabulary").items() if k != "title"},
            )
            private_entry = VocabEntry(
                lemma="research", definition="not-public",
                license_tier=LicenseTier.VERIFY_COMMERCIAL, commercial_safe=False,
                **{k: v for k, v in catalog_kwargs("private vocabulary").items() if k != "title"},
            )
            session.add_all([entry, private_entry])
            await session.commit()
            lesson_id, segment_id, reading_id = lesson.id, segment.id, reading.id
            entry_id, private_id = entry.id, private_entry.id
        unauth = await client.post("/api/v1/dictation/grade", json={
            "lesson_id": lesson_id, "segment_id": segment_id, "text": "Their piece is gone",
        })
        assert unauth.status_code == 401
        auth = {"Authorization": f"Bearer {token}"}
        listed = await client.get("/api/v1/lessons", headers=auth)
        assert listed.status_code == 200 and [row["title"] for row in listed.json()["items"]] == ["Public listening"]
        assert (await client.get(
            "/api/v1/lessons", params={"commercial_safe": "false"}, headers=auth
        )).status_code == 403
        assert [row["id"] for row in (await client.get("/api/v1/lessons", params={"skill": "reading"}, headers=auth)).json()["items"]] != [lesson_id]
        public = await client.get(f"/api/v1/lessons/{lesson_id}", headers=auth)
        assert public.status_code == 200 and len(public.json()["segments"]) == 1
        assert (await client.get(f"/api/v1/lessons/{research.id}", headers=auth)).status_code == 404
        grade = await client.post("/api/v1/dictation/grade", headers=auth, json={
            "lesson_id": lesson_id, "segment_id": segment_id, "text": "Their piece is gone",
        })
        assert grade.status_code == 200
        assert grade.json()["score"] == 75.0
        assert any(part["kind"] == "mismatch" for part in grade.json()["difference"])
        assert (await client.get("/api/v1/reading", headers=auth)).json()["items"][0]["id"] == reading_id
        reading_out = await client.get(f"/api/v1/reading/{reading_id}", headers=auth)
        assert reading_out.status_code == 200 and reading_out.json()["known_vocab_percent"] is None
        assert reading_out.json()["sections"][0]["paragraphs"][0][0]["text"] == "A"
        questions = await client.get(f"/api/v1/reading/{reading_id}/questions", headers=auth)
        assert questions.status_code == 200 and questions.json() == []
        assert (await client.get("/api/v1/reading/missing/questions", headers=auth)).status_code == 404
        undisclosed = await client.get("/api/v1/video-studies/unknown", headers=auth)
        assert undisclosed.status_code == 501
        assert (await client.post("/api/v1/video-studies/unknown/notes",
                                  headers={**auth, **ORIGIN}, json={})).status_code == 501
        word = await client.get(f"/api/v1/vocabulary/{entry_id}", headers=auth)
        assert word.status_code == 200 and word.json()["term"] == "peace"
        by_word = await client.get("/api/v1/vocabulary/Peace", params={"cefr": "current"}, headers=auth)
        assert by_word.status_code == 200 and by_word.json()["id"] == entry_id
        assert (await client.get("/api/v1/vocabulary/peace", params={"cefr": "Z9"},
                                 headers=auth)).status_code == 422
        assert (await client.get(f"/api/v1/vocabulary/{private_id}", headers=auth)).status_code == 404
    finally:
        await client.aclose()
        await engine.dispose()


async def test_reading_questions_are_original_public_and_rooted_in_their_lesson():
    engine, factory, client, _token = await authed_studio()
    try:
        async with factory() as session:
            reading = Lesson(
                skill=Skill.READING, cefr_level=CEFRLevel.A2, stream_url="https://example.invalid/demo",
                source_name="Fluent AI original demo content", source_url="https://github.com/Ddcc0022/fluent-ai-cloud",
                license="CC0-1.0", usage_policy="original authored content", commercial_safe=True,
                title="A Quiet Morning (Original Demo)", id="e523e362-6ad5-4789-9980-afaab0e29637",
            )
            empty_reading = Lesson(
                skill=Skill.READING, cefr_level=CEFRLevel.B1, stream_url="https://example.invalid/empty",
                **catalog_kwargs("A reading without an authored quiz"),
            )
            private = Lesson(
                skill=Skill.READING, cefr_level=CEFRLevel.A2, stream_url="https://example.invalid/private",
                source_name="private", source_url="https://example.invalid/private", license="CC-BY-4.0",
                usage_policy="not part of the public catalog", license_tier=LicenseTier.VERIFY_COMMERCIAL,
                commercial_safe=False, title="Private reading",
            )
            session.add_all([reading, empty_reading, private])
            await session.flush()
            for ordinal, (identifier, prompt, choices, answer) in enumerate(QUESTIONS, 1):
                session.add(ReadingQuestion(
                    id=identifier, lesson_id=reading.id, ordinal=ordinal, prompt=prompt,
                    choices=[{"id": f"choice-{index}", "text": text,
                              "evidence_span_ids": ["s0-p0-w4"] if index == 0 else []}
                             for index, text in enumerate(choices)], answer=answer,
                    source_name="Fluent AI original comprehension questions",
                    source_url="https://github.com/Ddcc0022/fluent-ai-cloud", license="CC0-1.0",
                    usage_policy="Original authored; commercial use allowed; no external source text",
                    commercial_safe=True,
                ))
            session.add_all([
                ReadingQuestion(
                    id="not-public-question", lesson_id=reading.id, ordinal=9,
                    prompt="This exists but must not leak", choices=[{"id": "a", "text": "x", "evidence_span_ids": []}],
                    answer=0, source_name="test", source_url="https://example.invalid", license="private",
                    license_tier=LicenseTier.VERIFY_COMMERCIAL, commercial_safe=False,
                    usage_policy="private",
                ),
                ReadingQuestion(
                    id="invalid-public-question", lesson_id=reading.id, ordinal=10,
                    prompt="Bad answer", choices=[{"id": "a", "text": "x", "evidence_span_ids": []}],
                    answer=8, source_name="test", source_url="https://example.invalid", license="CC0-1.0",
                    commercial_safe=True, usage_policy="bounded response",
                ),
            ])
            await session.commit()
            target_id = reading.id
            empty_id = empty_reading.id
            private_id = private.id
        questions = await client.get(f"/api/v1/reading/{target_id}/questions")
        assert questions.status_code == 200
        body = questions.json()
        assert [item["id"] for item in body] == [row[0] for row in QUESTIONS]
        assert all(len(item["choices"]) == 3 and item["answer"] in range(3) for item in body)
        assert all("source_name" not in item and "license" not in item for item in body)
        # An independent public reading may legitimately have no questions yet.
        assert (await client.get(f"/api/v1/reading/{empty_id}/questions")).json() == []
        assert (await client.get(f"/api/v1/reading/{private_id}/questions")).status_code == 404
        assert (await client.get("/api/v1/reading/unknown/questions")).status_code == 404
    finally:
        await client.aclose()
        await engine.dispose()


async def test_authored_original_questions_join_only_their_reading_lesson():
    engine, factory, client, _token = await authed_studio()
    try:
        async with factory() as session:
            lessons = [
                Lesson(
                    id=lesson_id, skill=Skill.READING, cefr_level=CEFRLevel.A1,
                    stream_url="https://example.invalid/original",
                    **catalog_kwargs(f"Original reading {index}", source_name="Fluent AI Original Reading Series",
                                     license="CC0-1.0", usage_policy="original authored"),
                )
                for index, (lesson_id, *_question) in enumerate(ORIGINAL_QUESTIONS)
            ]
            session.add_all(lessons)
            await session.flush()
            session.add_all([
                ReadingQuestion(
                    id=identifier, lesson_id=lesson_id, ordinal=1, prompt=prompt,
                    choices=[{"id": f"choice-{index}", "text": text, "evidence_span_ids": []}
                             for index, text in enumerate(choices)], answer=answer,
                    source_name="Fluent AI original comprehension questions", source_url="https://github.com/Ddcc0022/fluent-ai-cloud",
                    license="CC0-1.0", usage_policy="original authored", commercial_safe=True,
                )
                for lesson_id, identifier, prompt, choices, answer in ORIGINAL_QUESTIONS
            ])
            await session.commit()
        for lesson_id, identifier, prompt, choices, answer in ORIGINAL_QUESTIONS:
            response = await client.get(f"/api/v1/reading/{lesson_id}/questions")
            assert response.status_code == 200
            rows = response.json()
            assert len(rows) == 1
            assert rows[0]["id"] == identifier and rows[0]["prompt"] == prompt
            assert [item["text"] for item in rows[0]["choices"]] == list(choices)
            assert rows[0]["answer"] == answer
    finally:
        await client.aclose()
        await engine.dispose()


async def test_srs_cards_are_owner_scoped_and_due_schedule_is_bounded():
    engine, factory, client, token = await authed_studio()
    try:
        async with factory() as session:
            entry = VocabEntry(lemma="whole", definition="complete", **{k: v for k, v in catalog_kwargs("whole").items() if k != "title"})
            session.add(entry)
            await session.commit()
            entry_id = entry.id
        auth = {"Authorization": f"Bearer {token}"}
        created = await client.post("/api/v1/vocabulary/cards", headers={**auth, **ORIGIN},
                                    json={"vocab_entry_id": entry_id})
        assert created.status_code == 200, created.text
        card = created.json()
        assert card["reviews"] == 0 and card["entry"]["meaning"] == "complete"
        cross_origin = await client.post(f"/api/v1/vocabulary/cards/{card['id']}/review",
                                         headers={**auth, "Origin": "https://evil.example"},
                                         json={"grade": 3})
        assert cross_origin.status_code == 403
        reviewed = await client.post(f"/api/v1/vocabulary/cards/{card['id']}/review",
                                     headers={**auth, **ORIGIN}, json={"grade": 1})
        assert reviewed.status_code == 200 and reviewed.json()["reviews"] == 1
        async with factory() as session:
            user = await session.scalar(select(User))
            assert user is not None
            card_row = await session.scalar(
                select(UserSrsCard).where(UserSrsCard.user_id == user.id)
            )
            assert card_row is not None
            card_row.next_review_at = datetime.now(UTC) - timedelta(days=1)
            await session.commit()
        limited = await client.get("/api/v1/vocabulary/cards", headers=auth, params={"limit": 1001})
        assert limited.status_code == 422
        due = await client.get("/api/v1/vocabulary/cards", headers=auth)
        assert due.status_code == 200 and len(due.json()["cards"]) == 1
        other_data = {**USER, "email": "second-privacy@example.com"}
        second = await client.post("/api/v1/auth/register", json=other_data, headers=ORIGIN)
        assert second.status_code == 201, second.text
        other_auth = {"Authorization": f"Bearer {second.json()['access_token']}"}
        assert (await client.get("/api/v1/vocabulary/cards", headers=other_auth)).json()["cards"] == []
        assert (await client.post(f"/api/v1/vocabulary/cards/{card['id']}/review",
                                  headers={**other_auth, **ORIGIN}, json={"grade": 2})).status_code == 404
        assert (await client.get("/api/v1/vocabulary/nonexistent", headers=auth)).status_code == 404
    finally:
        await client.aclose()
        await engine.dispose()


async def test_reading_list_returns_total_and_offset_pages():
    engine, factory, client, _token = await authed_studio()
    try:
        async with factory() as session:
            lessons = [
                Lesson(skill=Skill.READING, cefr_level=CEFRLevel.B1, stream_url=f"https://example.invalid/r{i}",
                       **catalog_kwargs(f"Reading {i}"))
                for i in range(5)
            ]
            session.add_all(lessons)
            await session.commit()
        first = await client.get("/api/v1/reading?limit=2&offset=0")
        assert first.status_code == 200
        body = first.json()
        assert body["total"] == 5 and body["limit"] == 2 and body["offset"] == 0
        assert len(body["items"]) == 2
        second = await client.get("/api/v1/reading?limit=2&offset=2")
        assert second.status_code == 200
        assert len(second.json()["items"]) == 2
        ids = {item["id"] for item in body["items"]} & {item["id"] for item in second.json()["items"]}
        assert ids == set()
        bad = await client.get("/api/v1/reading?offset=-1")
        assert bad.status_code == 422
    finally:
        await client.aclose()
        await engine.dispose()
