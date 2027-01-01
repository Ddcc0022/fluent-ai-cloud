"""Prompt 4 read-only studio APIs and owner-scoped SRS writes.

Only public, commercial-safe catalog queries live here. No research schema exists
on this router, and no audio or word data is fetched or cached by the server.
"""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from fluent_api.auth import require_same_origin
from fluent_api.config import get_settings
from fluent_api.dictation import grade_dictation
from fluent_api.enums import CEFRLevel
from fluent_api.models import Lesson, LessonSegment, ReadingQuestion, User, UserSrsCard, VocabEntry
from fluent_api.schemas import (
    DictationGradeIn,
    DictationGradeOut,
    VocabularyCardCreateIn,
    VocabularyReviewIn,
)


def _question_is_valid(row: ReadingQuestion) -> bool:
    """Never expose a question outside the browser's bounded response contract."""
    try:
        choices = row.choices
        if not isinstance(choices, list) or not 2 <= len(choices) <= 8:
            return False
        if not isinstance(row.answer, int) or not 0 <= row.answer < len(choices):
            return False
        if not 1 <= row.ordinal <= 20 or not 1 <= len(row.prompt) <= 400:
            return False
        for choice in choices:
            if not isinstance(choice, dict):
                return False
            if not isinstance(choice.get("id"), str) or not 1 <= len(choice["id"]) <= 120:
                return False
            if not isinstance(choice.get("text"), str) or not 1 <= len(choice["text"]) <= 400:
                return False
            evidence = choice.get("evidence_span_ids")
            if not isinstance(evidence, list) or len(evidence) > 8 or not all(
                isinstance(span, str) and len(span) <= 120 for span in evidence
            ):
                return False
        return True
    except (AttributeError, TypeError):
        return False


def _question_out(row: ReadingQuestion) -> dict[str, object]:
    return {
        "id": row.id, "prompt": row.prompt, "answer": row.answer,
        "choices": [
            {"id": item["id"], "text": item["text"], "evidence_span_ids": item["evidence_span_ids"]}
            for item in row.choices
        ],
    }


def _card_out(card: UserSrsCard, entry: VocabEntry) -> dict[str, object]:
    now = datetime.now(UTC)
    due_at = card.next_review_at.replace(tzinfo=UTC) if card.next_review_at.tzinfo is None else card.next_review_at
    return {
        "id": card.id,
        "due": due_at <= now,
        "reviews": card.repetitions,
        "entry": {
            "id": entry.id, "term": entry.lemma, "phonetic": entry.ipa or "",
            "meaning": entry.definition, "examples": [], "synonyms": [],
            "audio_url": entry.audio_url if entry.audio_url and entry.audio_url.startswith(("http://", "https://")) else None,
        },
    }


