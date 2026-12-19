"""AI tables: configuration, prices, budgets, alerts and usage. Only app/ai/ writes them.

The provider's key lives only in the server's environment (OPENAI_API_KEY), never in a table.
ai_providers and the provider_id columns are no longer used; they stay because migrations only
add (a rollback to the previous release still finds them).
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base

PROVIDER_KINDS = ("openai", "compatible")
PROVIDER_STATUSES = ("unverified", "verified", "failed")
BUDGET_SCOPES = ("platform", "organisation", "user", "task")
BUDGET_PERIODS = ("day", "month")
USAGE_STATUSES = ("ok", "failed", "rejected", "refused_budget", "timeout", "unavailable")


class AIProvider(Base):
    """No longer used (keys live only in the server's environment); kept for the previous release."""

    __tablename__ = "ai_providers"
    __table_args__ = (
        CheckConstraint("kind IN ('openai', 'compatible')", name="ck_ai_providers_kind"),
        CheckConstraint(
            "status IN ('unverified', 'verified', 'failed')", name="ck_ai_providers_status"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    # Only for kind compatible (OpenAI itself uses the SDK's address)
    base_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    api_key_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    # Shown to the admin so they can tell keys apart; the rest of the key is never shown
    key_last4: Mapped[str] = mapped_column(String(4), nullable=False)
    # {"json_schema": bool, "streaming": bool, "embeddings": bool}
    capabilities: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="unverified")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AIConfig(Base):
    """The platform's AI settings: one row (id 1)."""

    __tablename__ = "ai_config"
    __table_args__ = (CheckConstraint("id = 1", name="ck_ai_config_single_row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, server_default="1")
    active_provider_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True
    )
    default_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    fallback_provider_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True
    )
    fallback_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AITaskSetting(Base):
    """An admin's choice for one task; anything left empty uses the platform's setting."""

    __tablename__ = "ai_task_settings"

    task_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    provider_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True
    )
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    temperature: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    max_output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AIModelPrice(Base):
    """Price per million tokens. provider_id null: OpenAI's list price, for every OpenAI provider."""

    __tablename__ = "ai_model_prices"
    __table_args__ = (Index("ix_ai_model_prices_lookup", "model", "provider_id", "effective_from"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_providers.id", ondelete="CASCADE"), nullable=True
    )
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    input_per_mtok: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    output_per_mtok: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AIBudget(Base):
    """A spending limit for one scope and period, with the percentages that raise an alert."""

    __tablename__ = "ai_budgets"
    __table_args__ = (
        CheckConstraint(
            "scope IN ('platform', 'organisation', 'user', 'task')", name="ck_ai_budgets_scope"
        ),
        CheckConstraint("period IN ('day', 'month')", name="ck_ai_budgets_period"),
        CheckConstraint(
            "limit_usd IS NOT NULL OR limit_tokens IS NOT NULL", name="ck_ai_budgets_has_limit"
        ),
        # The platform has no scope_ref; the others name an organisation, learner or task key
        CheckConstraint(
            "(scope = 'platform') = (scope_ref IS NULL)", name="ck_ai_budgets_scope_ref"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(String(20), nullable=False)
    scope_ref: Mapped[str | None] = mapped_column(String(60), nullable=True)
    period: Mapped[str] = mapped_column(String(10), nullable=False)
    limit_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    limit_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    alert_percents: Mapped[list[int]] = mapped_column(
        ARRAY(Integer), nullable=False, server_default=text("'{80,100}'")
    )
    # true: calls that would go over the limit are refused; false: only alerts
    hard_stop: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AIAlert(Base):
    """A budget passing one of its alert percentages, once per period."""

    __tablename__ = "ai_alerts"
    __table_args__ = (
        UniqueConstraint("budget_id", "period_start", "percent", name="uq_ai_alerts_once"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    budget_id: Mapped[int] = mapped_column(
        ForeignKey("ai_budgets.id", ondelete="CASCADE"), nullable=False
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    percent: Mapped[int] = mapped_column(Integer, nullable=False)
    spent_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    spent_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AIUsage(Base):
    """One row per AI call, whatever happened: answered, failed, rejected or refused."""

    __tablename__ = "ai_usage"
    __table_args__ = (
        Index("ix_ai_usage_created_at", "created_at"),
        Index("ix_ai_usage_organisation", "organisation_id", "created_at"),
        Index("ix_ai_usage_learner", "learner_id", "created_at"),
        Index("ix_ai_usage_task", "task_key", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # No foreign keys: a usage record outlives the provider, organisation or learner it names
    provider_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider: Mapped[str | None] = mapped_column(String(80), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    task_key: Mapped[str] = mapped_column(String(60), nullable=False)
    prompt_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    feature: Mapped[str | None] = mapped_column(String(60), nullable=True)
    organisation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    learner_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    assessment_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    attempt_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    # Null when the model has no price on record
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retries: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    fallback_used: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
