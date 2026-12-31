"""Public Pydantic contracts for writing evaluation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CEFR_LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")


class WritingContract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuickCheckRequest(WritingContract):
    text: str = Field(min_length=1, max_length=20_000)
    language: Literal["en-US", "en-GB"] = "en-US"

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must contain non-whitespace characters")
        return value


class Suggestion(WritingContract):
    value: str


class Match(WritingContract):
    offset: int = Field(ge=0)
    length: int = Field(gt=0)
    message: str
    short_message: str = ""
    replacements: list[str] = Field(default_factory=list)
    context: str = ""
    rule_id: str
    rule_description: str = ""
    rule_type: Literal["spelling", "grammar", "style", "other"]
    highlight_color: Literal["red", "blue", "purple", "orange"] = "orange"


class LanguageToolMatch(WritingContract):
    offset: int = Field(ge=0)
    length: int = Field(gt=0)
    message: str
    shortMessage: str = ""
    replacements: list[Suggestion] = Field(default_factory=list)
    context: dict[str, object] | str = ""
    rule: dict[str, object]


class LanguageToolPayload(WritingContract):
    matches: list[LanguageToolMatch] = Field(default_factory=list)

    def to_matches(self, text_length: int) -> list[Match]:
        converted: list[Match] = []
        for raw in self.matches:
            if raw.offset + raw.length > text_length:
                raise ValueError("LanguageTool returned a range outside the checked text")
            issue = raw.rule.get("issueType", "other")
            rules = {
                "misspelling": ("spelling", "red"),
                "grammar": ("grammar", "blue"),
                "style": ("style", "purple"),
            }
            rule_type, color = rules.get(str(issue), ("other", "orange"))
            context = raw.context.get("text", "") if isinstance(raw.context, dict) else raw.context
            converted.append(
                Match(
                    offset=raw.offset,
                    length=raw.length,
                    message=raw.message,
                    short_message=raw.shortMessage,
                    replacements=[item.value for item in raw.replacements],
                    context=str(context),
                    rule_id=str(raw.rule.get("id", "unknown")),
                    rule_description=str(raw.rule.get("description", "")),
                    rule_type=rule_type,
                    highlight_color=color,
                )
            )
        return converted


class StyleStats(WritingContract):
    word_count: int = Field(ge=0)
    sentence_count: int = Field(ge=0)
    average_sentence_length: float = Field(ge=0)
    type_token_ratio: float = Field(ge=0, le=1)
    cefr_distribution: dict[Literal["A1", "A2", "B1", "B2", "C1", "C2"], float]
    repeated_words: list[str] = Field(default_factory=list)


class ServiceAvailability(WritingContract):
    available: bool
    code: str | None = None
    message: str | None = None


class QuickCheckResponse(WritingContract):
    matches: list[Match]
    stats: StyleStats
    grammar: ServiceAvailability


class GradeRequest(WritingContract):
    prompt: str = Field(min_length=1, max_length=8_000)
    text: str = Field(min_length=1, max_length=20_000)
    standard: Literal["ielts", "cefr"] = "ielts"
    rubric: Literal["TR", "CC", "LR", "GRA"] = "TR"

    @field_validator("prompt", "text")
    @classmethod
    def required_text_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must contain non-whitespace characters")
        return value


class CriterionScore(WritingContract):
    band: float | None = Field(default=None, ge=0, le=9)
    level: Literal["A1", "A2", "B1", "B2", "C1", "C2"] | None = None
    explanation_vi: str = Field(min_length=1)

    @model_validator(mode="after")
    def score_matches_standard(self) -> CriterionScore:
        if (self.band is None) == (self.level is None):
            raise ValueError("provide exactly one of band or level")
        if self.band is not None and (self.band * 2) % 1:
            raise ValueError("band must be in increments of 0.5")
        return self


class Scores(WritingContract):
    TR: CriterionScore
    CC: CriterionScore
    LR: CriterionScore
    GRA: CriterionScore


class Revision(WritingContract):
    original: str = Field(min_length=1)
    explanation_vi: str = Field(min_length=1)
    upgraded: str = Field(min_length=1)


class Grade(BaseModel):
    """Private model output: strict JSON and both standard-specific score formats."""

    model_config = ConfigDict(extra="forbid")

    scores: Scores
    sentence_revisions: list[Revision] = Field(default_factory=list)
    sample_answer: str = Field(min_length=1)

    @model_validator(mode="after")
    def score_format_must_be_consistent(self) -> Grade:
        criteria = self.scores.model_dump().values()
        has_bands = all(score["band"] is not None for score in criteria)
        has_levels = all(score["level"] is not None for score in criteria)
        if has_bands == has_levels:
            raise ValueError("all criteria must use bands or all must use CEFR levels")
        return self


class DeepGradeResponse(WritingContract):
    available: bool
    code: str | None = None
    message: str | None = None
    grade: Grade | None = None

    @model_validator(mode="after")
    def grade_only_when_available(self) -> DeepGradeResponse:
        if self.available and self.grade is None:
            raise ValueError("a successful grade requires grade data")
        if not self.available and self.grade is not None:
            raise ValueError("an unavailable response must not contain a grade")
        return self
