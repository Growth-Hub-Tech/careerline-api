"""Learning paths and their items

Expand only: two new tables. Existing advice (subskill_recommendation) is untouched; paths for
results from before this release come from scripts/backfill_learning_paths.py.

Revision ID: e8a3c6f1b2d4
Revises: d7b2e5f9a3c1
Create Date: 2026-12-18 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e8a3c6f1b2d4"
down_revision: Union[str, Sequence[str], None] = "d7b2e5f9a3c1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LEVEL = postgresql.ENUM(
    "BEGINNER", "JUNIOR", "MID", "ADVANCED", name="levelname", create_type=False
)


def upgrade() -> None:
    op.create_table(
        "learning_paths",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "learner_id",
            sa.Integer(),
            sa.ForeignKey("learner.learner_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "skill_id",
            sa.Integer(),
            sa.ForeignKey("skills.skill_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_attempt_id",
            sa.Integer(),
            sa.ForeignKey("test_attempt.attempt_id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("current_level", LEVEL, nullable=False),
        sa.Column("target_level", LEVEL, nullable=False),
        sa.Column("score_at_start", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("reassess_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "reassessment_attempt_id",
            sa.Integer(),
            sa.ForeignKey("test_attempt.attempt_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reassessment_score", sa.Integer(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('active', 'completed', 'superseded')", name="ck_learning_paths_status"
        ),
    )
    op.create_index(
        "ix_learning_paths_learner_skill",
        "learning_paths",
        ["learner_id", "skill_id", "created_at"],
    )
    op.create_index(
        "uq_learning_paths_one_active",
        "learning_paths",
        ["learner_id", "skill_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "learning_path_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "path_id",
            sa.Integer(),
            sa.ForeignKey("learning_paths.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subskill_id",
            sa.Integer(),
            sa.ForeignKey("subskills.subskill_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("score_at_start", sa.Integer(), nullable=False),
        sa.Column(
            "objectives",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "topics", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column(
            "exercises", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column("project", sa.Text(), nullable=False, server_default=""),
        sa.Column("checkpoint", sa.Text(), nullable=False, server_default=""),
        sa.Column("source", sa.String(10), nullable=False, server_default="plain"),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('foundation', 'gap')", name="ck_learning_path_items_kind"),
        sa.CheckConstraint("source IN ('plain', 'ai')", name="ck_learning_path_items_source"),
        sa.UniqueConstraint("path_id", "subskill_id", name="uq_learning_path_items_subskill"),
    )


def downgrade() -> None:
    op.drop_table("learning_path_items")
    op.drop_index("uq_learning_paths_one_active", table_name="learning_paths")
    op.drop_index("ix_learning_paths_learner_skill", table_name="learning_paths")
    op.drop_table("learning_paths")
