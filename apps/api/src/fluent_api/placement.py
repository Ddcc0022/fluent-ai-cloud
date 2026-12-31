from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from fluent_api.enums import CEFRLevel
from fluent_api.models import LearningAttempt, User
from fluent_api.placement_bank import QUESTIONS

QUESTION_IDS = {question.id for question in QUESTIONS}


async def active_placement(session: AsyncSession, user_id: str) -> LearningAttempt:
    row = await session.scalar(
        select(LearningAttempt).where(
            LearningAttempt.user_id == user_id,
            LearningAttempt.kind == "placement",
            LearningAttempt.status == "active",
        )
    )
    if row:
        return row
    row = LearningAttempt(
        id=str(uuid4()), user_id=user_id, kind="placement", status="active",
        scoring_data={"answers": {}},
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def save_placement_answer(
    session: AsyncSession, user_id: str, question_id: str, choice: int, *, submit: bool
) -> tuple[int, CEFRLevel] | None:
    if question_id not in QUESTION_IDS:
        raise HTTPException(status_code=422, detail="Unknown question")
    attempt = await active_placement(session, user_id)
    if attempt.status != "active":
        raise HTTPException(status_code=409, detail="Placement already submitted")
    # SQLAlchemy JSON mutations are copied here so the ORM tracks the replacement.
    answers = dict((attempt.scoring_data or {}).get("answers", {}))
    if not isinstance(answers, dict):
        answers = {}
    answers[question_id] = choice
    attempt.scoring_data = {"answers": answers}
    if not submit:
        await session.commit()
        return None
    correct = sum(
        1 for question in QUESTIONS if answers.get(question.id) == question.answer
    )
    # Each correct answer unlocks its level; a lower score remains within A1.
    level = CEFRLevel.A1
    for question in QUESTIONS:
        if answers.get(question.id) == question.answer:
            level = question.level
    attempt.status = "submitted"
    attempt.submitted_at = datetime.now(UTC)
    attempt.scoring_data = {"answers": answers, "correct": correct}
    user = await session.get(User, user_id)
    if user is not None:
        user.cefr_level = level
    await session.commit()
    return correct, level
