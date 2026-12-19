"""Organisation assessments (app/assessments owns these tables).

- assessments: an organisation's assessment (name, description). Its definition lives in
  versions.
- assessment_versions: draft -> approved -> published -> retired. Only a draft changes; editing
  any other version clones it into a new draft, so the questions a candidate answered never
  change after the fact. One published version per assessment at a time.
- assessment_questions: a version's questions, with the answer key (never sent to candidates).
- assessment_attempts: one candidate taking one version (from one invitation).
- shared_results: the public, verifiable record of one finished skill test (its result number).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base
from app.models.integrity import INTEGRITY_STATUSES, IntegrityColumns

VERSION_STATUSES = ("draft", "approved", "published", "retired")
QUESTION_FORMATS = (
    "single_choice",
    "multiple_choice",
    "true_false",
    "short_text",
    "long_text",
    "scenario",
    "structured",
    "code",
)
DIFFICULTIES = ("easy", "medium", "hard")


class Assessment(Base):
    __tablename__ = "assessments"
    __table_args__ = (Index("ix_assessments_organisation", "organisation_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AssessmentVersion(Base):
    __tablename__ = "assessment_versions"
    __table_args__ = (
        UniqueConstraint("assessment_id", "version_no", name="uq_assessment_versions_number"),
        CheckConstraint(
            "status IN ('draft', 'approved', 'published', 'retired')",
            name="ck_assessment_versions_status",
        ),
        CheckConstraint(
            "generation_status IN ('idle', 'generating', 'failed')",
            name="ck_assessment_versions_generation",
        ),
        # one published version per assessment
        Index(
            "uq_assessment_versions_published",
            "assessment_id",
            unique=True,
            postgresql_where=text("status = 'published'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="draft")
    # skills, expected level, type, formats, question count, difficulty mix, time limit,
    # passing score, instructions, invitation deadline, availability (app/schemas/assessments.py)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    generation_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="idle"
    )
    generation_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    generation_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="SET NULL"), nullable=True, index=True
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AssessmentQuestion(Base):
    __tablename__ = "assessment_questions"
    __table_args__ = (
        CheckConstraint(
            "format IN ('single_choice', 'multiple_choice', 'true_false', 'short_text', "
            "'long_text', 'scenario', 'structured', 'code')",
            name="ck_assessment_questions_format",
        ),
        CheckConstraint(
            "difficulty IN ('easy', 'medium', 'hard')", name="ck_assessment_questions_difficulty"
        ),
        Index("ix_assessment_questions_version", "version_id", "position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("assessment_versions.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    skill_id: Mapped[int] = mapped_column(Integer, ForeignKey("skills.skill_id"), nullable=False)
    format: Mapped[str] = mapped_column(String(20), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(10), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    # indexes into options
    correct: Mapped[list[int]] = mapped_column(JSONB, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(10), nullable=False, server_default="manual")
    # written formats (app/question_bank/formats): accepted answers, rubric, fields or language;
    # never sent to a candidate
    answer_key: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    rubric: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    response_schema: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    # the question bank version this question was copied from (null: written in the builder)
    question_version_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("question_versions.id", ondelete="SET NULL"), nullable=True
    )


class AssessmentAttempt(IntegrityColumns, Base):
    __tablename__ = "assessment_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('in_progress', 'submitted')", name="ck_assessment_attempts_status"
        ),
        CheckConstraint(INTEGRITY_STATUSES, name="ck_assessment_attempts_integrity_status"),
        Index("ix_assessment_attempts_version", "version_id", "status"),
        Index("ix_assessment_attempts_learner", "learner_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("assessment_versions.id", ondelete="RESTRICT"), nullable=False
    )
    learner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="CASCADE"), nullable=False
    )
    invitation_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("invitations.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="in_progress")
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_by: Mapped[str | None] = mapped_column(String(20), nullable=True)  # finished | time_up
    # {"<question_id>": [option indexes]}
    answers: Mapped[dict[str, list[int]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    score: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # [{"skill_id", "correct", "total", "percentage"}] and {"easy": {...}, ...}
    skill_scores: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    difficulty_scores: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    # the AI interpretation, once asked for (always labelled AI-generated)
    ai_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    # the shared engine: time taken (server clock), the submit's idempotency key, the engine
    # version, and scored | pending_evaluation (written answers still with the AI) | failed
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    submission_key: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
    engine_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    evaluation_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # the level the candidate said they have, per skill id ("12": "MID"); never scored
    claimed_levels: Mapped[dict[str, str] | None] = mapped_column(JSONB, nullable=True)


class AssessmentAttemptAnswer(Base):
    """One answer of an organisation attempt, in any format (written alongside the attempt's
    `answers` JSON, which keeps the choice indexes for the previous release). AI-graded answers
    get their score and the criteria judgements here."""

    __tablename__ = "assessment_attempt_answers"
    __table_args__ = (
        UniqueConstraint(
            "attempt_id", "assessment_question_id", name="uq_attempt_answers_question"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    attempt_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("assessment_attempts.id", ondelete="CASCADE"), nullable=False
    )
    assessment_question_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("assessment_questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_version_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("question_versions.id", ondelete="SET NULL"), nullable=True
    )
    response: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    saved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    score: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    evaluation: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AttemptRequest(Base):
    """Idempotency: the answer given to a request sent with an Idempotency-Key, so a retry of the
    same request gets the same answer instead of being applied twice."""

    __tablename__ = "attempt_requests"
    __table_args__ = (
        UniqueConstraint(
            "attempt_kind", "attempt_id", "idempotency_key", name="uq_attempt_requests_key"
        ),
        CheckConstraint("attempt_kind IN ('test', 'org')", name="ck_attempt_requests_kind"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    attempt_kind: Mapped[str] = mapped_column(String(10), nullable=False)
    attempt_id: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    operation: Mapped[str] = mapped_column(String(20), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    response: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SharedResult(Base):
    __tablename__ = "shared_results"
    __table_args__ = (
        CheckConstraint(
            "(attempt_id IS NULL) <> (assessment_attempt_id IS NULL)",
            name="ck_shared_results_one_attempt",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    result_number: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    # exactly one is set: an individual skill test, or an organisation assessment
    attempt_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("test_attempt.attempt_id", ondelete="CASCADE"),
        nullable=True,
        unique=True,
    )
    assessment_attempt_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
        nullable=True,
        unique=True,
    )
    learner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    show_score: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    signature: Mapped[str] = mapped_column(String(64), nullable=False)
    signature_scheme: Mapped[str] = mapped_column(
        String(10), nullable=False, server_default=text("'v1'")
    )
    first_public_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_reason: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
