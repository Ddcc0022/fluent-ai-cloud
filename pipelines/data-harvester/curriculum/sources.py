"""Declared upstream inputs for Prompt 2. Licenses remain explicit data, never inferred."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CurriculumSource:
    name: str
    title: str
    source_url: str
    license: str
    license_tier: str
    usage_policy: str
    commercial_safe: bool
    skill: str
    notes: str = ""


# Tier decisions are a registry for review, not a validator of a remote repository's terms.
# A cloud activation must check the pinned revision and upstream LICENSE file.
SOURCES: dict[str, CurriculumSource] = {
    "ngsl": CurriculumSource(
        "ngsl",
        "New General Service List 1.2",
        "https://www.newgeneralservicelist.com/",
        "CC BY-SA 4.0",
        "commercial_safe",
        "attribution_sharealike",
        True,
        "lexicon",
    ),
    "nawl": CurriculumSource(
        "nawl",
        "New Academic Word List 1.2",
        "https://www.newgeneralservicelist.com/",
        "CC BY-SA 4.0",
        "commercial_safe",
        "attribution_sharealike",
        True,
        "lexicon",
    ),
    "tsl": CurriculumSource(
        "tsl",
        "TOEIC Service List 1.2",
        "https://www.newgeneralservicelist.com/",
        "CC BY-SA 4.0",
        "commercial_safe",
        "attribution_sharealike",
        True,
        "lexicon",
    ),
    "bsl": CurriculumSource(
        "bsl",
        "Business Service List 1.2",
        "https://www.newgeneralservicelist.com/",
        "CC BY-SA 4.0",
        "commercial_safe",
        "attribution_sharealike",
        True,
        "lexicon",
    ),
    "cefrj": CurriculumSource(
        "cefrj",
        "CEFR-J 1.5 vocabulary and grammar profile",
        "https://github.com/openlanguageprofiles/olp-en-cefrj",
        "CEFR-J terms — verify pinned revision",
        "verify_commercial",
        "research_only",
        False,
        "lexicon",
    ),
    "octanove": CurriculumSource(
        "octanove",
        "Octanove C1/C2 language profile",
        "https://github.com/openlanguageprofiles/olp-en-cefrj",
        "Open Language Profiles — verify revision",
        "verify_commercial",
        "research_only",
        False,
        "lexicon",
    ),
    "cmudict": CurriculumSource(
        "cmudict",
        "CMU Pronunciation Dictionary",
        "https://github.com/cmusphinx/cmudict",
        "BSD-2-Clause",
        "commercial_safe",
        "attribution_notice",
        True,
        "pronunciation",
    ),
    "oewn": CurriculumSource(
        "oewn",
        "Open English WordNet",
        "https://en-word.net/",
        "CC BY 4.0",
        "commercial_safe",
        "attribution",
        True,
        "lexicon",
    ),
    "kaikki": CurriculumSource(
        "kaikki",
        "Kaikki English Wiktionary JSONL",
        "https://kaikki.org/dictionary/English/",
        "CC BY-SA 4.0 (review per revision)",
        "verify_commercial",
        "research_only",
        False,
        "lexicon",
    ),
    "voa": CurriculumSource(
        "voa",
        "VOA Learning English",
        "https://learningenglish.voanews.com/",
        "Public Domain (US federal work — review item exceptions)",
        "verify_commercial",
        "research_only",
        False,
        "listening",
    ),
    "librivox": CurriculumSource(
        "librivox",
        "LibriVox and Project Gutenberg",
        "https://librivox.org/api/feed/audiobooks/",
        "Public Domain (pre-1930 US; jurisdiction review)",
        "verify_commercial",
        "research_only",
        False,
        "listening",
    ),
    "tatoeba": CurriculumSource(
        "tatoeba",
        "Tatoeba Audio Drills",
        "https://tatoeba.org/en/downloads",
        "CC BY 2.0 FR / CC0 per audio_license",
        "verify_commercial",
        "research_only",
        False,
        "dictation",
    ),
    "speechocean762": CurriculumSource(
        "speechocean762",
        "Speechocean762",
        "https://huggingface.co/datasets/mispeech/speechocean762",
        "CC BY 4.0",
        "commercial_safe",
        "attribution",
        True,
        "pronunciation",
    ),
    "simple_wiki": CurriculumSource(
        "simple_wiki",
        "Simple English Wikipedia",
        "https://huggingface.co/datasets/wikimedia/wikipedia",
        "CC BY-SA 4.0",
        "commercial_safe",
        "attribution_sharealike",
        True,
        "reading",
    ),
    "squad_v2": CurriculumSource(
        "squad_v2",
        "SQuAD v2",
        "https://huggingface.co/datasets/rajpurkar/squad_v2",
        "CC BY-SA 4.0 (verify upstream terms)",
        "verify_commercial",
        "research_only",
        False,
        "reading",
    ),
    "clear": CurriculumSource(
        "clear",
        "CLEAR reading comprehension",
        "https://huggingface.co/datasets/UniversalCEFR",
        "Source-specific — verify pinned revision",
        "verify_commercial",
        "research_only",
        False,
        "reading",
    ),
    "race": CurriculumSource(
        "race",
        "RACE reading comprehension",
        "https://huggingface.co/datasets/ehovy/race",
        "RACE non-commercial restriction",
        "research_non_commercial",
        "research_only",
        False,
        "reading",
    ),
    "universalcefr": CurriculumSource(
        "universalcefr",
        "UniversalCEFR",
        "https://huggingface.co/UniversalCEFR",
        "Mixed; row-level gate required",
        "verify_commercial",
        "research_only",
        False,
        "reading",
    ),
    "cefr_sp": CurriculumSource(
        "cefr_sp",
        "CEFR-SP",
        "https://huggingface.co/datasets/UniversalCEFR",
        "Source-specific and row-level gate required",
        "verify_commercial",
        "research_only",
        False,
        "reading",
    ),
    "ellipse": CurriculumSource(
        "ellipse",
        "ELLIPSE Corpus",
        "https://github.com/scrosseye/ELLIPSE-Corpus",
        "CC BY 4.0",
        "commercial_safe",
        "attribution",
        True,
        "writing",
    ),
    "ielts_feedback": CurriculumSource(
        "ielts_feedback",
        "IELTS writing feedback corpus",
        "https://huggingface.co/datasets/Jackrong/IELTS-writing-feedback-reasoning",
        "Verify repository terms",
        "verify_commercial",
        "research_only",
        False,
        "writing",
    ),
}

BLOCKED = frozenset({"oxford3000", "oxford5000", "opensubtitles", "youtube_audio"})
