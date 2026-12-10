"""Organisation assessments, invitation consents and shared results

New tables: assessments, assessment_versions, assessment_questions, assessment_attempts,
invitation_consents, shared_results (and result_number_seq for their numbers).
invitations gains nullable assessment_id, assessment_version_id, opened_at, last_resent_at and
resent_count (default 0). Nothing is dropped or renamed, so the previous release keeps working
and a rollback is a redeploy.

Revision ID: c5d2e8a1f7b3
Revises: 9b3e1d7a4c20
Create Date: 2026-12-10 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c5d2e8a1f7b3"
down_revision: Union[str, Sequence[str], None] = "9b3e1d7a4c20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _now() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "assessments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("organisation_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        _now(),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organisation_id"], ["organisations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["learner.learner_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_assessments_organisation", "assessments", ["organisation_id", "created_at"])

    op.create_table(
        "assessment_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("assessment_id", sa.Integer(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("generation_status", sa.String(length=20), server_default="idle", nullable=False),
        sa.Column("generation_error", sa.String(length=300), nullable=True),
        sa.Column("generation_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        _now(),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('draft', 'approved', 'published', 'retired')",
            name="ck_assessment_versions_status",
        ),
        sa.CheckConstraint(
            "generation_status IN ('idle', 'generating', 'failed')",
            name="ck_assessment_versions_generation",
        ),
        sa.ForeignKeyConstraint(["assessment_id"], ["assessments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["learner.learner_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["approved_by"], ["learner.learner_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("assessment_id", "version_no", name="uq_assessment_versions_number"),
    )
    op.create_index(
        "uq_assessment_versions_published",
        "assessment_versions",
        ["assessment_id"],
        unique=True,
        postgresql_where=sa.text("status = 'published'"),
    )

    op.create_table(
        "assessment_questions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("skill_id", sa.Integer(), nullable=False),
        sa.Column("format", sa.String(length=20), nullable=False),
        sa.Column("difficulty", sa.String(length=10), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("correct", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=10), server_default="manual", nullable=False),
        sa.CheckConstraint(
            "format IN ('single_choice', 'multiple_choice', 'true_false')",
            name="ck_assessment_questions_format",
        ),
        sa.CheckConstraint(
            "difficulty IN ('easy', 'medium', 'hard')", name="ck_assessment_questions_difficulty"
        ),
        sa.ForeignKeyConstraint(["version_id"], ["assessment_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["skill_id"], ["skills.skill_id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_assessment_questions_version", "assessment_questions", ["version_id", "position"]
    )

    op.add_column("invitations", sa.Column("assessment_id", sa.Integer(), nullable=True))
    op.add_column("invitations", sa.Column("assessment_version_id", sa.Integer(), nullable=True))
    op.add_column("invitations", sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "invitations",
        sa.Column("resent_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "invitations", sa.Column("last_resent_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_invitations_assessment_id",
        "invitations",
        "assessments",
        ["assessment_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_invitations_assessment_version_id",
        "invitations",
        "assessment_versions",
        ["assessment_version_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_invitations_assessment", "invitations", ["assessment_id", "sent_at"])
    op.create_index(
        "uq_invitations_assessment_email",
        "invitations",
        ["assessment_id", "email"],
        unique=True,
        postgresql_where=sa.text("assessment_id IS NOT NULL AND status <> 'revoked'"),
    )

    op.create_table(
        "assessment_attempts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("learner_id", sa.Integer(), nullable=False),
        sa.Column("invitation_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="in_progress", nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_by", sa.String(length=20), nullable=True),
        sa.Column(
            "answers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("score", sa.Numeric(5, 2), nullable=True),
        sa.Column("passed", sa.Boolean(), nullable=True),
        sa.Column("skill_scores", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("difficulty_scores", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ai_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint(
            "status IN ('in_progress', 'submitted')", name="ck_assessment_attempts_status"
        ),
        sa.ForeignKeyConstraint(["version_id"], ["assessment_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["learner_id"], ["learner.learner_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invitation_id"], ["invitations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invitation_id"),
    )
    op.create_index(
        "ix_assessment_attempts_version", "assessment_attempts", ["version_id", "status"]
    )
    op.create_index("ix_assessment_attempts_learner", "assessment_attempts", ["learner_id"])

    op.create_table(
        "invitation_consents",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("invitation_id", sa.Integer(), nullable=False),
        sa.Column("learner_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("version", sa.String(length=20), nullable=False),
        sa.Column(
            "accepted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=300), nullable=True),
        sa.CheckConstraint(
            "kind IN ('on_behalf', 'terms', 'monitoring')", name="ck_invitation_consents_kind"
        ),
        sa.ForeignKeyConstraint(["invitation_id"], ["invitations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["learner_id"], ["learner.learner_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "invitation_id", "learner_id", "kind", "version", name="uq_invitation_consents"
        ),
    )

    op.execute("CREATE SEQUENCE IF NOT EXISTS result_number_seq")
    op.create_table(
        "shared_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("result_number", sa.String(length=20), nullable=False),
        sa.Column("attempt_id", sa.Integer(), nullable=False),
        sa.Column("learner_id", sa.Integer(), nullable=False),
        sa.Column("is_public", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("show_score", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("signature", sa.String(length=64), nullable=False),
        _now(),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["attempt_id"], ["test_attempt.attempt_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["learner_id"], ["learner.learner_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("result_number"),
        sa.UniqueConstraint("attempt_id"),
    )


def downgrade() -> None:
    op.drop_table("shared_results")
    op.execute("DROP SEQUENCE IF EXISTS result_number_seq")
    op.drop_table("invitation_consents")
    op.drop_index("ix_assessment_attempts_learner", table_name="assessment_attempts")
    op.drop_index("ix_assessment_attempts_version", table_name="assessment_attempts")
    op.drop_table("assessment_attempts")
    op.drop_index("uq_invitations_assessment_email", table_name="invitations")
    op.drop_index("ix_invitations_assessment", table_name="invitations")
    op.drop_constraint("fk_invitations_assessment_version_id", "invitations", type_="foreignkey")
    op.drop_constraint("fk_invitations_assessment_id", "invitations", type_="foreignkey")
    for column in (
        "last_resent_at",
        "resent_count",
        "opened_at",
        "assessment_version_id",
        "assessment_id",
    ):
        op.drop_column("invitations", column)
    op.drop_index("ix_assessment_questions_version", table_name="assessment_questions")
    op.drop_table("assessment_questions")
    op.drop_index("uq_assessment_versions_published", table_name="assessment_versions")
    op.drop_table("assessment_versions")
    op.drop_index("ix_assessments_organisation", table_name="assessments")
    op.drop_table("assessments")
