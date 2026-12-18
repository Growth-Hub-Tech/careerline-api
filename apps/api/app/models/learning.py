"""Learning paths (app/learning owns these).

- learning_paths: one per finished skill test that found weaknesses (source_attempt_id). The
  level it measured, the level the learner is aiming for, and when to test again. A later test
  in the same skill is its reassessment: the path is then completed (every item done) or
  superseded, and the new test starts a new path.
- learning_path_items: one per weak subskill of that test, never a free-standing course. kind
  foundation: so weak the basics come first; gap: weak but not at the basics. The content is
  plain at first and replaced by the AI's (source ai) when the learning_path task answers.
"""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base
from app.models.models import LevelName, pg_enum

PATH_STATUSES = ("active", "completed", "superseded")
ITEM_KINDS = ("foundation", "gap")
ITEM_SOURCES = ("plain", "ai")


class LearningPath(Base):
    __tablename__ = "learning_paths"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'completed', 'superseded')", name="ck_learning_paths_status"
        ),
        Index("ix_learning_paths_learner_skill", "learner_id", "skill_id", "created_at"),
        # at most one active path per person and skill
        Index(
            "uq_learning_paths_one_active",
            "learner_id",
            "skill_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="CASCADE"), nullable=False
    )
    skill_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("skills.skill_id", ondelete="CASCADE"), nullable=False
    )
    source_attempt_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("test_attempt.attempt_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    current_level: Mapped[LevelName] = mapped_column(
        pg_enum(LevelName, "levelname"), nullable=False
    )
    target_level: Mapped[LevelName] = mapped_column(pg_enum(LevelName, "levelname"), nullable=False)
    score_at_start: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")
    reassess_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reassessment_attempt_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("test_attempt.attempt_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reassessment_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LearningPathItem(Base):
    __tablename__ = "learning_path_items"
    __table_args__ = (
        CheckConstraint("kind IN ('foundation', 'gap')", name="ck_learning_path_items_kind"),
        CheckConstraint("source IN ('plain', 'ai')", name="ck_learning_path_items_source"),
        UniqueConstraint("path_id", "subskill_id", name="uq_learning_path_items_subskill"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    path_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("learning_paths.id", ondelete="CASCADE"), nullable=False
    )
    subskill_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subskills.subskill_id", ondelete="CASCADE"), nullable=False
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    score_at_start: Mapped[int] = mapped_column(Integer, nullable=False)
    objectives: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    topics: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    exercises: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    project: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    checkpoint: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    source: Mapped[str] = mapped_column(String(10), nullable=False, server_default="plain")
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
