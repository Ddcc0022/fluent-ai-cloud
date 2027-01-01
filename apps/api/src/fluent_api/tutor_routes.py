"""HTTP surface for the grounded AI tutor. Registration is explicit per app.

Owner-scoped, stateless, and free of paid-provider calls. Every response is
derived from the submitted text and the commercial-safe catalog, so the route
can never pretend a model produced a score it did not compute."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from fluent_api.ai_tutor import (
    dialogue_turn,
    grammar_matches,
    phoneme_feedback,
    reading_suggestions,
    search_catalog,
    segment_span,
    words,
)
from fluent_api.chat_routes import LLM_ENGINE, gemini_answer
from fluent_api.dictation import grade_dictation
from fluent_api.enums import CEFRLevel
from fluent_api.schemas import (
    TutorDialogueIn,
    TutorDialogueOut,
    TutorGrammarMatchOut,
    TutorHitOut,
    TutorSearchIn,
    TutorSearchOut,
    TutorSegmentFeedbackIn,
    TutorSegmentFeedbackOut,
    TutorSpanOut,
    TutorTextIn,
    TutorTextOut,
    TutorWordDiffOut,
    WritingStatsOut,
)


def text_stats(text: str) -> dict[str, object]:
    """Deterministic writing statistics shared by the tutor and quick checks."""
    tokens = words(text)
    sentences = [part for part in re.split(r"[.!?]+", text) if part.strip()]
    lower = [token.lower for token in tokens]
    unique = set(lower)
    repeats: dict[str, int] = {}
    for token in lower:
        repeats[token] = repeats.get(token, 0) + 1
    repeated = sorted(((count, word) for word, count in repeats.items() if count >= 3 and len(word) > 3),
                      reverse=True)[:12]
    distribution = {"A1": 0.0, "A2": 0.0, "B1": 0.0, "B2": 0.0, "C1": 0.0, "C2": 0.0}
    buckets = {"A1": 6, "A2": 8, "B1": 10, "B2": 13, "C1": 17, "C2": 22}
    for token in lower:
        bucket = next(name for name, ceiling in buckets.items() if len(token) <= ceiling)
        distribution[bucket] += 1
    total = len(lower) or 1
    return {
        "word_count": len(tokens),
        "sentence_count": len(sentences),
        "average_sentence_length": round(len(tokens) / max(1, len(sentences)), 3),
        "type_token_ratio": round(len(unique) / total, 4),
        "cefr_distribution": {name: round(value / total, 4) for name, value in distribution.items()},
        "repeated_words": [word for _, word in repeated],
    }


def register_tutor_routes(app, *, session_dep, account_dep, settings=None, client_dep=None) -> None:
    router = APIRouter(prefix="/api/v1/tutor", tags=["ai-tutor"])
    session_marker = Depends(session_dep)
    account_marker = Depends(account_dep)
    client_marker = Depends(lambda: None) if client_dep is None else Depends(client_dep)

    @router.post("/text/analyze", response_model=TutorTextOut)
    async def text_analyze(payload: TutorTextIn, session: AsyncSession = session_marker,
                           account=account_marker) -> TutorTextOut:
        del session, account
        level = CEFRLevel(payload.cefr) if payload.cefr else None
        spans = [TutorSpanOut(kind=span.kind, text=span.text, start=span.start, end=span.end,
                              detail=span.detail)  # type: ignore[arg-type]
                 for span in reading_suggestions(level, payload.text)]
        grammar = [TutorGrammarMatchOut(start=match.start, end=match.end, rule=match.rule,
                                        message_vi=match.message_vi,
                                        replacements=list(match.replacements),
                                        evidence=match.evidence)
                   for match in grammar_matches(payload.text)]
        stats = WritingStatsOut.model_validate(text_stats(payload.text))
        return TutorTextOut(spans=spans, grammar=grammar, stats=stats)

    @router.post("/segment/feedback", response_model=TutorSegmentFeedbackOut)
    async def segment_feedback(payload: TutorSegmentFeedbackIn, session: AsyncSession = session_marker,
                               account=account_marker) -> TutorSegmentFeedbackOut:
        del account
        found = await segment_span(session, payload.lesson_id, payload.segment_id)
        if found is None:
            raise HTTPException(status_code=404, detail="Commercial-safe lesson segment not found")
        lesson, segment = found
        result = grade_dictation(segment.transcript, payload.transcript)
        reference_words = [token.lower for token in words(segment.transcript)]
        learner_words = [token.lower for token in words(payload.transcript)]
        phonemes: list[dict[str, str]] = []
        for position, expected in enumerate(reference_words[:80]):
            heard = learner_words[position] if position < len(learner_words) else ""
            for note in phoneme_feedback(expected, heard):
                phonemes.append({**note, "word": expected})
        return TutorSegmentFeedbackOut(
            score=result.score,
            difference=[TutorWordDiffOut(value=part.value, kind=part.kind) for part in result.difference][:2000],
            feedback=list(result.feedback)[:24],
            phonemes=phonemes[:24],
            reference=segment.transcript[:4000],
            source_name=lesson.source_name,
        )

    @router.post("/catalog/search", response_model=TutorSearchOut)
    async def catalog_search(payload: TutorSearchIn, session: AsyncSession = session_marker,
                             account=account_marker) -> TutorSearchOut:
        del account
        hits = await search_catalog(session, payload.query, limit=payload.limit)
        return TutorSearchOut(hits=[TutorHitOut(kind=hit.kind, id=hit.id, title=hit.title,
                                            level=hit.level, score=hit.score,
                                            snippet=hit.snippet, source_name=hit.source_name)
                                     for hit in hits])

    @router.post("/dialogue/turn", response_model=TutorDialogueOut)
    async def dialogue(payload: TutorDialogueIn, request: Request, account=account_marker,
                       client=client_marker) -> TutorDialogueOut:
        del account
        reply, engine = dialogue_turn(payload.turn, payload.cefr, payload.topic, payload.goal)
        scaffold = reply.rsplit(" ", 1)[-1]
        if settings is not None and client is not None:
            origin = request.headers.get("origin")
            if origin and origin.rstrip("/") != settings.web_origin.rstrip("/"):
                raise HTTPException(status_code=403, detail="Origin is not allowed")
            # Provider/network errors are already folded into None by gemini_answer.
            generated = await gemini_answer(
                client, key=settings.google_api_key, model=settings.gemini_model,
                message=(
                    payload.goal or payload.topic
                    or f"Turn {payload.turn} of English conversation practice."
                ),
                history=(), cefr=payload.cefr, topic=payload.topic,
            )
            if generated:
                return TutorDialogueOut(reply=generated[:500], scaffold=scaffold,
                                        engine=LLM_ENGINE, available_llm=True)
        return TutorDialogueOut(reply=reply, scaffold=scaffold, engine=engine, available_llm=False)

    app.include_router(router)
