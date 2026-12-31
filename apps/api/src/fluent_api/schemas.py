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


class PlacementResultOut(BaseModel):
    correct: int
    total: int
    cefr_level: str
    demo_only: bool = True
