"""Subscriptions.

Plans come from seeds/subscription_plans.json. Subscribing is a provider checkout of item_type
subscription_plan (POST /subscriptions, POST /payments/checkout or an organisation's billing
checkout): payments.settle() calls activate() once the provider has the money, in the same
transaction, so a plan starts exactly once per payment. Each paid period adds the plan's credits
(reason subscription_grant): an organisation plan's to the organisation's wallet (assessment and
AI credits), any other plan's to the person.

Who can buy what: an individual plan, anyone; a recruiter plan, someone with an organisation
account (owner, admin or recruiter); an organisation plan, an organisation's owner or admin, and
one per organisation. A person has one live plan at a time (active or past_due).

The period: monthly plans run to the same day next month, yearly ones to the same day next
year. Cancelling (cancel_at_period_end) keeps the plan until the period ends. A period that ends
without being paid again is past_due for SUBSCRIPTION_GRACE_DAYS, then cancelled. The status is
brought up to date whenever a subscription is read.

Renewals: a paid period schedules a renew_subscription job an hour before it ends. The
job charges the card of the first payment (Paystack's reusable authorization) through
settle(), like any payment, so the next period starts where the last one ended and its credits
are added once. Declined, or no reusable card: the plan shows as past_due on the billing page,
where the person can pay again (POST /subscriptions works while past_due), and the card is tried
again the next day, up to SUBSCRIPTION_RENEW_ATTEMPTS. Each attempt has its own fixed reference, so a job that runs again
after a crash can never charge twice (Paystack refuses a known reference; its status is then
read with verify). A cancelled plan is never charged.

Seats: an organisation's seats are the most of its own seats_total (25 without a plan) and the
seats of its live organisation plan.
"""

import calendar
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing.providers import get_provider
from app.billing.providers.base import ProviderError, Transaction
from app.core.config import settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.logging import get_logger
from app.jobs.queue import enqueue
from app.jobs.registry import job
from app.models.models import Learner
from app.models.payments import Payment
from app.models.subscriptions import Subscription, SubscriptionPlan
from app.organisations.access import membership_of
from app.schemas.subscriptions import Subscription as SubscriptionOut

logger = get_logger(__name__)

LIVE = ("active", "past_due")
RENEW_JOB = "renew_subscription"
RENEW_AHEAD = timedelta(hours=1)
RETRY_AFTER = timedelta(days=1)
SUBSCRIPTION_GRACE_DAYS = 3  # a period that ended unpaid stays usable (past_due) this long
SUBSCRIPTION_RENEW_ATTEMPTS = 3  # renewal charges of the saved card (once a day), then it gives up


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def add_interval(start: datetime, interval: str) -> datetime:
    """The same day next month (or year); the 31st becomes the month's last day."""
    months = 12 if interval == "yearly" else 1
    month_index = start.month - 1 + months
    year, month = start.year + month_index // 12, month_index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return start.replace(year=year, month=month, day=day)


def _status_now(row: Subscription, now: datetime) -> str:
    if row.status == "cancelled":
        return "cancelled"
    end = _aware(row.current_period_end)
    if now < end:
        return row.status
    if row.cancel_at_period_end:
        return "cancelled"
    if now < end + timedelta(days=SUBSCRIPTION_GRACE_DAYS):
        return "past_due"
    return "cancelled"


def bring_up_to_date(row: Subscription, now: datetime | None = None) -> None:
    status = _status_now(row, now or _now())
    if status != row.status:
        logger.info("subscription_status", subscription_id=row.id, old=row.status, new=status)
        row.status = status
        row.updated_at = _now()


def _grace_ends_at(row: Subscription) -> datetime | None:
    if row.status != "past_due":
        return None
    return _aware(row.current_period_end) + timedelta(days=SUBSCRIPTION_GRACE_DAYS)


