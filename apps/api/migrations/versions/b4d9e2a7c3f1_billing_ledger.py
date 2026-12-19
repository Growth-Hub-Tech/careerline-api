"""Billing in one ledger: organisation wallets, usage prices, invoices and refunds

Expand only:
- credit_transactions gains organisation_id, kind, idempotency_key and usage_key; learner_id
  becomes nullable with a check that exactly one owner is set. A trigger makes the ledger
  append-only: value columns never change and rows go only when their owner is deleted.
- payments gains organisation_id, provider and failure_reason, and the status 'refunded'.
- credit_packs.kind, subscription_plans.ai_credits_per_interval and .entitlements.
- New tables organisation_credit_balances, usage_prices, invoices and refunds.

Backfills (idempotent): an invoice for every paid payment, and the starter grant for every
existing organisation, so no organisation is stuck at zero on release.

Revision ID: b4d9e2a7c3f1
Revises: e8a3c6f1b2d4
Create Date: 2026-12-18 14:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b4d9e2a7c3f1"
down_revision: Union[str, Sequence[str], None] = "e8a3c6f1b2d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Frozen copies: a migration never follows later edits of the app's constants.
OLD_REASONS = "reason IN ('purchase', 'test_started', 'refund', 'subscription_grant')"
REASONS = (
    "reason IN ('purchase', 'test_started', 'refund', 'subscription_grant', 'invitation_sent', "
    "'invitation_refund', 'ai_used', 'ai_refund', 'payment_refunded', 'starter_grant')"
)
OLD_PAYMENT_STATUSES = "status IN ('pending', 'paid', 'failed', 'abandoned')"
PAYMENT_STATUSES = "status IN ('pending', 'paid', 'failed', 'abandoned', 'refunded')"
KINDS = "kind IN ('assessment', 'ai')"
STARTER_GRANTS = {"assessment": 5, "ai": 10}

LEDGER_GUARD = """
CREATE FUNCTION credit_transactions_append_only() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        -- only the cascade from deleting the owner (depth > 1) may remove ledger rows
        IF pg_trigger_depth() > 1 THEN
            RETURN OLD;
        END IF;
        RAISE EXCEPTION 'credit_transactions is append-only: rows cannot be deleted';
    END IF;
    -- payment_id and attempt_id may be cleared (ON DELETE SET NULL); nothing else changes
    IF (NEW.learner_id, NEW.organisation_id, NEW.kind, NEW.change, NEW.reason,
        NEW.balance_after, NEW.idempotency_key, NEW.usage_key, NEW.created_at)
       IS DISTINCT FROM
       (OLD.learner_id, OLD.organisation_id, OLD.kind, OLD.change, OLD.reason,
        OLD.balance_after, OLD.idempotency_key, OLD.usage_key, OLD.created_at) THEN
        RAISE EXCEPTION 'credit_transactions is append-only: entries cannot be changed';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER credit_transactions_append_only
