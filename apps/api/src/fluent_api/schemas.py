import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    display_name: str = Field(min_length=1, max_length=120)
    locale: Literal["vi", "en"] = "vi"
    audio_sample_consent: bool = False

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("password")
    @classmethod
    def strong_password(cls, value: str) -> str:
        if not re.search(r"[A-Z]", value) or not re.search(r"[a-z]", value) or not re.search(r"\d", value):
            raise ValueError("Password needs upper, lower and numeric characters")
        return value


class LoginIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    display_name: str
    cefr_level: str | None
    learning_goal: str | None
    locale: str
    audio_sample_consent: bool
    consent_policy_version: str | None
    consent_recorded_at: datetime | None


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


class PlacementQuestionOut(BaseModel):
    id: str
    level: str
    prompt: str
    choices: list[str]


class PlacementAttemptOut(BaseModel):
    question: PlacementQuestionOut
    position: int
    total: int


class PlacementAnswerIn(BaseModel):
    question_id: str
    choice: int = Field(ge=0, le=3)
    submit: bool = False


class PrivacyConsentIn(BaseModel):
    audio_sample_consent: bool = False
    policy_version: Literal["privacy-v1"] = "privacy-v1"


class PrivacyConsentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    audio_sample_consent: bool
    policy_version: str
    action: str
    created_at: datetime


class PrivacyStateOut(BaseModel):
    audio_sample_consent: bool
    policy_version: str | None
    consent_recorded_at: datetime | None
    history: list[PrivacyConsentOut]


class PrivacyDeleteIn(BaseModel):
    confirmation: Literal["DELETE MY DATA"]


class PrivacyDeleteOut(BaseModel):
    deleted: bool
    deleted_records: int


class DictationGradeIn(BaseModel):
    lesson_id: str = Field(min_length=1, max_length=120)
    segment_id: str = Field(min_length=1, max_length=120)
    text: str = Field(max_length=8000)


class DictationDiffOut(BaseModel):
    value: str = Field(max_length=400)
    kind: Literal["correct", "missing", "extra", "mismatch"]


class DictationGradeOut(BaseModel):
    score: float = Field(ge=0, le=100)
    difference: list[DictationDiffOut] = Field(max_length=600)
    feedback: list[str] = Field(max_length=20)


class VocabularyCardCreateIn(BaseModel):
    vocab_entry_id: str = Field(min_length=1, max_length=120)


class VocabularyReviewIn(BaseModel):
    grade: Literal[1, 2, 3]


class WritingQuickCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=20_000)
    language: Literal["en-US", "en-GB"] = "en-US"

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must contain non-whitespace characters")
        return value


class WritingDeepGradeIn(WritingQuickCheckIn):
    prompt: str = Field(min_length=1, max_length=8_000)
    standard: Literal["ielts", "cefr"] = "ielts"
    rubric: Literal["TR", "CC", "LR", "GRA"] = "TR"

    @field_validator("prompt")
    @classmethod
    def prompt_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("prompt must contain non-whitespace characters")
        return value


class WritingMatchOut(BaseModel):
    offset: int = Field(ge=0)
    length: int = Field(gt=0)
    message: str
    short_message: str = ""
    replacements: list[str] = Field(default_factory=list, max_length=20)
    context: str = ""
    rule_id: str
    rule_description: str = ""
    rule_type: Literal["spelling", "grammar", "style", "other"]
    highlight_color: Literal["red", "blue", "purple", "orange"] = "orange"


class WritingStatsOut(BaseModel):
    word_count: int = Field(ge=0)
    sentence_count: int = Field(ge=0)
    average_sentence_length: float = Field(ge=0)
    type_token_ratio: float = Field(ge=0, le=1)
    cefr_distribution: dict[Literal["A1", "A2", "B1", "B2", "C1", "C2"], float]
    repeated_words: list[str] = Field(default_factory=list, max_length=100)


class ServiceAvailabilityOut(BaseModel):
    available: bool
    code: str | None = None
    message: str | None = None


class WritingQuickCheckOut(BaseModel):
    matches: list[WritingMatchOut] = Field(max_length=200)
    stats: WritingStatsOut
    grammar: ServiceAvailabilityOut


class WritingCriterionOut(BaseModel):
    band: float | None = Field(default=None, ge=0, le=9)
    level: Literal["A1", "A2", "B1", "B2", "C1", "C2"] | None = None
    explanation_vi: str


class WritingScoresOut(BaseModel):
    TR: WritingCriterionOut
    CC: WritingCriterionOut
    LR: WritingCriterionOut
    GRA: WritingCriterionOut