def register_studio_routes(app, *, session_dep, account_dep, capacity_dep) -> None:
    router = APIRouter(prefix="/api/v1", tags=["studios"])
    # Build the dependency markers per build_app call so test apps do not reuse
    # the module-level app dependency cache.
    session_marker = Depends(session_dep)
    account_marker = Depends(account_dep)


    async def safe_lesson(session: AsyncSession, lesson_id: str, skill: str | None = None) -> Lesson:
        lesson = await session.scalar(
            select(Lesson).where(
                Lesson.id == lesson_id, *Lesson.public_catalog_clause(),
                *([Lesson.skill == skill] if skill is not None else []),
            )
        )
        if lesson is None:
            raise HTTPException(status_code=404, detail="Commercial-safe lesson not found")
        return lesson

    async def segments_for(session: AsyncSession, lesson_id: str) -> list[LessonSegment]:
        return list((await session.scalars(
            select(LessonSegment).where(LessonSegment.lesson_id == lesson_id)
            .order_by(LessonSegment.start_ms, LessonSegment.end_ms).limit(350)
        )).all())

    @router.get("/lessons")
    async def lesson_list(session: AsyncSession = session_marker, skill: str = Query(default="listening", pattern=r"^[a-z]{1,16}$"),
                          cefr: CEFRLevel | None = None, commercial_safe: bool = True,
                          limit: int = Query(default=50, ge=1, le=100)) -> dict[str, object]:
        if not commercial_safe:
            raise HTTPException(status_code=403, detail="Research-only catalog is not exposed")
        statement = select(Lesson).where(
            *Lesson.public_catalog_clause(), Lesson.skill == skill,
        )
        if cefr is not None:
            statement = statement.where(Lesson.cefr_level == cefr)
        rows = (await session.scalars(statement.order_by(Lesson.created_at.desc(), Lesson.id).limit(limit))).all()
        return {"items": [{
            "id": row.id, "title": row.title, "level": row.cefr_level.value,
            "audio_url": row.stream_url,
        } for row in rows if row.stream_url.startswith(("https://", "http://"))]}

    @router.get("/lessons/{lesson_id}")
    async def listening_lesson(lesson_id: str, session: AsyncSession = session_marker) -> dict[str, object]:
        lesson = await safe_lesson(session, lesson_id, "listening")
        segments = await segments_for(session, lesson.id)
        if not lesson.stream_url.startswith(("https://", "http://")) or not segments:
            raise HTTPException(status_code=404, detail="Playable lesson not found")
        return {
            "id": lesson.id, "title": lesson.title, "level": lesson.cefr_level.value,
            "audio_url": lesson.stream_url, "source_name": lesson.source_name,
            "segments": [{
                "id": row.id, "start_ms": row.start_ms, "end_ms": row.end_ms,
                "transcript": row.transcript,
            } for row in segments],
        }

    @router.post("/dictation/grade", response_model=DictationGradeOut)
    async def dictation_grade(payload: DictationGradeIn, session: AsyncSession = session_marker,
                              account: User = account_marker) -> DictationGradeOut:
        # Authenticated owner is required; this prevents unauthenticated CPU/JSON abuse.
        lesson = await safe_lesson(session, payload.lesson_id, "listening")
        segment = await session.scalar(
            select(LessonSegment).where(
                LessonSegment.id == payload.segment_id, LessonSegment.lesson_id == lesson.id,
            )
        )
        if segment is None:
            raise HTTPException(status_code=404, detail="Lesson segment not found")
        result = grade_dictation(segment.transcript, payload.text)
        return DictationGradeOut(
            score=result.score,
            difference=[{"value": part.value, "kind": part.kind} for part in result.difference],
            feedback=result.feedback,
        )

    @router.get("/reading")
    async def reading_list(
        session: AsyncSession = session_marker, topic: str = Query(default="", max_length=120),
        cefr: CEFRLevel | None = None, commercial_safe: bool = True,
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=100_000),
    ) -> dict[str, object]:
        if not commercial_safe:
            raise HTTPException(status_code=403, detail="Research-only catalog is not exposed")
        statement = select(Lesson).where(
            *Lesson.public_catalog_clause(), Lesson.skill == "reading",
        )
        if cefr is not None:
            statement = statement.where(Lesson.cefr_level == cefr)
        if topic.strip():
            escaped = topic.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            statement = statement.where(Lesson.title.ilike(f"%{escaped}%", escape="\\"))
        from sqlalchemy import func as _func
        total = await session.scalar(select(_func.count()).select_from(statement.subquery()))
        rows = (await session.scalars(statement.order_by(Lesson.created_at.desc(), Lesson.id).offset(offset).limit(limit))).all()
        return {"items": [{
            "id": row.id, "title": row.title, "topic": row.title[:120],
            "level": row.cefr_level.value,
        } for row in rows], "total": int(total or 0), "limit": limit, "offset": offset}

    @router.get("/reading/{lesson_id}/questions")
    async def reading_questions(lesson_id: str, session: AsyncSession = session_marker) -> list[dict[str, object]]:
        lesson = await safe_lesson(session, lesson_id, "reading")
        rows = (await session.scalars(select(ReadingQuestion).where(
            ReadingQuestion.lesson_id == lesson.id, *ReadingQuestion.public_catalog_clause(),
        ).order_by(ReadingQuestion.ordinal, ReadingQuestion.id).limit(20))).all()
        return [_question_out(row) for row in rows if _question_is_valid(row)]

    @router.get("/reading/{lesson_id}")
    async def reading_text(lesson_id: str, session: AsyncSession = session_marker) -> dict[str, object]:
        lesson = await safe_lesson(session, lesson_id, "reading")
        segments = await segments_for(session, lesson.id)
        if not segments:
            raise HTTPException(status_code=404, detail="Reading text not found")
        sections = []
        for segment_index, segment in enumerate(segments):
            paragraphs = []
            span_index = 0
            for paragraph in segment.transcript.split("\n"):
                if not paragraph.strip():
                    continue
                words = paragraph.split()
                if not words:
                    continue
                spans = [{"id": f"s{segment_index}-p{len(paragraphs)}-w{span_index + n}", "text": word[:120]}
                         for n, word in enumerate(words[:500])]
                paragraphs.append(spans)
            if paragraphs:
                sections.append({"paragraphs": paragraphs[:80]})
        return {"id": lesson.id, "title": lesson.title, "level": lesson.cefr_level.value,
                "topic": lesson.title[:120], "sections": sections[:12],
                "known_vocab_percent": None}

    @router.get("/vocabulary/cards")
    async def vocabulary_cards(
        session: AsyncSession = session_marker, account: User = account_marker, due: bool = True,
        limit: int = Query(default=100, ge=1, le=1000),
    ) -> dict[str, object]:
        statement = select(UserSrsCard, VocabEntry).join(
            VocabEntry, UserSrsCard.vocab_entry_id == VocabEntry.id, isouter=True,
        ).where(UserSrsCard.user_id == account.id, VocabEntry.license_tier == "commercial_safe",
                VocabEntry.commercial_safe.is_(True))
        if due:
            statement = statement.where(UserSrsCard.next_review_at <= datetime.now(UTC))
        rows = (await session.execute(statement.order_by(UserSrsCard.next_review_at).limit(limit))).all()
        return {"cards": [_card_out(card, entry) for card, entry in rows]}

    @router.get("/vocabulary/{vocab_id}")
    async def vocabulary_entry(vocab_id: str, cefr: str = Query(default="current", max_length=16),
                               session: AsyncSession = session_marker) -> dict[str, object]:
        if cefr not in {"current", "A1", "A2", "B1", "B2", "C1", "C2"}:
            raise HTTPException(status_code=422, detail="Invalid CEFR filter")
        term = vocab_id.strip().lower()
        if not term or len(term) > 120:
            raise HTTPException(status_code=422, detail="Invalid vocabulary identifier")
        from uuid import UUID
        try:
            normalized_uuid = str(UUID(vocab_id))
        except ValueError:
            normalized_uuid = None
        id_condition = (VocabEntry.id == normalized_uuid) if normalized_uuid else None
        lookup_condition = (id_condition | (VocabEntry.lemma == term)) if id_condition is not None else (VocabEntry.lemma == term)
        entry = await session.scalar(select(VocabEntry).where(
            lookup_condition,
            VocabEntry.license_tier == "commercial_safe", VocabEntry.commercial_safe.is_(True),
        ).order_by(VocabEntry.frequency_rank.is_(None), VocabEntry.frequency_rank))
        if entry is None:
            raise HTTPException(status_code=404, detail="Commercial-safe vocabulary entry not found")
        audio = entry.audio_url if entry.audio_url and entry.audio_url.startswith(("http://", "https://")) else None
        return {
            "id": entry.id, "term": entry.lemma, "phonetic": entry.ipa or "",
            "meaning": entry.definition, "examples": [], "synonyms": [], "audio_url": audio,
        }

    @router.post("/vocabulary/cards")
    async def vocabulary_card_create(
        payload: VocabularyCardCreateIn, request: Request, session: AsyncSession = session_marker,
        account: User = account_marker,
    ) -> dict[str, object]:
        require_same_origin(request, get_settings())
        await capacity_dep(session)
        entry = await session.scalar(select(VocabEntry).where(
            VocabEntry.id == payload.vocab_entry_id, VocabEntry.license_tier == "commercial_safe", VocabEntry.commercial_safe.is_(True),
        ))
        if entry is None:
            raise HTTPException(status_code=404, detail="Commercial-safe vocabulary entry not found")
        card = await session.scalar(select(UserSrsCard).where(
            UserSrsCard.user_id == account.id, UserSrsCard.vocab_entry_id == entry.id,
        ))
        if card is None:
            card = UserSrsCard(user_id=account.id, vocab_entry_id=entry.id)
            session.add(card)
            await session.commit()
            await session.refresh(card)
        return _card_out(card, entry)

    @router.post("/vocabulary/cards/{card_id}/review")
    async def vocabulary_card_review(
        card_id: str, payload: VocabularyReviewIn, request: Request, session: AsyncSession = session_marker,
        account: User = account_marker,
    ) -> dict[str, object]:
        require_same_origin(request, get_settings())
        await capacity_dep(session)
        row = (await session.execute(
            select(UserSrsCard, VocabEntry).join(
                VocabEntry, UserSrsCard.vocab_entry_id == VocabEntry.id, isouter=True,
            ).where(
                UserSrsCard.id == card_id, UserSrsCard.user_id == account.id,
                VocabEntry.license_tier == "commercial_safe", VocabEntry.commercial_safe.is_(True),
            )
        )).one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="Owner vocabulary card not found")
        card, entry = row
        card.repetitions += 1
        card.interval_days = max(0, card.interval_days)
        if payload.grade == 1:
            card.ease_factor = max(1.3, card.ease_factor - 0.20)
            card.interval_days = 0
            card.next_review_at = datetime.now(UTC) + timedelta(minutes=10)
        else:
            multiplier = 1 if payload.grade == 2 else 1.5
            card.ease_factor = max(1.3, card.ease_factor + (0.1 if payload.grade == 3 else 0))
            card.interval_days = max(1, round(max(1, card.interval_days) * card.ease_factor * multiplier))
            card.next_review_at = datetime.now(UTC) + timedelta(days=card.interval_days)
        await session.commit()
        await session.refresh(card)
        return _card_out(card, entry)

    # Explicit unavailable contract for the future Prompt 4 video-study source.
    # No YouTube ID or notes are invented; official IFrame playback and persisted
    # notes require a lawful source route. The frontend presents 501 as unavailable.
    app.add_api_route(
        "/api/v1/video-studies/{video_id}",
        lambda: {"error": {"code": "not_implemented",
                            "message": "Video study source is not configured"}},
        methods=["GET"], status_code=501,
    )
    app.add_api_route(
        "/api/v1/video-studies/{video_id}/notes",
        lambda: {"error": {"code": "not_implemented",
                            "message": "Video study source is not configured"}},
        methods=["POST"], status_code=501,
    )

    app.include_router(router)
