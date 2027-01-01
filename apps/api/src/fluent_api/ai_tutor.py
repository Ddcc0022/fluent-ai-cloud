"""Deterministic, grounded AI-tutor logic that runs inside the core API.

Every value returned here is reproducible from the learner text and the
commercial-safe catalog: it is *not* a large-language-model output. When a
self-hosted LLM is wired in later it replaces the `reply_*` helpers while the
grounding contract (evidence spans, source handles, no invented scores) stays
the same. Nothing in this module calls a paid provider or stores learner text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from fluent_api.enums import CEFRLevel
from fluent_api.models import Lesson, LessonSegment, VocabEntry

Word = tuple[str, str]  # (lowercase token, surface token)
_TOKEN = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)*")

FRONT_VOWELS = "aeiou"

# Beginner phonetic contrasts that Vietnamese learners most often swap.
MINIMAL_PAIRS: tuple[tuple[str, str], ...] = (
    ("ship", "sheep"), ("sit", "seat"), ("live", "leave"), ("bit", "beat"),
    ("pull", "pool"), ("full", "fool"), ("cut", "cart"), ("hat", "heart"),
    ("pen", "pan"), ("man", "men"), ("thin", "tin"), ("they", "day"),
    ("light", "right"), ("rice", "lice"), ("west", "vest"), ("cheap", "jeep"),
)


@dataclass(frozen=True)
class Token:
    surface: str
    lower: str
    start: int
    end: int
    kind: Literal["word", "number", "punct"]


def tokenize(text: str) -> list[Token]:
    """Split text into typed tokens with character offsets into the source."""
    tokens: list[Token] = []
    position = 0
    for match in re.finditer(r"[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)*|\s+|[^\w\s]", text):
        chunk = match.group(0)
        if chunk.isspace():
            continue
        start, end = match.start(), match.end()
        if chunk[0].isalnum():
            kind = "number" if chunk.isdigit() else "word"
        else:
            kind = "punct"
        start = max(start, position)  # defensive: never emit a backwards span
        position = end
        tokens.append(Token(chunk, chunk.lower().replace("’", "'"), start, end, kind))  # type: ignore[arg-type]
    return tokens


def words(text: str) -> list[Token]:
    return [token for token in tokenize(text) if token.kind != "punct"]


def _stem(token: str) -> str:
    for suffix in ("ing", "ed", "es", "s", "ly", "'s"):
        if len(token) > len(suffix) + 2 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def _levenshtein(left: str, right: str) -> int:
    if left == right:
        return 0
    if not left or not right:
        return max(len(left), len(right))
    previous = list(range(len(right) + 1))
    for i, char_left in enumerate(left, 1):
        current = [i]
        for j, char_right in enumerate(right, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (char_left != char_right)))
        previous = current
    return previous[-1]


def _syllables(token: str) -> int:
    groups = re.findall(r"[aeiouy]+", token)
    count = len(groups)
    if count > 1 and token.endswith("e") and not token.endswith(("le", "ee")):
        count -= 1
    return max(1, count)


@dataclass(frozen=True)
class Span:
    kind: str  # "word" | "sentence"
    text: str
    start: int
    end: int
    detail: dict[str, object] = field(default_factory=dict)


def reading_suggestions(level: CEFRLevel | None, text: str) -> list[Span]:
    """A bounded, transparent readability aid: long sentences + rare words."""
    limit = {"A1": 10, "A2": 14, "B1": 18, "B2": 22, "C1": 26, "C2": 30}.get(level.value if level else "B1", 18)
    found: list[Span] = []
    for match in re.finditer(r"[^.!?]+[.!?]?", text):
        sentence = match.group(0).strip()
        if not sentence:
            continue
        count = len(words(sentence))
        if count > limit:
            start = match.start() + (len(match.group(0)) - len(match.group(0).lstrip()))
            found.append(Span("sentence", sentence[:400], start, start + len(sentence),
                              {"words": count, "limit": limit}))
        if len(found) >= 6:
            break
    seen: set[str] = set()
    for token in words(text):
        if len(token.lower) >= 9 and _syllables(token.lower) >= 3 and token.lower not in seen:
            seen.add(token.lower)
            found.append(Span("word", token.surface, token.start, token.end,
                              {"syllables": _syllables(token.lower)}))
        if len(seen) >= 8:
            break
    return found[:12]


@dataclass(frozen=True)
class GrammarMatch:
    start: int
    end: int
    rule: str
    message_vi: str
    replacements: tuple[str, ...]
    evidence: str


_A_AN = re.compile(r"\b(a|an|A|An)\s+([A-Za-z]+)\b")
_DOUBLE_SPACE = re.compile(r"  +")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.;:!?])")
_LOWER_I = re.compile(r"(?<![A-Za-z])i(?![A-Za-z])")
_THIRD_PERSON = re.compile(r"\b(he|she|it|He|She|It)\s+(do|have|go|like|want|need|know|say|make|take)\b")
_IRREGULAR_PAST = {"do": "does", "have": "has", "go": "goes", "like": "likes", "want": "wants",
                   "need": "needs", "know": "knows", "say": "says", "make": "makes", "take": "takes"}


def grammar_matches(text: str) -> list[GrammarMatch]:
    """Explainable, high-precision rule checks — never a fabricated grammar score."""
    found: list[GrammarMatch] = []
    for match in _A_AN.finditer(text):
        article, noun = match.group(1), match.group(2)
        wrong = (article.lower() == "a" and noun[0].lower() in FRONT_VOWELS and not noun.lower().startswith(("uni", "use", "one", "euro"))) or (
            article.lower() == "an" and noun[0].lower() not in FRONT_VOWELS and noun[0].isalpha())
        if wrong:
            fixed = ("an" if article.lower() == "a" else "a") + (" " + noun)
            found.append(GrammarMatch(match.start(), match.end(), "a_vs_an",
                "Dùng \"an\" trước nguyên âm, \"a\" trước phụ âm.", (fixed,), match.group(0)))
    for match in _THIRD_PERSON.finditer(text):
        subject, verb = match.group(1), match.group(2)
        if verb == "have":
            fixed = "has"
        elif verb == "do":
            fixed = "does"
        elif verb == "go":
            fixed = "goes"
        else:
            fixed = verb + "s"
        found.append(GrammarMatch(match.start(), match.end(), "third_person_s",
            "Ngôi thứ ba số ít (he/she/it) cần động từ thêm -s/-es.", (f"{subject} {fixed}",), match.group(0)))
    for match in _LOWER_I.finditer(text):
        found.append(GrammarMatch(match.start(), match.end(), "capital_i",
            "Đại từ \"I\" luôn viết hoa.", ("I",), match.group(0)))
    for match in _DOUBLE_SPACE.finditer(text):
        found.append(GrammarMatch(match.start(), match.end(), "double_space",
            "Chỉ dùng một dấu cách giữa các từ.", (" ",), match.group(0)))
    for match in _SPACE_BEFORE_PUNCT.finditer(text):
        found.append(GrammarMatch(match.start(), match.end(), "space_before_punctuation",
            "Không đặt dấu cách trước dấu câu.", (match.group(1),), match.group(0)))
    found.sort(key=lambda item: (item.start, item.end))
    return found[:40]


def phoneme_feedback(target: str, heard: str) -> list[dict[str, str]]:
    """Compare the learner's hearing of a word with the reference, phoneme-aware."""
    notes: list[dict[str, str]] = []
    if target == heard:
        return notes
    if _stem(target) != _stem(heard) and _stem(target) == _stem(_stem(heard)) or _stem(heard) == _stem(target):
        notes.append({"type": "ending", "message_vi": "Chú ý âm cuối / -s, -ed, -ing bị nuốt."})
    pairs = [("s", "z"), ("t", "d"), ("th", "t"), ("th", "d"), ("v", "w"), ("l", "n"), ("r", "l"), ("ʃ", "s")]
    for left, right in pairs:
        if (left in target and right in heard) or (right in target and left in heard):
            notes.append({"type": "phoneme", "message_vi": f"Phân biệt âm /{left}/ và /{right}/."})
    if _levenshtein(target, heard) > 0:
        notes.append({"type": "spelling", "message_vi": "Từ nghe được khác với bản gốc — nghe lại chậm hơn."})
    return notes[:4]