async def subscription_out(db: AsyncSession, row: Subscription) -> SubscriptionOut:
    plan = await db.get(SubscriptionPlan, row.plan_id)
    return SubscriptionOut(
        subscription_id=row.id,
        plan_id=row.plan_id,
        plan_name=plan.name if plan else "",
        status=row.status,
        current_period_start=row.current_period_start,
        current_period_end=row.current_period_end,
        cancel_at_period_end=row.cancel_at_period_end,
        seats=row.seats,
        grace_ends_at=_grace_ends_at(row),
    )


async def _live(db: AsyncSession, learner_id: int, lock: bool = False) -> Subscription | None:
    query = select(Subscription).where(
        Subscription.learner_id == learner_id, Subscription.status.in_(LIVE)
    )
    if lock:
        query = query.with_for_update()
    row = await db.scalar(query)
    if row is not None:
        bring_up_to_date(row)
        await db.flush()
        if row.status not in LIVE:
            return None
    return row


async def my_subscription(db: AsyncSession, learner_id: int) -> SubscriptionOut | None:
    """The live subscription, else the newest one (null: never subscribed)."""
    row = await _live(db, learner_id)
    if row is None:
        row = await db.scalar(
            select(Subscription)
            .where(Subscription.learner_id == learner_id)
            .order_by(Subscription.created_at.desc(), Subscription.id.desc())
            .limit(1)
        )
    return None if row is None else await subscription_out(db, row)


async def cancel(db: AsyncSession, learner_id: int) -> SubscriptionOut:
    row = await _live(db, learner_id, lock=True)
    if row is None:
        raise NotFoundError("You have no subscription to cancel")
    if not row.cancel_at_period_end:
        row.cancel_at_period_end = True
        row.cancelled_at = _now()
        row.updated_at = _now()
        await db.flush()
        logger.info("subscription_cancelled", subscription_id=row.id)
    return await subscription_out(db, row)


async def resume(db: AsyncSession, learner_id: int) -> SubscriptionOut:
    """Undo a cancellation while the paid period still runs. Nothing to resume: 409."""
    row = await _live(db, learner_id, lock=True)
    if row is None or not row.cancel_at_period_end:
        raise ConflictError("Your plan is not cancelled, so there is nothing to resume")
    row.cancel_at_period_end = False
    row.cancelled_at = None
    row.updated_at = _now()
    await db.flush()
    # the renewal may have run while the plan was cancelled (it does nothing then): if its
    # hour before the period end has passed, ask for the renewal again, now
    if _now() >= _aware(row.current_period_end) - RENEW_AHEAD:
        await enqueue(
            db,
            RENEW_JOB,
            {
                "subscription_id": row.id,
                "period_end": _stamp(row.current_period_end),
                "attempt": 1,
            },
            dedupe_key=f"renew:{row.id}:{_stamp(row.current_period_end)}:resumed",
            run_after=_now(),
        )
    logger.info("subscription_resumed", subscription_id=row.id)
    return await subscription_out(db, row)


async def end_after_refund(db: AsyncSession, payment: Payment) -> None:
    """A refunded plan payment ends the plan now: the period it paid for is no longer paid."""
    owner = (
        Subscription.organisation_id == payment.organisation_id
        if payment.organisation_id is not None
        else Subscription.learner_id == payment.learner_id
    )
    for row in await db.scalars(
        select(Subscription)
        .where(owner, Subscription.plan_id == payment.item_id, Subscription.status.in_(LIVE))
        .with_for_update()
    ):
        row.status = "cancelled"
        row.cancelled_at = row.updated_at = _now()
        logger.info("subscription_ended_by_refund", subscription_id=row.id)
    await db.flush()


async def end_organisation_plan(db: AsyncSession, organisation_id: int) -> bool:
    """End the organisation's live plan now (the organisation is being deleted): no renewal
    and no further credits. False when it had none."""
    row = await live_organisation_plan(db, organisation_id)
    if row is None:
        return False
    row.status = "cancelled"
    row.cancelled_at = row.updated_at = _now()
    await db.flush()
    logger.info("subscription_ended_by_deletion", subscription_id=row.id)
    return True


