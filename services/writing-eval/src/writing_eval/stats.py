"""CPU-only, deterministic style statistics for quick checks."""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from .schemas import CEFR_LEVELS, StyleStats

_WORD = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")
_SENTENCE_BOUNDARY = re.compile(r"[.!?]+(?=\s|$)")
_CEFR = {
    "A1": frozenset(
        "a an the i you we they he she it me my your our their and or but in on at "
        "to of is am are be have has do go good bad day time now this that these those "
        "one two man woman child book car big small new old here there with from".split()
    ),
    "A2": frozenset(
        "because about after before always often sometimes usually family friend school "
        "work home food water city country different important need help want know think "
        "try understand travel weather music money movie place people today tomorrow "
        "yesterday".split()
    ),
    "B1": frozenset(
        "although advantage challenge choice experience environment improve influence "
        "opportunity possible probably process provide require result suggest however "
        "instead finally especially likely society technology modern support develop "
        "information situation effect reason compare describe explain personal public".split()
    ),
    "B2": frozenset(
        "approach benefit consequence consider contribute crucial despite efficient "
        "essential establish evaluate evidence significantly perspective issue policy "
        "potentially appropriate accommodate alternative despite furthermore nevertheless "
        "particularly reasonable achieve affect assessment significant strategy".split()
    ),
    "C1": frozenset(
        "inevitable intricate ambiguity phenomenon unprecedented precedence pragmatic "
        "scrutinize substantiate juxtapose conversely notwithstanding comprehensive "
        "plausible extrapolate formidable nuance undermine autonomous".split()
    ),
    "C2": frozenset(
        "obfuscate perspicacious quintessential juxtaposition ubiquitous esoteric "
        "quintessentially contravene vindicate propitious equivocate circumlocution".split()
    ),
}


def word_tokens(text: str) -> list[str]:
    return [match.group().casefold() for match in _WORD.finditer(text)]


def _cefr_level(word: str) -> str | None:
    # Stable precedence if a hand-authored fixture lists a word in two adjacent levels.
    for level in reversed(CEFR_LEVELS):
        if word in _CEFR[level]:
            return level
    return None


def calculate_style_stats(text: str) -> StyleStats:
    words = word_tokens(text)
    sentences = [part for part in _SENTENCE_BOUNDARY.split(text) if word_tokens(part)]
    counts: Counter[str] = Counter(words)
    levels: defaultdict[str, int] = defaultdict(int)
    classified = 0
    for word in words:
        if (level := _cefr_level(word)) is not None:
            levels[level] += 1
            classified += 1
    distribution = {
        level: round(levels[level] / classified, 4) if classified else 0.0 for level in CEFR_LEVELS
    }
    # Three or more occurrences make the warning useful and avoid flagging ordinary articles.
    repeats = sorted(word for word, count in counts.items() if count >= 3)
    return StyleStats(
        word_count=len(words),
        sentence_count=len(sentences),
        average_sentence_length=round(len(words) / len(sentences), 2) if sentences else 0.0,
        type_token_ratio=round(len(counts) / len(words), 4) if words else 0.0,
        cefr_distribution=distribution,
        repeated_words=repeats,
    )
