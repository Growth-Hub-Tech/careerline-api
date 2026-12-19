"""Result numbers for organisation results, revocation and the signature scheme

Expand only. shared_results adds the nullable assessment_attempt_id (unique), with a check
that exactly one attempt is set; attempt_id becomes nullable (the previous release always
fills it). It also adds signature_scheme (existing rows: v1), first_public_at (backfilled
from rows public today), revoked_at and revoked_reason.

Revision ID: d7b2e5f9a3c1
Revises: c4f9a2b7d1e3
Create Date: 2026-12-17 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d7b2e5f9a3c1"
down_revision: Union[str, Sequence[str], None] = "c4f9a2b7d1e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "shared_results",
        sa.Column(
            "assessment_attempt_id",
            sa.Integer(),
            sa.ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_unique_constraint(
        "uq_shared_results_assessment_attempt_id", "shared_results", ["assessment_attempt_id"]
    )
    op.alter_column("shared_results", "attempt_id", existing_type=sa.Integer(), nullable=True)
    op.create_check_constraint(
        "ck_shared_results_one_attempt",
        "shared_results",
        "(attempt_id IS NULL) <> (assessment_attempt_id IS NULL)",
    )
    op.add_column(
        "shared_results",
        sa.Column("signature_scheme", sa.String(10), nullable=False, server_default="v1"),
    )
    op.add_column(
        "shared_results", sa.Column("first_public_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "shared_results", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("shared_results", sa.Column("revoked_reason", sa.String(20), nullable=True))
    op.execute(
        "UPDATE shared_results SET first_public_at = updated_at "
        "WHERE is_public AND first_public_at IS NULL"
    )


def downgrade() -> None:
    op.execute("DELETE FROM shared_results WHERE attempt_id IS NULL")
    op.drop_column("shared_results", "revoked_reason")
    op.drop_column("shared_results", "revoked_at")
    op.drop_column("shared_results", "first_public_at")
    op.drop_column("shared_results", "signature_scheme")
    op.drop_constraint("ck_shared_results_one_attempt", "shared_results", type_="check")
    op.alter_column("shared_results", "attempt_id", existing_type=sa.Integer(), nullable=False)
    op.drop_constraint("uq_shared_results_assessment_attempt_id", "shared_results", type_="unique")
    op.drop_column("shared_results", "assessment_attempt_id")