# ---------- buying ----------


async def live_organisation_plan(db: AsyncSession, organisation_id: int) -> Subscription | None:
    for row in await db.scalars(
        select(Subscription).where(
            Subscription.organisation_id == organisation_id, Subscription.status.in_(LIVE)
        )
    ):
        bring_up_to_date(row)
        if row.status in LIVE:
            return row
    return None


async def plan_for_checkout(
    db: AsyncSession, learner: Learner, plan_id: int, organisation_id: int | None = None
) -> SubscriptionPlan:
    """The plan this person may start paying for now (404, 403 or 409 otherwise). Bought for an
    organisation's wallet (organisation_id), only an organisation plan is sold."""
    plan = await db.get(SubscriptionPlan, plan_id)
    if plan is None or not plan.is_active:
        raise NotFoundError(f"No subscription plan with id {plan_id}")
    if organisation_id is not None and plan.audience != "organisation":
        raise NotFoundError(f"No organisation plan with id {plan_id}")
    if plan.audience != "individual":
        member = await membership_of(db, learner.learner_id)
        if member is None:
            raise ForbiddenError(f"The {plan.name} plan is for organisation accounts")
        if plan.audience == "organisation":
            if member.role not in ("owner", "admin"):
                raise ForbiddenError(
                    f"The {plan.name} plan is bought by the organisation's owner or an admin"
                )
            other = await live_organisation_plan(db, member.organisation_id)
            if other is not None and other.learner_id != learner.learner_id:
                raise ConflictError("Your organisation already has an organisation plan")
    live = await _live(db, learner.learner_id)
    if live is not None:
        if live.plan_id != plan.plan_id:
            raise ConflictError(
                "You already have a plan: cancel it and subscribe again once it has ended"
            )
        if live.status == "active":
            raise ConflictError("You already have this plan")
        # past_due: paying now renews it
    return plan


