"""Admin management: suspending people and deleting organisations

Expand only: nullable learner.suspended_at and organisations.deleted_at.

Revision ID: c7e1f4a9d2b6
Revises: b4d9e2a7c3f1
Create Date: 2026-12-18 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c7e1f4a9d2b6"
down_revision: Union[str, Sequence[str], None] = "b4d9e2a7c3f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("learner", sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "organisations", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("organisations", "deleted_at")
    op.drop_column("learner", "suspended_at")
