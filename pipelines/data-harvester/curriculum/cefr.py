"""CEFR heuristics only for newly generated rows, never for third-party license metadata."""

from __future__ import annotations

import re

LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")
_WORDS = re.compile(r"[A-Za-z]+(?:['-][A-Za-z]+)*")
_SENTENCE = re.compile(r"[.!?]+")


def _syllables(word: str) -> int:
    word = word.lower()
    groups = re.findall(r"[aeiouy]+", word)
    count = len(groups)
    if word.endswith("e") and count > 1 and not word.endswith(("le", "ee")):
        count -= 1
    return max(1, count)


def readability(text: str) -> tuple[float, float]:
    words = _WORDS.findall(text)
    sentences = max(1, len(_SENTENCE.findall(text)))
    if not words:
        return 0.0, 0.0
    wps = len(words) / sentences
    syllables = sum(_syllables(word) for word in words)
    fre = 206.835 - 1.015 * wps - 84.6 * (syllables / len(words))
    fk = 0.39 * wps + 11.8 * (syllables / len(words)) - 15.59
    return round(fre, 2), round(fk, 2)


def estimate_cefr(text: str) -> str:
    """Conservative unvalidated mapping; C2 requires vocabulary evidence from a licensed list."""
    _, fk = readability(text)
    if fk < 2:
        return "A1"
    if fk < 5:
        return "A2"
    if fk < 8:
        return "B1"
    if fk < 11:
        return "B2"
    if fk < 15:
        return "C1"
    return "C2"
