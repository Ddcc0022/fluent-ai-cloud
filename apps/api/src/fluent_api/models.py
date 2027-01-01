from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import JSON, TypeDecorator
from pgvector.sqlalchemy import Vector

from fluent_api.enums import CEFRLevel, LicenseTier, Skill

# Reuse PostgreSQL-named enum objects across tables so SQLAlchemy creates each once.
LICENSE_TIER_TYPE = Enum(LicenseTier, name="license_tier", values_callable=lambda x: [item.value for item in x])
CEFR_TYPE = Enum(CEFRLevel, name="cefr_level", values_callable=lambda x: [item.value for item in x])
SKILL_TYPE = Enum(Skill, name="skill", values_callable=lambda x: [item.value for item in x])


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class UuidType(TypeDecorator[Any]):
    impl = String(36)
    cache_ok = True

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(UUID(as_uuid=True))
        return dialect.type_descriptor(String(36))

    def process_bind_param(self, value: Any, dialect: Any) -> Any:
        return value if dialect.name == "postgresql" else (str(value) if value else None)

    def process_result_value(self, value: Any, dialect: Any) -> Any:
        return str(value) if value is not None else None


class LicensedMixin:
    """All public catalog SQL must pass the tracked class-level predicates."""
    source_name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    license: Mapped[str] = mapped_column(String(80), nullable=False)
    license_tier: Mapped[LicenseTier] = mapped_column(
        LICENSE_TIER_TYPE, nullable=False, default=LicenseTier.COMMERCIAL_SAFE,
    )
    usage_policy: Mapped[str] = mapped_column(String(160), nullable=False)
    commercial_safe: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    @classmethod
    def public_catalog_clause(cls):
        return (
            cls.license_tier == LicenseTier.COMMERCIAL_SAFE,
            cls.commercial_safe.is_(True),
        )


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    cefr_level: Mapped[CEFRLevel | None] = mapped_column(CEFR_TYPE, nullable=True)
    learning_goal: Mapped[str | None] = mapped_column(String(240))
    locale: Mapped[str] = mapped_column(String(2), nullable=False, default="vi")
    audio_sample_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_policy_version: Mapped[str | None] = mapped_column(String(32))
    consent_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class Lesson(Base, LicensedMixin):
    __tablename__ = "lessons"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    skill: Mapped[Skill] = mapped_column(SKILL_TYPE, nullable=False)
    cefr_level: Mapped[CEFRLevel] = mapped_column(CEFR_TYPE, nullable=False)
    stream_url: Mapped[str] = mapped_column(Text, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LessonSegment(Base):
    __tablename__ = "lesson_segments"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    lesson_id: Mapped[str] = mapped_column(UuidType(), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False)
    start_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    transcript: Mapped[str] = mapped_column(Text, nullable=False)
    ipa: Mapped[str | None] = mapped_column(Text)
    reference_pitch_f0: Mapped[float | None] = mapped_column(Float)
    __table_args__ = (CheckConstraint("end_ms > start_ms", name="ck_segment_time_order"),)


class ReadingQuestion(Base, LicensedMixin):
    __tablename__ = "reading_questions"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    lesson_id: Mapped[str] = mapped_column(UuidType(), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    choices: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    answer: Mapped[int] = mapped_column(Integer, nullable=False)
    __table_args__ = (
        UniqueConstraint("lesson_id", "ordinal", name="uq_question_lesson_ordinal"),
        CheckConstraint("answer >= 0", name="ck_question_answer"),
        Index("ix_question_lesson_public", "lesson_id", "ordinal", "commercial_safe"),
    )


class VocabEntry(Base, LicensedMixin):
    __tablename__ = "vocab_entries"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    lemma: Mapped[str] = mapped_column(String(120), nullable=False)
    ipa: Mapped[str | None] = mapped_column(String(160))
    definition: Mapped[str] = mapped_column(Text, nullable=False)
    audio_url: Mapped[str | None] = mapped_column(Text)
    cefr_level: Mapped[CEFRLevel | None] = mapped_column(CEFR_TYPE, nullable=True)
    frequency_rank: Mapped[int | None] = mapped_column(Integer)
    __table_args__ = (UniqueConstraint("lemma", "source_name", name="uq_vocab_lemma_source"),)


class UserSrsCard(Base):
    __tablename__ = "user_srs_cards"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        UuidType(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    vocab_entry_id: Mapped[str] = mapped_column(
        UuidType(), ForeignKey("vocab_entries.id"), nullable=False
    )
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ease_factor: Mapped[float] = mapped_column(Float, nullable=False, default=2.5)
    next_review_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    repetitions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    __table_args__ = (
        UniqueConstraint("user_id", "vocab_entry_id", name="uq_user_srs_card"),
        CheckConstraint("interval_days >= 0", name="ck_srs_interval"),
    )


class UserDocument(Base):
    __tablename__ = "user_documents"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        UuidType(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    bucket_prefix: Mapped[str] = mapped_column(String(80), nullable=False, default="prod/")
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    license_tier: Mapped[LicenseTier] = mapped_column(LICENSE_TIER_TYPE, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("bucket_prefix IN ('prod/', 'research_only/')", name="ck_doc_prefix"),
        Index("ix_user_documents_owner", "user_id"),
    )


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    document_id: Mapped[str] = mapped_column(
        UuidType(), ForeignKey("user_documents.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        UuidType(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1024))
    search_vector: Mapped[Any | None] = mapped_column(TSVECTOR, nullable=True)
    license_tier: Mapped[LicenseTier] = mapped_column(LICENSE_TIER_TYPE, nullable=False)
    __table_args__ = (
        UniqueConstraint("document_id", "ordinal", name="uq_chunk_document_ordinal"),
        CheckConstraint("license_tier = 'commercial_safe'", name="ck_public_chunk_commercial"),
        Index("ix_chunk_owner", "user_id"),
    )


class LearningAttempt(Base):
    __tablename__ = "learning_attempts"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        UuidType(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    lesson_id: Mapped[str | None] = mapped_column(UuidType(), ForeignKey("lessons.id"))
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="placement")
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    scoring_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_attempt_idempotency"),
        Index("ix_learning_attempts_owner", "user_id"),
    )


class VietnamesePronunciationSample(Base):
    __tablename__ = "vietnamese_pronunciation_samples"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        UuidType(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    target_phoneme: Mapped[str] = mapped_column(String(16), nullable=False)
    phoneme_enum: Mapped[str] = mapped_column(String(24), nullable=False)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    ipa_target: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="revoked")
    consent_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (
        CheckConstraint(
            "phoneme_enum IN ('s','t','d','theta','eth')", name="ck_vietnamese_sample_phoneme"
        ),
        CheckConstraint("status = 'revoked'", name="ck_research_sample_isolated"),
    )


class PrivacyConsentEvent(Base):
    """Append-only consent history; optional audio consent always starts disabled."""
    __tablename__ = "privacy_consent_events"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        UuidType(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    audio_sample_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False, default="privacy-v1")
    action: Mapped[str] = mapped_column(String(32), nullable=False, default="set")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (Index("ix_privacy_consent_owner", "user_id", "created_at"),)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        UuidType(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    family_id: Mapped[str] = mapped_column(UuidType(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by: Mapped[str | None] = mapped_column(UuidType(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (
        Index("ix_refresh_tokens_owner_family", "user_id", "family_id"),
        Index("ix_refresh_tokens_family", "family_id"),
    )


class CloudQuotaGuard(Base):
    __tablename__ = "cloud_quota_guard"
    id: Mapped[str] = mapped_column(UuidType(), primary_key=True, default=lambda: str(uuid4()))
    provider: Mapped[str] = mapped_column(String(24), nullable=False)
    metric: Mapped[str] = mapped_column(String(64), nullable=False)
    current_value: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    threshold_value: Mapped[int] = mapped_column(BigInteger, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (
        UniqueConstraint("provider", "metric", name="uq_quota_guard_metric"),
        CheckConstraint("current_value >= 0", name="ck_quota_non_negative"),
        CheckConstraint(
            "(provider = 'database' AND metric = 'bytes' AND threshold_value <= 450000000) "
            "OR (provider = 'r2' AND metric = 'bytes' AND threshold_value <= 9500000000) "
            "OR (provider = 'modal' AND metric = 'monthly_usd' AND threshold_value <= 28)",
            name="ck_quota_free_tier_floor",
        ),
    )