class WritingRevisionOut(BaseModel):
    original: str
    explanation_vi: str
    upgraded: str


class WritingGradeOut(BaseModel):
    scores: WritingScoresOut
    sentence_revisions: list[WritingRevisionOut] = Field(max_length=100)
    sample_answer: str


class WritingDeepGradeOut(BaseModel):
    available: bool
    code: str | None = None
    message: str | None = None
    grade: WritingGradeOut | None = None


class RagSearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=800)
    scope: Literal["lesson_only", "user_docs"]
    top_k: int = Field(default=8, ge=1, le=10)


class VoiceRouteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    platform: Literal["ios", "android", "windows", "macos", "linux", "unknown"] = "unknown"
    user_agent: str = Field(default="", max_length=512)
    available_memory_mb: int | None = Field(default=None, ge=0, le=1_000_000)
    network_online: bool = True
    local_requested: bool = False
    local_opt_in: bool = False
    local_local_memory_gb: float | None = Field(default=None, ge=0, le=64)


class GatewayCapabilityOut(BaseModel):
    name: str
    available: bool
    state: Literal["ready", "unavailable", "unconfigured"]


class GatewayReadinessOut(BaseModel):
    service: Literal["writing", "speech", "voice", "rag"]
    available: bool
    capabilities: list[GatewayCapabilityOut]


class PlacementResultOut(BaseModel):
    correct: int
    total: int
    cefr_level: str
    demo_only: bool = True


# --- AI tutor (deterministic, grounded; see fluent_api.ai_tutor) ---


class TutorSpanOut(BaseModel):
    kind: Literal["word", "sentence"]
    text: str
    start: int
    end: int
    detail: dict[str, object] = Field(default_factory=dict)


class TutorGrammarMatchOut(BaseModel):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    rule: str
    message_vi: str
    replacements: list[str] = Field(default_factory=list, max_length=8)
    evidence: str


class TutorTextIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=8000)
    cefr: Literal["A1", "A2", "B1", "B2", "C1", "C2"] | None = None


class TutorTextOut(BaseModel):
    spans: list[TutorSpanOut] = Field(max_length=24)
    grammar: list[TutorGrammarMatchOut] = Field(max_length=40)
    stats: WritingStatsOut
    engine: str = "deterministic-rules-v1"


class TutorSegmentFeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lesson_id: str = Field(min_length=1, max_length=120)
    segment_id: str = Field(min_length=1, max_length=120)
    transcript: str = Field(min_length=1, max_length=4000)


class TutorWordDiffOut(BaseModel):
    value: str
    kind: Literal["correct", "missing", "extra", "mismatch"]


class TutorSegmentFeedbackOut(BaseModel):
    score: float = Field(ge=0, le=100)
    difference: list[TutorWordDiffOut] = Field(max_length=2000)
    feedback: list[str] = Field(max_length=24)
    phonemes: list[dict[str, str]] = Field(max_length=24)
    reference: str
    source_name: str
    engine: str = "deterministic-diff-v1"


class TutorSearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=2, max_length=300)
    limit: int = Field(default=5, ge=1, le=10)


class TutorHitOut(BaseModel):
    kind: Literal["lesson", "vocabulary"]
    id: str
    title: str
    level: str | None = None
    score: float = Field(ge=0, le=1)
    snippet: str
    source_name: str


class TutorSearchOut(BaseModel):
    hits: list[TutorHitOut] = Field(max_length=10)
    engine: str = "catalog-keyword-v1"


class TutorDialogueIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turn: int = Field(default=0, ge=0, le=999)
    cefr: Literal["A1", "A2", "B1", "B2", "C1", "C2"] = "B1"
    topic: str = Field(default="", max_length=120)
    goal: str = Field(default="", max_length=200)


class TutorDialogueOut(BaseModel):
    reply: str
    scaffold: str
    engine: str
    available_llm: bool = False


class ChatHistoryItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatStreamIn(BaseModel):
    """Chat turn input. The last 12 history items are used as LLM context."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatHistoryItemIn] = Field(default_factory=list, max_length=50)
    cefr: Literal["A1", "A2", "B1", "B2", "C1", "C2"] = "B1"
    topic: str = Field(default="", max_length=120)


class ChatFrameOut(BaseModel):
    """One SSE data frame. Completion frames include engine + availability."""

    delta: str | None = None
    done: Literal[True] | None = None
    engine: str | None = None
    available_llm: bool | None = None

