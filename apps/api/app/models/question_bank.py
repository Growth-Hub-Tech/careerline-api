"""The question bank's own tables (app/question_bank/ owns these, with questions and options).

- competencies: what a skill's questions test (a subskill's learning objectives).
- question_versions: an immutable snapshot of a question (prompt, options, key, rubric). An
  edit or a changed seed row adds a version; attempts point at the version they served.
- question_stats: how a version performs (exposures, p-value, point-biserial, time), filled
  by the daily question_stats job. The calibrated difficulty sits next to, never over, the
  author's label.
- question_embeddings: a version's embedding, for finding near-duplicates within a skill.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    REAL,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class Competency(Base):
    __tablename__ = "competencies"
    __table_args__ = (
        UniqueConstraint("skill_id", "name", name="uq_competencies_skill_name"),
        Index("ix_competencies_skill", "skill_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    skill_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("skills.skill_id", ondelete="CASCADE"), nullable=False
    )
    subskill_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("subskills.subskill_id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    learning_objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(20), nullable=False, server_default="ai")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class QuestionVersion(Base):
    __tablename__ = "question_versions"
    __table_args__ = (
        UniqueConstraint("question_id", "version_no", name="uq_question_versions_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    question_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("questions.question_id", ondelete="CASCADE"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # {"format", "prompt", "difficulty", "options": [{"option_id", "text", "is_correct"}],
    #  "answer_key", "rubric", "explanation"}
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class QuestionStats(Base):
    __tablename__ = "question_stats"

    question_version_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("question_versions.id", ondelete="CASCADE"), primary_key=True
    )
    exposures: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    answered: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    correct: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    p_value: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    point_biserial: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    avg_seconds: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    calibrated_difficulty: Mapped[str | None] = mapped_column(String(20), nullable=True)
    calibrated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class QuestionEmbedding(Base):
    __tablename__ = "question_embeddings"

    question_version_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("question_versions.id", ondelete="CASCADE"), primary_key=True
    )
    model: Mapped[str] = mapped_column(String(80), primary_key=True)
    vector: Mapped[list[float]] = mapped_column(ARRAY(REAL), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