BEFORE UPDATE OR DELETE ON credit_transactions
FOR EACH ROW EXECUTE FUNCTION credit_transactions_append_only();
"""


def upgrade() -> None:
    # ---- the ledger ----
    op.add_column("credit_transactions", sa.Column("organisation_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "credit_transactions_organisation_id_fkey",
        "credit_transactions",
        "organisations",
        ["organisation_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.add_column(
        "credit_transactions",
        sa.Column("kind", sa.String(20), nullable=False, server_default="assessment"),
    )
    op.add_column(
        "credit_transactions", sa.Column("idempotency_key", sa.String(120), nullable=True)
    )
    op.create_unique_constraint(
        "credit_transactions_idempotency_key_key", "credit_transactions", ["idempotency_key"]
    )
    op.add_column("credit_transactions", sa.Column("usage_key", sa.String(60), nullable=True))
    op.alter_column("credit_transactions", "learner_id", nullable=True)
    op.drop_constraint("ck_credit_transactions_reason", "credit_transactions", type_="check")
    op.create_check_constraint("ck_credit_transactions_reason", "credit_transactions", REASONS)
    op.create_check_constraint("ck_credit_transactions_kind", "credit_transactions", KINDS)
    op.create_check_constraint(
        "ck_credit_transactions_one_owner",
        "credit_transactions",
        "(learner_id IS NULL) <> (organisation_id IS NULL)",
    )
    op.create_index(
        "ix_credit_transactions_organisation",
        "credit_transactions",
        ["organisation_id", "created_at"],
    )
    op.execute(LEDGER_GUARD)

    op.create_table(
        "organisation_credit_balances",
        sa.Column(
            "organisation_id",
            sa.Integer(),
            sa.ForeignKey("organisations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("kind", sa.String(20), primary_key=True),
        sa.Column("balance", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("balance >= 0", name="ck_organisation_credit_balances_balance"),
        sa.CheckConstraint(KINDS, name="ck_organisation_credit_balances_kind"),
    )

    # ---- payments and the catalogue ----
    op.add_column("payments", sa.Column("organisation_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "payments_organisation_id_fkey", "payments", "organisations", ["organisation_id"], ["id"]
    )
    op.add_column(
        "payments", sa.Column("provider", sa.String(20), nullable=False, server_default="paystack")
    )
    op.add_column("payments", sa.Column("failure_reason", sa.String(200), nullable=True))
    op.drop_constraint("ck_payments_status", "payments", type_="check")
    op.create_check_constraint("ck_payments_status", "payments", PAYMENT_STATUSES)

    op.add_column(
        "credit_packs",
        sa.Column("kind", sa.String(20), nullable=False, server_default="assessment"),
    )
    op.create_check_constraint("ck_credit_packs_kind", "credit_packs", KINDS)
    op.add_column(
        "subscription_plans",
        sa.Column("ai_credits_per_interval", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "subscription_plans",
        sa.Column(
            "entitlements",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )

    op.create_table(
        "usage_prices",
        sa.Column("usage_key", sa.String(60), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(200), nullable=False, server_default=""),
        sa.CheckConstraint("credits >= 0", name="ck_usage_prices_credits"),
        sa.CheckConstraint(KINDS, name="ck_usage_prices_kind"),
    )

    op.create_table(
        "invoices",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("number", sa.String(30), nullable=False, unique=True),
        sa.Column(
            "payment_id",
            sa.BigInteger(),
            sa.ForeignKey("payments.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("customer_name", sa.String(200), nullable=False),
        sa.Column("customer_email", sa.String(200), nullable=False),
        sa.Column("organisation_name", sa.String(200), nullable=True),
        sa.Column("lines", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column(
            "issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.execute("CREATE SEQUENCE invoice_number_seq")

    op.create_table(
        "refunds",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "payment_id",
            sa.BigInteger(),
            sa.ForeignKey("payments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("provider_reference", sa.String(64), nullable=True),
        sa.Column("credits_removed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("shortfall", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "requested_by_admin_id",
            sa.Integer(),
            sa.ForeignKey("platform_admins.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'processed', 'failed')", name="ck_refunds_status"
        ),
    )
    op.create_index(
        "uq_refunds_one_per_payment",
        "refunds",
        ["payment_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'processed')"),
    )

    # ---- backfills ----
    # an invoice for every paid payment, numbered in payment order
    op.execute(
        """
        INSERT INTO invoices (number, payment_id, customer_name, customer_email,
                              organisation_name, lines, amount, currency, issued_at)
        SELECT 'CL-' || EXTRACT(YEAR FROM COALESCE(p.paid_at, p.created_at))::int || '-'
                   || LPAD(nextval('invoice_number_seq')::text, 6, '0'),
               p.id, COALESCE(l.full_name, ''), COALESCE(l.email, ''), o.name,
               jsonb_build_array(jsonb_build_object(
                   'description', p.description, 'quantity', 1,
                   'amount', p.amount, 'currency', p.currency)),
               p.amount, p.currency, COALESCE(p.paid_at, p.created_at)
        FROM (SELECT * FROM payments WHERE status = 'paid' ORDER BY id) p
        JOIN learner l ON l.learner_id = p.learner_id
        LEFT JOIN organisations o ON o.id = p.organisation_id
        WHERE NOT EXISTS (SELECT 1 FROM invoices i WHERE i.payment_id = p.id)
        """
    )
    # the starter grant for every organisation that has not had it
    for kind, credits in STARTER_GRANTS.items():
        params = {"kind": kind, "credits": credits}
        op.execute(
            sa.text(
                """
                INSERT INTO organisation_credit_balances (organisation_id, kind, balance)
                SELECT o.id, :kind, :credits FROM organisations o
                WHERE NOT EXISTS (
                    SELECT 1 FROM credit_transactions t
                    WHERE t.idempotency_key = 'starter:org:' || o.id || ':' || :kind)
                ON CONFLICT (organisation_id, kind)
                DO UPDATE SET balance = organisation_credit_balances.balance + EXCLUDED.balance
                """
            ).bindparams(**params)
        )
        op.execute(
            sa.text(
                """
                INSERT INTO credit_transactions (organisation_id, kind, change, reason,
                                                 balance_after, idempotency_key)
                SELECT b.organisation_id, :kind, :credits, 'starter_grant', b.balance,
                       'starter:org:' || b.organisation_id || ':' || :kind
                FROM organisation_credit_balances b
                WHERE b.kind = :kind
                ON CONFLICT (idempotency_key) DO NOTHING
                """
            ).bindparams(**params)
        )


def downgrade() -> None:
    op.drop_index("uq_refunds_one_per_payment", table_name="refunds")
    op.drop_table("refunds")
    op.execute("DROP SEQUENCE invoice_number_seq")
    op.drop_table("invoices")
    op.drop_table("usage_prices")
    op.drop_column("subscription_plans", "entitlements")
    op.drop_column("subscription_plans", "ai_credits_per_interval")
    op.drop_constraint("ck_credit_packs_kind", "credit_packs", type_="check")
    op.execute("DELETE FROM credit_packs WHERE kind <> 'assessment'")
    op.drop_column("credit_packs", "kind")

    op.execute("UPDATE payments SET status = 'paid' WHERE status = 'refunded'")
    op.drop_constraint("ck_payments_status", "payments", type_="check")
    op.create_check_constraint("ck_payments_status", "payments", OLD_PAYMENT_STATUSES)
    op.drop_column("payments", "failure_reason")
    op.drop_column("payments", "provider")
    op.drop_constraint("payments_organisation_id_fkey", "payments", type_="foreignkey")
    op.drop_column("payments", "organisation_id")

    op.drop_table("organisation_credit_balances")
    op.execute("DROP TRIGGER credit_transactions_append_only ON credit_transactions")
    op.execute("DROP FUNCTION credit_transactions_append_only()")
    op.execute(
        "DELETE FROM credit_transactions WHERE organisation_id IS NOT NULL "
        "OR reason NOT IN ('purchase', 'test_started', 'refund', 'subscription_grant')"
    )
    op.drop_index("ix_credit_transactions_organisation", table_name="credit_transactions")
    op.drop_constraint("ck_credit_transactions_one_owner", "credit_transactions", type_="check")
    op.drop_constraint("ck_credit_transactions_kind", "credit_transactions", type_="check")
    op.drop_constraint("ck_credit_transactions_reason", "credit_transactions", type_="check")
    op.create_check_constraint("ck_credit_transactions_reason", "credit_transactions", OLD_REASONS)
    op.alter_column("credit_transactions", "learner_id", nullable=False)
    op.drop_column("credit_transactions", "usage_key")
    op.drop_constraint(
        "credit_transactions_idempotency_key_key", "credit_transactions", type_="unique"
    )
    op.drop_column("credit_transactions", "idempotency_key")
    op.drop_column("credit_transactions", "kind")
    op.drop_constraint(
        "credit_transactions_organisation_id_fkey", "credit_transactions", type_="foreignkey"
    )
    op.drop_column("credit_transactions", "organisation_id")
