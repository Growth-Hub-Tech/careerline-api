"""Payments and credits.

- credit_packs: what credits cost (reference data from seeds/credit_packs.json).
- payments: one Paystack checkout each, pending -> paid | failed | abandoned. A payment's credits
  are added by exactly one credit transaction (credit_transactions.payment_id is unique).
- credit_balances: one row per person, locked while it changes, so the balance and the history
  always agree.
- credit_transactions: every change to a balance (purchase, test_started, refund,
  subscription_grant), with the balance after it.
- paystack_events: every webhook event once (event + Paystack's id), so a retried event is
  recognised and ignored.
- test_prices: what a test costs in credits, per skill (seeds/test_prices.json); a
  skill not listed is free. A test's credits are taken once when it starts (credit transaction
  test_started with its attempt_id) and given back at most once (refund).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base

PAYMENT_STATUSES = ("pending", "paid", "failed", "abandoned", "refunded")
CREDIT_REASONS = (
    "purchase",
    "test_started",
    "refund",
    "subscription_grant",
    "invitation_sent",
    "invitation_refund",
    "ai_used",
    "ai_refund",
    "payment_refunded",
    "starter_grant",
)
CREDIT_KINDS = ("assessment", "ai")
REFUND_STATUSES = ("pending", "processed", "failed")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class CreditPack(Base):
    __tablename__ = "credit_packs"
    __table_args__ = (
        CheckConstraint("credits > 0", name="ck_credit_packs_credits"),
        CheckConstraint("price_amount > 0", name="ck_credit_packs_price"),
        CheckConstraint(_in("kind", CREDIT_KINDS), name="ck_credit_packs_kind"),
    )

    pack_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    credits: Mapped[int] = mapped_column(Integer, nullable=False)
    price_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)  # kobo
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="NGN")
    kind: Mapped[str] = mapped_column(String(20), nullable=False, server_default="assessment")
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(_in("status", PAYMENT_STATUSES), name="ck_payments_status"),
        CheckConstraint(
            "item_type IN ('credit_pack', 'subscription_plan')", name="ck_payments_item_type"
        ),
        Index("ix_payments_learner", "learner_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    reference: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    learner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="CASCADE"), nullable=False
    )
    # bought for this organisation's wallet (by learner_id, one of its owners or admins)
    organisation_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("organisations.id"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False, server_default="paystack")
    failure_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    item_type: Mapped[str] = mapped_column(String(30), nullable=False)
    item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)  # kobo
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    credits: Mapped[int] = mapped_column(Integer, nullable=False)  # added once paid
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pending")
    authorization_url: Mapped[str] = mapped_column(String(500), nullable=False)
    access_code: Mapped[str] = mapped_column(String(100), nullable=False, server_default="")
    callback_url: Mapped[str] = mapped_column(String(500), nullable=False)
    paystack_transaction_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    channel: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # the subscription a paid subscription_plan payment started or renewed
    subscription_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class CreditBalance(Base):
    __tablename__ = "credit_balances"
    __table_args__ = (CheckConstraint("balance >= 0", name="ck_credit_balances_balance"),)

    learner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="CASCADE"), primary_key=True
    )
    balance: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class OrganisationCreditBalance(Base):
    __tablename__ = "organisation_credit_balances"
    __table_args__ = (
        CheckConstraint("balance >= 0", name="ck_organisation_credit_balances_balance"),
        CheckConstraint(_in("kind", CREDIT_KINDS), name="ck_organisation_credit_balances_kind"),
    )

    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(20), primary_key=True)
    balance: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class CreditTransaction(Base):
    __tablename__ = "credit_transactions"
    __table_args__ = (
        CheckConstraint(_in("reason", CREDIT_REASONS), name="ck_credit_transactions_reason"),
        CheckConstraint(_in("kind", CREDIT_KINDS), name="ck_credit_transactions_kind"),
        CheckConstraint("change <> 0", name="ck_credit_transactions_change"),
        CheckConstraint(
            "(learner_id IS NULL) <> (organisation_id IS NULL)",
            name="ck_credit_transactions_one_owner",
        ),
        Index("ix_credit_transactions_learner", "learner_id", "created_at"),
        Index("ix_credit_transactions_organisation", "organisation_id", "created_at"),
        UniqueConstraint("attempt_id", "reason", name="uq_credit_transactions_attempt_reason"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    learner_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="CASCADE"), nullable=True
    )
    organisation_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False, server_default="assessment")
    change: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(30), nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    # a purchase: the payment it came from (one transaction per payment, ever)
    payment_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("payments.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    # a test's charge or refund: one of each per attempt, ever
    attempt_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("test_attempt.attempt_id", ondelete="SET NULL"), nullable=True
    )
    # a change that may be retried (invitation:<id>, ai:<uuid>, refund:<id>, ...): applied once
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True, unique=True)
    # the paid action it was for (usage_prices.usage_key)
    usage_key: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PaystackEvent(Base):
    __tablename__ = "paystack_events"
    __table_args__ = (UniqueConstraint("event", "paystack_id", name="uq_paystack_events_event"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event: Mapped[str] = mapped_column(String(80), nullable=False)
    # Paystack's id of the thing the event is about (data.id); the body's hash when it has none
    paystack_id: Mapped[str] = mapped_column(String(128), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TestPrice(Base):
    __tablename__ = "test_prices"
    __test__ = False  # not a pytest test class
    __table_args__ = (CheckConstraint("price_credits >= 0", name="ck_test_prices_price"),)

    skill_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("skills.skill_id", ondelete="CASCADE"), primary_key=True
    )
    price_credits: Mapped[int] = mapped_column(Integer, nullable=False)


class UsagePrice(Base):
    __tablename__ = "usage_prices"
    __table_args__ = (
        CheckConstraint("credits >= 0", name="ck_usage_prices_credits"),
        CheckConstraint(_in("kind", CREDIT_KINDS), name="ck_usage_prices_kind"),
    )

    usage_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    credits: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False, server_default="")


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    number: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    payment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("payments.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    customer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    customer_email: Mapped[str] = mapped_column(String(200), nullable=False)
    organisation_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    lines: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Refund(Base):
    __tablename__ = "refunds"
    __table_args__ = (
        CheckConstraint(_in("status", REFUND_STATUSES), name="ck_refunds_status"),
        # a payment is refunded whole, once
        Index(
            "uq_refunds_one_per_payment",
            "payment_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'processed')"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    payment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("payments.id", ondelete="CASCADE"), nullable=False
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pending")
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # credits taken back from the wallet, and those already spent (never below zero)
    credits_removed: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    shortfall: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    requested_by_admin_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("platform_admins.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