async def activate(db: AsyncSession, payment: Payment, transaction: Transaction) -> Subscription:
    """A paid plan payment: start the plan, or renew the live one. Returns the subscription;
    the caller adds the period's credits to the wallet it names."""
    plan = await db.get(SubscriptionPlan, payment.item_id)
    assert plan is not None  # plans are retired, never deleted
    now = _now()
    live = await _live(db, payment.learner_id, lock=True)
    if live is not None and live.plan_id == plan.plan_id:
        start = max(now, _aware(live.current_period_end))
        if live.status == "past_due":
            start = now  # the lapsed days are not charged twice
        live.current_period_start = start
        live.current_period_end = add_interval(start, plan.interval)
        live.status = "active"
        live.updated_at = now
        row = live
        logger.info("subscription_renewed", subscription_id=row.id, reference=payment.reference)
    else:
        if live is not None:  # another plan bought meanwhile: the newer payment wins
            live.status = "cancelled"
            live.cancelled_at = now
            live.updated_at = now
            await db.flush()
        organisation_id = None
        if plan.audience == "organisation":
            member = await membership_of(db, payment.learner_id)
            organisation_id = payment.organisation_id or (
                member.organisation_id if member else None
            )
        row = Subscription(
            learner_id=payment.learner_id,
            plan_id=plan.plan_id,
            organisation_id=organisation_id,
            status="active",
            current_period_start=now,
            current_period_end=add_interval(now, plan.interval),
            cancel_at_period_end=False,
            seats=plan.seats,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        logger.info("subscription_started", plan_id=plan.plan_id, reference=payment.reference)
    if transaction.authorization_code:
        row.authorization_code = transaction.authorization_code
    await db.flush()
    payment.subscription_id = row.id
    await schedule_renewal(db, row)
    return row


async def organisation_seats(db: AsyncSession, organisation_id: int, own_seats: int) -> int:
    plan = await live_organisation_plan(db, organisation_id)
    return max(own_seats, plan.seats or 0) if plan else own_seats


# ---------- renewals ----------


def _stamp(value: datetime) -> str:
    return _aware(value).astimezone(UTC).isoformat()


async def schedule_renewal(
    db: AsyncSession, row: Subscription, attempt: int = 1, run_after: datetime | None = None
) -> None:
    period_end = _stamp(row.current_period_end)
    await enqueue(
        db,
        RENEW_JOB,
        {"subscription_id": row.id, "period_end": period_end, "attempt": attempt},
        dedupe_key=f"renew:{row.id}:{period_end}:{attempt}",
        run_after=run_after or _aware(row.current_period_end) - RENEW_AHEAD,
    )


def _same_moment(a: str, b: datetime) -> bool:
    try:
        parsed = _aware(datetime.fromisoformat(a))
    except ValueError:
        return False
    return abs(parsed - _aware(b)) < timedelta(seconds=1)


@job(RENEW_JOB)
async def renew(session: AsyncSession, payload: dict[str, object]) -> None:
    from app.billing import payments  # payments uses this module

    row = await session.scalar(
        select(Subscription)
        .where(Subscription.id == payload.get("subscription_id"))
        .with_for_update()
    )
    if row is None:
        return
    bring_up_to_date(row)
    if row.status == "cancelled" or row.cancel_at_period_end:
        return  # ended or cancelled: never charged
    if not _same_moment(str(payload.get("period_end")), row.current_period_end):
        return  # already renewed (or paid again by hand): a newer job is scheduled
    plan = await session.get(SubscriptionPlan, row.plan_id)
    learner = await session.get(Learner, row.learner_id)
    if plan is None or learner is None:
        return
    raw_attempt = payload.get("attempt")
    attempt = raw_attempt if isinstance(raw_attempt, int) else 1
    if not row.authorization_code:
        # no reusable card: the person pays again from the billing page
        logger.info("subscription_renewal_needs_payment", subscription_id=row.id)
        return

    end = _aware(row.current_period_end)
    reference = f"cl_renew_{row.id}_{int(end.timestamp())}_{attempt}"
    existing = await session.scalar(select(Payment).where(Payment.reference == reference))
    if existing is not None and existing.status != "pending":
        return  # this attempt already ended
    provider = get_provider()
    try:
        transaction = await provider.charge_authorization(
            email=learner.email,
            amount=plan.price_amount,
            currency=plan.currency,
            reference=reference,
            authorization_code=row.authorization_code,
            metadata={
                "learner_id": learner.learner_id,
                "item_type": "subscription_plan",
                "item_id": plan.plan_id,
                "subscription_id": row.id,
            },
        )
    except ProviderError:
        # a known reference, or no answer: ask the provider what happened to it; no answer at
        # all raises, and the job runs again later with the same reference
        transaction = await provider.verify(reference)
    if existing is None:
        session.add(
            Payment(
                reference=reference,
                learner_id=learner.learner_id,
                organisation_id=row.organisation_id,
                provider=provider.NAME,
                item_type="subscription_plan",
                item_id=plan.plan_id,
                description=f"{plan.name} subscription (renewal)",
                amount=plan.price_amount,
                currency=plan.currency,
                credits=plan.credits_per_interval,
                status="pending",
                authorization_url="",
                access_code="",
                callback_url=settings.FRONTEND_URL,
                subscription_id=row.id,
            )
        )
        await session.flush()
    payment = await payments.settle(session, reference, transaction, source="renewal")
    if payment is None or payment.status in ("paid", "pending"):
        return  # paid: the next renewal is scheduled; pending: Paystack's webhook settles it
    logger.info("subscription_renewal_declined", subscription_id=row.id, attempt=attempt)
    if attempt < SUBSCRIPTION_RENEW_ATTEMPTS:
        await schedule_renewal(session, row, attempt + 1, run_after=_now() + RETRY_AFTER)
