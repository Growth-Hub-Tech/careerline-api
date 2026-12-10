"""Organisation profiles, unique organisation names, the viewer role, account kind, referrals

Expand only; the previous release keeps working on this schema:
- organisations: name_normalized (unique), description, website, contact_email, country and
  suspended_at, all nullable. name_normalized is filled for every existing organisation; if two
  already share a normalised name the migration stops and lists them (nothing is renamed).
- organisation_members.role may also be 'viewer' (read-only).
- learner.account_kind: 'individual' (default) or 'organisation'; members of an organisation
  are backfilled to 'organisation'.
- referrals: new, empty.

Revision ID: 2c219a338d5b
Revises: 860fc69a50bb
Create Date: 2026-12-09 15:00:00.000000

"""

import re
import unicodedata
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2c219a338d5b"
down_revision: Union[str, Sequence[str], None] = "860fc69a50bb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# A frozen copy of app/organisations/profile.normalise_organisation_name as of this migration
def _normalise(name: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", name)).strip().casefold()


def upgrade() -> None:
    """Upgrade schema."""
    for column in (
        sa.Column("name_normalized", sa.String(length=160), nullable=True),
        sa.Column("description", sa.String(length=1000), nullable=True),
        sa.Column("website", sa.String(length=200), nullable=True),
        sa.Column("contact_email", sa.String(length=100), nullable=True),
        sa.Column("country", sa.String(length=80), nullable=True),
        sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True),
    ):
        op.add_column("organisations", column)

    conn = op.get_bind()
    by_name: dict[str, list[tuple[int, str]]] = {}
    for org_id, name in conn.execute(sa.text("SELECT id, name FROM organisations ORDER BY id")):
        by_name.setdefault(_normalise(name), []).append((org_id, name))
    duplicates = {key: rows for key, rows in by_name.items() if len(rows) > 1}
    if duplicates:
        listed = "; ".join(
            ", ".join(f"{org_id} {name!r}" for org_id, name in rows) for rows in duplicates.values()
        )
        raise RuntimeError(
            "Organisations share a name (ignoring case, spacing and Unicode form). Rename them, "
            f"then run the migration again: {listed}"
        )
    for key, rows in by_name.items():
        conn.execute(
            sa.text("UPDATE organisations SET name_normalized = :key WHERE id = :id"),
            {"key": key, "id": rows[0][0]},
        )
    op.create_unique_constraint(
        "organisations_name_normalized_key", "organisations", ["name_normalized"]
    )

    op.drop_constraint("ck_organisation_members_role", "organisation_members", type_="check")
    op.create_check_constraint(
        "ck_organisation_members_role",
        "organisation_members",
        "role IN ('owner', 'admin', 'recruiter', 'viewer')",
    )

    op.add_column(
        "learner",
        sa.Column(
            "account_kind",
            sa.String(length=20),
            server_default=sa.text("'individual'"),
            nullable=False,
        ),
    )
    op.execute(
        "UPDATE learner SET account_kind = 'organisation' "
        "WHERE learner_id IN (SELECT learner_id FROM organisation_members)"
    )

    op.create_table(
        "referrals",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("referrer_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("invited_email", sa.String(length=100), nullable=True),
        sa.Column("signed_up_learner_id", sa.Integer(), nullable=True),
        sa.Column("signed_up_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["referrer_id"], ["learner.learner_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["signed_up_learner_id"], ["learner.learner_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="referrals_code_key"),
        sa.UniqueConstraint("signed_up_learner_id", name="referrals_signed_up_learner_id_key"),
    )
    op.create_index("ix_referrals_referrer_id", "referrals", ["referrer_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_referrals_referrer_id", table_name="referrals")
    op.drop_table("referrals")
    op.drop_column("learner", "account_kind")
    op.execute("DELETE FROM organisation_members WHERE role = 'viewer'")
    op.drop_constraint("ck_organisation_members_role", "organisation_members", type_="check")
    op.create_check_constraint(
        "ck_organisation_members_role",
        "organisation_members",
        "role IN ('owner', 'admin', 'recruiter')",
    )
    op.drop_constraint("organisations_name_normalized_key", "organisations", type_="unique")
    for column in (
        "suspended_at",
        "country",
        "contact_email",
        "website",
        "description",
        "name_normalized",
    ):
        op.drop_column("organisations", column)