def dialogue_turn(turn: int, level: str, topic: str, goal: str) -> tuple[str, str]:
    """Scripted Socratic prompt as a transparent fallback when no LLM is bound."""
    lvl = level if level in {"A1", "A2", "B1", "B2", "C1", "C2"} else "B1"
    scaffold = {
        "A1": "Use one short sentence with \"I am ...\".",
        "A2": "Use \"I like ... because ...\".",
        "B1": "Give one reason and one example.",
        "B2": "Compare two ideas and say which you prefer.",
        "C1": "Argue both sides, then state your position.",
        "C2": "Use a concessive structure (\"while ... , ...\").",
    }[lvl]
    opener = f"You are practising: {topic or 'daily English'}. The goal is: {goal or 'conversational fluency'}."
    ask = [
        "In one sentence, what did you do yesterday?",
        "Why did that matter to you?",
        "Now tell it again, but mention a detail you left out.",
    ][turn % 3]
    reply = f"{opener} {ask} {scaffold}"
    return reply[:500], "scripted:socratic-v1"


@dataclass(frozen=True)
class GroundedHit:
    kind: Literal["lesson", "vocabulary"]
    id: str
    title: str
    level: str | None
    score: float
    snippet: str
    source_name: str


async def search_catalog(session: AsyncSession, query: str, *, limit: int = 5) -> list[GroundedHit]:
    """Keyword-grounded search over the commercial-safe public catalog only."""
    terms = [token.lower for token in words(query)][:8]
    if not terms:
        return []
    hits: list[GroundedHit] = []
    vocab_conditions = [VocabEntry.lemma.ilike(f"%{term}%") for term in terms]
    vocab_rows = (await session.scalars(
        select(VocabEntry).where(*VocabEntry.public_catalog_clause(), or_(*vocab_conditions))
        .order_by(VocabEntry.frequency_rank.is_(None), VocabEntry.frequency_rank).limit(limit)
    )).all()
    for entry in vocab_rows:
        score = sum(1 for term in terms if term in entry.lemma.lower()) / len(terms)
        hits.append(GroundedHit("vocabulary", entry.id, entry.lemma,
            entry.cefr_level.value if entry.cefr_level else None, round(score, 3),
            (entry.definition or "")[:200], entry.source_name))
    lesson_conditions = [Lesson.title.ilike(f"%{term}%") for term in terms]
    lesson_rows = (await session.scalars(
        select(Lesson).where(*Lesson.public_catalog_clause(), or_(*lesson_conditions)).limit(limit)
    )).all()
    for lesson in lesson_rows:
        score = sum(1 for term in terms if term in lesson.title.lower()) / len(terms)
        hits.append(GroundedHit("lesson", lesson.id, lesson.title, lesson.cefr_level.value,
                                round(score, 3), lesson.title[:200], lesson.source_name))
    hits.sort(key=lambda item: (-item.score, item.kind, item.id))
    return hits[:limit]


async def segment_span(session: AsyncSession, lesson_id: str, segment_id: str) -> tuple[Lesson, LessonSegment] | None:
    lesson = await session.scalar(select(Lesson).where(Lesson.id == lesson_id, *Lesson.public_catalog_clause()))
    if lesson is None:
        return None
    segment = await session.scalar(select(LessonSegment).where(
        LessonSegment.id == segment_id, LessonSegment.lesson_id == lesson.id))
    return (lesson, segment) if segment is not None else None


def now_iso() -> str:
    return datetime.now(UTC).isoformat()

