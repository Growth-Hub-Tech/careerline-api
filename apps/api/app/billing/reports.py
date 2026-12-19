"""Billing figures and payment lists for the platform admin."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import Date, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing import payments
from app.billing.providers import get_provider
from app.billing.subscriptions import LIVE
from app.models.models import Learner
from app.models.payments import Payment, PaystackEvent, Refund
from app.models.subscriptions import Subscription
from app.schemas.admin_management import AdminPayment, PaymentsHealth
from app.schemas.common import Page

REVENUE_CURRENCY = "NGN"  # every price on sale is in naira
FAILED = ("failed",)
HEALTH_WINDOW = timedelta(hours=24)


@dataclass
class BillingStats:
    revenue: int = 0  # kobo, paid and not refunded
    succeeded: int = 0
    failed: int = 0
    active_subscriptions: int = 0
    revenue_by_day: dict[date, int] = field(default_factory=dict)


async def stats(db: AsyncSession, since: date, until: date) -> BillingStats:
    out = BillingStats()
    paid_day = cast(Payment.paid_at, Date)
    rows = await db.execute(
        select(paid_day, func.count(), func.coalesce(func.sum(Payment.amount), 0))
        .where(
            Payment.status == "paid",
            Payment.currency == REVENUE_CURRENCY,
            paid_day >= since,
            paid_day <= until,
        )
        .group_by(paid_day)
    )
    for day, count, amount in rows:
        out.revenue_by_day[day] = int(amount)
        out.succeeded += int(count)
    out.revenue = sum(out.revenue_by_day.values())
    created_day = cast(Payment.created_at, Date)
    out.failed = int(
        await db.scalar(
            select(func.count()).where(
                Payment.status.in_(FAILED), created_day >= since, created_day <= until
            )
        )
        or 0
    )
    out.active_subscriptions = int(
        await db.scalar(
            select(func.count())
            .select_from(Subscription)
            .where(Subscription.status.in_(LIVE), Subscription.current_period_end > func.now())
        )
        or 0
    )
    return out


async def admin_payments(
    db: AsyncSession, status: str | None, q: str | None, limit: int, offset: int
) -> Page[AdminPayment]:
    """Every payment, newest first; q matches the reference or the payer's email."""
    query = select(Payment, Learner.email).join(Learner, Learner.learner_id == Payment.learner_id)
    if status:
        query = query.where(Payment.status == status)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(Payment.reference.ilike(pattern), Learner.email.ilike(pattern)))
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = (
        await db.execute(
            query.order_by(Payment.created_at.desc(), Payment.id.desc()).limit(limit).offset(offset)
        )
    ).all()
    ids = [payment.id for payment, _ in rows]
    numbers = await payments.invoice_numbers(db, ids)
    refund_rows = await db.execute(
        select(Refund.payment_id, Refund.status)
        .where(Refund.payment_id.in_(ids))
        .order_by(Refund.created_at)
    )
    refunds = dict(refund_rows.tuples().all())  # the latest refund of each payment wins
    return Page[AdminPayment](
        items=[
            AdminPayment(
                **payments.payment_out(payment, numbers.get(payment.id)).model_dump(),
                learner_id=payment.learner_id,
                learner_email=email,
                refund_status=refunds.get(payment.id),
            )
            for payment, email in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


async def health(db: AsyncSession) -> PaymentsHealth:
    since = datetime.now(UTC) - HEALTH_WINDOW
    stale = datetime.now(UTC) - timedelta(minutes=payments.PAYMENT_ABANDON_MINUTES)
    return PaymentsHealth(
        configured=get_provider().configured(),
        last_webhook_at=await db.scalar(select(func.max(PaystackEvent.received_at))),
        failed_24h=int(
            await db.scalar(
                select(func.count()).where(Payment.status.in_(FAILED), Payment.created_at >= since)
            )
            or 0
        ),
        pending_over_an_hour=int(
            await db.scalar(
                select(func.count()).where(Payment.status == "pending", Payment.created_at < stale)
            )
            or 0
        ),
    )
