"""Pure, bounded dictation grading; domain rules do not touch a database or network."""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

WORD_RE = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)*", re.IGNORECASE)
VOWELS = re.compile(r"[aeiouy]+")
# Small homophone set is a pronunciation fallback, not a claim of a full CMU corpus.
# The override below is deliberately short and reviewable; real lexicon ingestion is a pipeline task.
LEXICAL_PRONUNCIATION = {
    "their": ("DH", "EH", "R"), "there": ("DH", "EH", "R"), "they're": ("DH", "EH", "R"),
    "peace": ("P", "IY", "S"), "piece": ("P", "IY", "S"),
    "right": ("R", "AY", "T"), "write": ("R", "AY", "T"),
    "hear": ("HH", "IH", "R"), "here": ("HH", "IH", "R"),
    "course": ("K", "AO", "R", "S"), "coarse": ("K", "AO", "R", "S"),
    "to": ("T", "UW"), "too": ("T", "UW"), "two": ("T", "UW"),
    "no": ("N", "OW"), "know": ("N", "OW"),
    "whole": ("HH", "OW", "L"), "hole": ("HH", "OW", "L"),
    "see": ("S", "IY"), "sea": ("S", "IY"),
    "would": ("W", "UH", "D"), "wood": ("W", "UH", "D"),
    "one": ("W", "AH", "N"), "won": ("W", "AH", "N"),
    "aloud": ("AH", "L", "AW", "D"), "allowed": ("AH", "L", "AW", "D"),
}
LONG_VOWELS = ("IY", "EY", "AA", "AO", "OW", "UW", "AY", "AW", "OY")
SHORT_VOWELS = ("IH", "EH", "AE", "AH", "UH")


def words(value: str) -> list[str]:
    """Canonical tokens; punctuation, case, and repeated whitespace do not grade as differences."""
    return WORD_RE.findall(value.lower().replace("’", "'"))


def _phonetic_approximation(term: str) -> tuple[str, ...]:
    """Small language-neutral fallback for tests and unknown words, never a CMUdict substitute."""
    def phonetic_endings(value: str) -> tuple[str, ...]:
        if value.endswith("ed") and len(value) > 3:
            return ("D", value[-3])
        if value.endswith("s") and len(value) > 2:
            return ("S", value[-2])
        return ()

    ending = phonetic_endings(term)
    core = term[:-2] if term.endswith("ed") and len(term) > 3 else (
        term[:-1] if term.endswith("s") and len(term) > 2 else term
    )
    vowels = tuple(f"V{len(part)}" for part in VOWELS.findall(core))
    consonants = tuple(char for char in core if char not in "aeiouy")
    return (*vowels, *consonants, *ending)


def phonemes(term: str) -> tuple[str, ...]:
    if term in LEXICAL_PRONUNCIATION:
        return LEXICAL_PRONUNCIATION[term]
    return _phonetic_approximation(term)


def _phonetic_similarity(expected: str, actual: str) -> float:
    if expected in LEXICAL_PRONUNCIATION and actual in LEXICAL_PRONUNCIATION:
        return 1.0 if phonemes(expected) == phonemes(actual) else 0.0
    left, right = phonemes(expected), phonemes(actual)
    if left or right:
        return SequenceMatcher(a=left, b=right, autojunk=False).ratio()
    return SequenceMatcher(a=expected, b=actual, autojunk=False).ratio()


