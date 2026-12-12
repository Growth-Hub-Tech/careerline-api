"""Central AI: providers, configuration, prices, budgets, alerts and usage

New tables only: ai_providers, ai_config, ai_task_settings, ai_model_prices, ai_budgets,
ai_alerts, ai_usage. Nothing is dropped or renamed, so the previous release keeps working and a
rollback is a redeploy.

Seeded (all editable in the admin area):
- OpenAI's list prices for the models CareerLine uses (USD per million tokens, Dec 2026);
- learning_path and distractor_rewrite on gpt-4o, the model they used before;
- a platform budget of 100 USD a month (alerts at 50, 80 and 100%, refusing calls past it), so
  AI spending is never unlimited by accident.

Revision ID: d1a7c3e9f402
Revises: c5d2e8a1f7b3
Create Date: 2026-12-12 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d1a7c3e9f402"
down_revision: Union[str, Sequence[str], None] = "c5d2e8a1f7b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PRICES = [
    ("gpt-4o-mini", "0.15", "0.60"),
    ("gpt-4o", "2.50", "10.00"),
    ("gpt-4.1", "2.00", "8.00"),
    ("gpt-4.1-mini", "0.40", "1.60"),
    ("gpt-4.1-nano", "0.10", "0.40"),
    ("text-embedding-3-small", "0.02", "0"),
    ("text-embedding-3-large", "0.13", "0"),
]


def _ts(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=None if nullable else sa.text("now()"),
        nullable=nullable,
    )


def upgrade() -> None:
    op.create_table(
        "ai_providers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("base_url", sa.String(length=300), nullable=True),
        sa.Column("api_key_encrypted", sa.Text(), nullable=False),
        sa.Column("key_last4", sa.String(length=4), nullable=False),
        sa.Column(
            "capabilities",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), server_default="unverified", nullable=False),
        _ts("verified_at", nullable=True),
        sa.Column("last_error", sa.String(length=300), nullable=True),
        _ts("created_at"),
        _ts("updated_at"),
        sa.CheckConstraint("kind IN ('openai', 'compatible')", name="ck_ai_providers_kind"),
        sa.CheckConstraint(
            "status IN ('unverified', 'verified', 'failed')", name="ck_ai_providers_status"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "ai_config",
        sa.Column("id", sa.Integer(), server_default="1", nullable=False),
        sa.Column("active_provider_id", sa.Integer(), nullable=True),
        sa.Column("default_model", sa.String(length=100), nullable=True),
        sa.Column("embedding_model", sa.String(length=100), nullable=True),
        sa.Column("fallback_provider_id", sa.Integer(), nullable=True),
        sa.Column("fallback_model", sa.String(length=100), nullable=True),
        _ts("updated_at"),
        sa.CheckConstraint("id = 1", name="ck_ai_config_single_row"),
        sa.ForeignKeyConstraint(["active_provider_id"], ["ai_providers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["fallback_provider_id"], ["ai_providers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "ai_task_settings",
        sa.Column("task_key", sa.String(length=60), nullable=False),
        sa.Column("provider_id", sa.Integer(), nullable=True),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("temperature", sa.Numeric(precision=3, scale=2), nullable=True),
        sa.Column("max_output_tokens", sa.Integer(), nullable=True),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        _ts("updated_at"),
        sa.ForeignKeyConstraint(["provider_id"], ["ai_providers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("task_key"),
    )
    op.create_table(
        "ai_model_prices",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("provider_id", sa.Integer(), nullable=True),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("input_per_mtok", sa.Numeric(precision=12, scale=6), nullable=False),
        sa.Column("output_per_mtok", sa.Numeric(precision=12, scale=6), nullable=False),
        _ts("effective_from"),
        sa.ForeignKeyConstraint(["provider_id"], ["ai_providers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ai_model_prices_lookup", "ai_model_prices", ["model", "provider_id", "effective_from"]
    )
    op.create_table(
        "ai_budgets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("scope", sa.String(length=20), nullable=False),
        sa.Column("scope_ref", sa.String(length=60), nullable=True),
        sa.Column("period", sa.String(length=10), nullable=False),
        sa.Column("limit_usd", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column("limit_tokens", sa.BigInteger(), nullable=True),
        sa.Column(
            "alert_percents",
            postgresql.ARRAY(sa.Integer()),
            server_default=sa.text("'{80,100}'"),
            nullable=False,
        ),
        sa.Column("hard_stop", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        _ts("created_at"),
        _ts("updated_at"),
        sa.CheckConstraint(
            "scope IN ('platform', 'organisation', 'user', 'task')", name="ck_ai_budgets_scope"
        ),
        sa.CheckConstraint("period IN ('day', 'month')", name="ck_ai_budgets_period"),
        sa.CheckConstraint(
            "limit_usd IS NOT NULL OR limit_tokens IS NOT NULL", name="ck_ai_budgets_has_limit"
        ),
        sa.CheckConstraint(
            "(scope = 'platform') = (scope_ref IS NULL)", name="ck_ai_budgets_scope_ref"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "ai_alerts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("budget_id", sa.Integer(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("percent", sa.Integer(), nullable=False),
        sa.Column("spent_usd", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column("spent_tokens", sa.BigInteger(), nullable=True),
        _ts("created_at"),
        sa.ForeignKeyConstraint(["budget_id"], ["ai_budgets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("budget_id", "period_start", "percent", name="uq_ai_alerts_once"),
    )
    op.create_table(
        "ai_usage",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        _ts("created_at"),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("provider_id", sa.Integer(), nullable=True),
        sa.Column("provider", sa.String(length=80), nullable=True),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("task_key", sa.String(length=60), nullable=False),
        sa.Column("prompt_version", sa.String(length=20), nullable=True),
        sa.Column("feature", sa.String(length=60), nullable=True),
        sa.Column("organisation_id", sa.Integer(), nullable=True),
        sa.Column("learner_id", sa.Integer(), nullable=True),
        sa.Column("assessment_id", sa.Integer(), nullable=True),
        sa.Column("attempt_id", sa.Integer(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("output_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("estimated_cost_usd", sa.Numeric(precision=12, scale=6), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error_code", sa.String(length=60), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("retries", sa.Integer(), server_default="0", nullable=False),
        sa.Column("fallback_used", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_usage_created_at", "ai_usage", ["created_at"])
    op.create_index("ix_ai_usage_organisation", "ai_usage", ["organisation_id", "created_at"])
    op.create_index("ix_ai_usage_learner", "ai_usage", ["learner_id", "created_at"])
    op.create_index("ix_ai_usage_task", "ai_usage", ["task_key", "created_at"])

    prices = sa.table(
        "ai_model_prices",
        sa.column("model", sa.String),
        sa.column("input_per_mtok", sa.Numeric),
        sa.column("output_per_mtok", sa.Numeric),
    )
    op.bulk_insert(
        prices,
        [{"model": m, "input_per_mtok": i, "output_per_mtok": o} for m, i, o in PRICES],
    )
    op.execute(
        "INSERT INTO ai_task_settings (task_key, model) VALUES "
        "('learning_path', 'gpt-4o'), ('distractor_rewrite', 'gpt-4o') "
        "ON CONFLICT (task_key) DO NOTHING"
    )
    op.execute(
        "INSERT INTO ai_budgets (scope, period, limit_usd, alert_percents, hard_stop) "
        "VALUES ('platform', 'month', 100, '{50,80,100}', true)"
    )


def downgrade() -> None:
    op.drop_table("ai_usage")
    op.drop_table("ai_alerts")
    op.drop_table("ai_budgets")
    op.drop_index("ix_ai_model_prices_lookup", table_name="ai_model_prices")
    op.drop_table("ai_model_prices")
    op.drop_table("ai_task_settings")
    op.drop_table("ai_config")
    op.drop_table("ai_providers")
