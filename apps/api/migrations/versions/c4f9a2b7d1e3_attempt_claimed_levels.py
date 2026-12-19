"""The level a candidate claims per skill

Expand only: the nullable column assessment_attempts.claimed_levels. The previous release
does not read it.

Revision ID: c4f9a2b7d1e3
Revises: b3e8f1a2c4d5
Create Date: 2026-12-17 14:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c4f9a2b7d1e3"
down_revision: Union[str, Sequence[str], None] = "b3e8f1a2c4d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assessment_attempts",
        sa.Column("claimed_levels", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("assessment_attempts", "claimed_levels")