def explanatory_feedback(expected: str, actual: str, kind: str = "") -> str:
    """Return bounded Vietnamese prompts for common listening mistakes."""
    if phonemes(expected) == phonemes(actual) and expected != actual:
        return f"Nghe nhầm từ đồng âm: đáp án là “{expected}” (bạn viết “{actual}”)."
    if expected.endswith(("s", "es")) and not actual.endswith("s"):
        return f"Kiểm tra âm cuối /s/: đáp án là “{expected}” (bạn viết “{actual}”)."
    if (expected.endswith(("ed", "d", "t", "es", "s")) and (
        kind == "missing" or not actual or kind == "extra"
        or not actual.endswith(("ed", "d", "t", "es", "s"))
        or (actual.endswith(("es", "s")) and expected.endswith(("ed", "d", "t")))
        or (actual.endswith(("ed", "d", "t")) and expected.endswith(("es", "s")))
    )) or (actual.endswith(("ed", "d", "t", "es", "s")) and expected[-2:] != actual[-2:]):
        return f"Kiểm tra âm cuối -ed/-d/-t: đáp án là “{expected}” (bạn viết “{actual}”)."
    left, right = phonemes(expected), phonemes(actual)
    if any(item in LONG_VOWELS for item in left) != any(item in LONG_VOWELS for item in right):
        return f"Kiểm tra nguyên âm ngắn/dài: đáp án là “{expected}” (bạn viết “{actual}”)."
    return f"Soát lại từ: đáp án là “{expected}” (bạn viết “{actual}”)."


@dataclass(frozen=True)
class DiffPart:
    value: str
    kind: str


@dataclass(frozen=True)
class Grade:
    score: float
    difference: list[DiffPart]
    feedback: list[str]


def grade_word_lists(reference: list[str], actual: list[str]) -> Grade:
    """Token-level Myers/LCS opcodes plus a phonetic second pass, with bounded feedback."""
    opcodes = SequenceMatcher(a=reference, b=actual, autojunk=False).get_opcodes()
    emitted: list[DiffPart] = []
    feedback: list[str] = []
    correct = 0
    mismatched = 0
    changed_alignment: list[tuple[str, str]] = []

    def add(kind: str, values: list[str]) -> None:
        if not values:
            return
        rendered = " ".join(values)
        if emitted and emitted[-1].kind == kind:
            emitted[-1] = DiffPart(f"{emitted[-1].value} {rendered}", kind)
        else:
            emitted.append(DiffPart(rendered, kind))

    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal":
            correct += i2 - i1
            add("correct", reference[i1:i2])
            continue
        left, right = reference[i1:i2], actual[j1:j2]
        # Use a one-to-one alignment within each changed block. Matching on phonemes
        # explains substitutions; unmatched source terms stay visibly missing.
        while left and right:
            best = max(range(len(right)), key=lambda j: _phonetic_similarity(left[0], right[j]))
            if _phonetic_similarity(left[0], right[best]) >= 0.66:
                expected, given = left.pop(0), right.pop(best)
                mismatched += 1
                changed_alignment.append((expected, given))
                add("mismatch", [given])
                if len(feedback) < 8:
                    feedback.append(explanatory_feedback(expected, given, "mismatch"))
            else:
                break
        for index in range(min(len(left), len(right))):
            if len(feedback) < 8:
                feedback.append(explanatory_feedback(left[index], right[index], "mismatch"))
        for missing in left[len(right):]:
            if len(feedback) < 8:
                feedback.append(explanatory_feedback(missing, "", "missing"))
        add("extra", right)
        add("missing", left)
    total = len(reference)
    # Exact tokens are worth full credit; pronunciation-and-spelling mismatches
    # receive no false correctness score. Empty answers cannot pass.
    score = round(100.0 * correct / total, 2) if total else (100.0 if not actual else 0.0)
    if not feedback and mismatched:
        feedback.append("Có từ chưa khớp; hãy nghe lại đoạn ngắn.")
    return Grade(score=score, difference=emitted, feedback=feedback[:20])


def grade_dictation(reference: str, actual: str) -> Grade:
    return grade_word_lists(words(reference), words(actual))


def dictation_hints(reference: str) -> dict[str, object]:
    """Progressive unlock levels (never return the whole reference on first unlock)."""
    tokens = words(reference)
    level = 0 if len(tokens) <= 4 else 1 if len(tokens) <= 8 else 2
    prefixes = [
        " ".join(token[:1] + ("•" * max(0, len(token) - 1)) for token in tokens),
        " ".join(token[:2] + ("•" * max(0, len(token) - 2)) for token in tokens),
        " ".join(f"{token[:1]}({len(token)})" for token in tokens),
    ]
    return {
        "level": level,
        "hint": prefixes[level] if tokens else "",
        "ipa": " ".join(" ".join(phonemes(token)) for token in tokens),
        "max_level": 2,
    }
