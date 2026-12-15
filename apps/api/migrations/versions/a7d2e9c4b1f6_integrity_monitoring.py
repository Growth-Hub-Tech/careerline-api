"""Assessment integrity monitoring: events, attempt status and review, accommodations

Expand only:
- test_attempt and assessment_attempts get the monitoring columns: monitoring_policy,
  monitoring_consent_version, monitoring_consented_at, integrity_status (default clear, with a
  check), warnings_count (default 0), and the review (by, at, outcome, note);
- attempt_integrity_events (one row per event a browser reported);
- assessment_accommodations (one per invitation).

The previous release ignores the new columns and tables; its inserts get the defaults.

Revision ID: a7d2e9c4b1f6
Revises: f5c1a8e2b6d3
Create Date: 2026-12-15 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7d2e9c4b1f6"
down_revision: Union[str, Sequence[str], None] = "f5c1a8e2b6d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATUSES = "integrity_status IN ('clear', 'warned', 'flagged', 'disqualified')"
ATTEMPT_TABLES = {
    "test_attempt": "ck_test_attempt_integrity_status",
    "assessment_attempts": "ck_assessment_attempts_integrity_status",
}


def upgrade() -> None:
    for table, check in ATTEMPT_TABLES.items():
        op.add_column(
            table, sa.Column("monitoring_policy", postgresql.JSONB(), nullable=True)
        )
        op.add_column(
            table, sa.Column("monitoring_consent_version", sa.String(20), nullable=True)
        )
        op.add_column(
            table,
            sa.Column("monitoring_consented_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.add_column(
            table,
            sa.Column(
                "integrity_status", sa.String(20), nullable=False, server_default="clear"
            ),
        )
        op.add_column(
            table,
            sa.Column("warnings_count", sa.Integer(), nullable=False, server_default="0"),
        )
        op.add_column(
            table,
            sa.Column(
                "integrity_reviewed_by",
                sa.Integer(),
                sa.ForeignKey("learner.learner_id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
        op.add_column(
            table,
            sa.Column("integrity_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.add_column(
            table, sa.Column("integrity_review_outcome", sa.String(20), nullable=True)
        )
        op.add_column(table, sa.Column("integrity_review_note", sa.Text(), nullable=True))
        op.create_check_constraint(check, table, STATUSES)

    op.create_table(
        "attempt_integrity_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("attempt_kind", sa.String(10), nullable=False),
        sa.Column("attempt_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(30), nullable=False),
        sa.Column("client_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "server_ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("count_in_attempt", sa.Integer(), nullable=False),
        sa.Column("warning_issued", sa.Boolean(), nullable=False),
        sa.Column("affected_status", sa.Boolean(), nullable=False),
        sa.Column("meta", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint("attempt_kind IN ('test', 'org')", name="ck_integrity_events_kind"),
    )
    op.create_index(
        "ix_integrity_events_attempt",
        "attempt_integrity_events",
        ["attempt_kind", "attempt_id", "id"],
    )

    op.create_table(
        "assessment_accommodations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "invitation_id",
            sa.Integer(),
            sa.ForeignKey("invitations.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("reason_category", sa.String(30), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="requested"),
        sa.Column(
            "granted_overrides",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("response_note", sa.Text(), nullable=True),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "decided_by",
            sa.Integer(),
            sa.ForeignKey("learner.learner_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.CheckConstraint(
            "status IN ('requested', 'granted', 'declined')", name="ck_accommodations_status"
        ),
    )


def downgrade() -> None:
    op.drop_table("assessment_accommodations")
    op.drop_index("ix_integrity_events_attempt", table_name="attempt_integrity_events")
    op.drop_table("attempt_integrity_events")
    for table, check in ATTEMPT_TABLES.items():
        op.drop_constraint(check, table, type_="check")
        for column in (
            "integrity_review_note",
            "integrity_review_outcome",
            "integrity_reviewed_at",
            "integrity_reviewed_by",
            "warnings_count",
            "integrity_status",
            "monitoring_consented_at",
            "monitoring_consent_version",
            "monitoring_policy",
        ):
            op.drop_column(table, column)
