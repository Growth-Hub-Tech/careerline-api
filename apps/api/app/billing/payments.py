"""Payments: a checkout with the payment provider, settled once from verified provider data.

The flow: a checkout saves a pending payment and starts a provider transaction; the person pays
on the provider's page and comes back to callback_url?reference=...; the provider tells the API
by webhook (webhooks.py). GET /payments/{reference} also asks the provider about a pending
payment, so a late webhook never leaves the person waiting, and a daily job does the same for
every stale one (reconciliation.py).

Paying exactly once: every way of settling (webhook, verify, renewal, reconciliation) goes
through settle(), which locks the payment row, does nothing unless it is still pending, checks
the provider's amount and currency against ours, then marks it paid, adds the credits and
issues the invoice in the same transaction. The credit transaction is unique per payment, and
each webhook event is stored once, so retries and races change nothing. Credits are never added
because the browser says a payment succeeded.

A person buys for themselves; an organisation's owner or admin buys for its wallet
(organisation_id). Prices always come from the catalogue, by id.
"""

from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing import catalogue, credits, invoices
from app.billing.credits import Owner
from app.billing.providers import get_provider
from app.billing.providers.base import ProviderError, Transaction
from app.core import rate_limit
from app.core.config import settings
from app.core.exceptions import (
    BadRequestError,
    NotFoundError,
    RateLimitedError,
    ServiceUnavailableError,
)
from app.core.logging import get_logger
from app.models.models import Learner
from app.models.payments import CreditPack, Invoice, Payment
from app.models.subscriptions import SubscriptionPlan
from app.schemas.common import Money, Page
from app.schemas.payments import Checkout, CheckoutRequest
from app.schemas.payments import Payment as PaymentOut

logger = get_logger(__name__)

UNAVAILABLE = "Payments are not available right now. Please try again later."
CALLBACK_PATH = "/payments/callback"
CHECKOUTS_PER_HOUR = 20  # checkouts (credit packs and plans) one person may start
PAYMENT_ABANDON_MINUTES = 60  # a checkout nobody paid is marked abandoned after this long
# The provider's statuses that mean the money will not come
FAILED_STATUSES = {"failed", "reversed"}
# Packs a person may buy for themselves, and for an organisation's wallet
PERSONAL_PACKS = ("assessment",)
ORGANISATION_PACKS = ("assessment", "ai")


def require_provider() -> None:
    if not get_provider().configured():
        # The usual cause of a 503 at checkout: the server's environment lacks the key
        logger.error("payments_not_configured", reason="the provider's secret key is not set")
        raise ServiceUnavailableError(UNAVAILABLE)


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()


def callback_url_for(requested: str | None) -> str:
    """Where the provider sends the person back: the website only (FRONTEND_URL or a CORS
    origin), so a checkout can never be used to send someone to another site."""
    if not requested:
        return settings.FRONTEND_URL.rstrip("/") + CALLBACK_PATH
    parts = urlsplit(requested)
    allowed = {_origin(settings.FRONTEND_URL), *(_origin(o) for o in settings.CORS_ORIGINS)}
    if parts.scheme not in ("http", "https") or _origin(requested) not in allowed:
        raise BadRequestError("callback_url must be a page of the CareerLine website")
    return requested


def payment_out(payment: Payment, invoice_number: str | None = None) -> PaymentOut:
    return PaymentOut(
        reference=payment.reference,
        status=payment.status,
        item_type=payment.item_type,
        item_id=payment.item_id,
        description=payment.description,
        amount=Money(amount=payment.amount, currency=payment.currency),
        credits_added=payment.credits if payment.status in ("paid", "refunded") else 0,
        created_at=payment.created_at,
        paid_at=payment.paid_at,
        organisation_id=payment.organisation_id,
        invoice_number=invoice_number,
        failure_reason=payment.failure_reason,
    )


async def _limit(db: AsyncSession, learner_id: int) -> None:
    limited = await rate_limit.hit(
        db,
        rate_limit.bucket("checkout:learner", str(learner_id)),
        limit=CHECKOUTS_PER_HOUR,
        window_seconds=3600,
    )
    if not limited.allowed:
        raise RateLimitedError(
            "Too many payments started in the last hour. Try again later.",
            headers={"Retry-After": str(limited.retry_after)},
        )


async def _item(
    db: AsyncSession, learner: Learner, data: CheckoutRequest, organisation_id: int | None
) -> tuple[int, str, int, str, int]:
    """(item_id, description, amount, currency, credits) from the catalogue."""
    if data.item_type == "subscription_plan":
        from app.billing import subscriptions  # subscriptions settles through this module

        plan = await subscriptions.plan_for_checkout(db, learner, data.item_id, organisation_id)
        return (
            plan.plan_id,
            f"{plan.name} subscription",
            plan.price_amount,
            plan.currency,
            plan.credits_per_interval,
        )
    kinds = ORGANISATION_PACKS if organisation_id is not None else PERSONAL_PACKS
    pack = await catalogue.pack_for_sale(db, data.item_id, kinds)
    unit = "test credits" if pack.kind == "assessment" else "AI credits"
    return (
        pack.pack_id,
        f"{pack.credits} {unit} ({pack.name})",
        pack.price_amount,
        pack.currency,
        pack.credits,
    )


async def start_checkout(
    db: AsyncSession, learner: Learner, data: CheckoutRequest, organisation_id: int | None = None
) -> Checkout:
    """A credit pack or a plan, for the person or (organisation_id) for an organisation's
    wallet; the caller checked the person may buy for it. At most CHECKOUTS_PER_HOUR a person."""
    await _limit(db, learner.learner_id)
    item_id, description, amount, currency, credit_count = await _item(
        db, learner, data, organisation_id
    )
    callback = callback_url_for(data.callback_url)
    require_provider()
    provider = get_provider()

    reference = provider.new_reference()
    try:
        started = await provider.initialize(
            email=learner.email,
            amount=amount,
            currency=currency,
            reference=reference,
            callback_url=callback,
            metadata={
                "learner_id": learner.learner_id,
                "organisation_id": organisation_id,
                "item_type": data.item_type,
                "item_id": item_id,
            },
        )
    except ProviderError as exc:
        raise ServiceUnavailableError(UNAVAILABLE) from exc

    payment = Payment(
        reference=reference,
        learner_id=learner.learner_id,
        organisation_id=organisation_id,
        provider=provider.NAME,
        item_type=data.item_type,
        item_id=item_id,
        description=description,
        amount=amount,
        currency=currency,
        credits=credit_count,
        status="pending",
        authorization_url=started.authorization_url,
        access_code=started.access_code,
        callback_url=callback,
    )
    db.add(payment)
    await db.flush()
    await db.refresh(payment)
    logger.info(
        "checkout_started",
        reference=reference,
        learner_id=learner.learner_id,
        organisation_id=organisation_id,
        item_type=data.item_type,
    )
    return Checkout(
        **payment_out(payment).model_dump(), authorization_url=started.authorization_url
    )


# ---------- settling ----------


async def _grant(db: AsyncSession, payment: Payment, transaction: Transaction) -> None:
    """A paid payment's credits, to the wallet it was bought for."""
    if payment.item_type == "subscription_plan":
        from app.billing import subscriptions  # subscriptions settles through this module

        subscription = await subscriptions.activate(db, payment, transaction)
        plan = await db.get(SubscriptionPlan, subscription.plan_id)
        assert plan is not None  # plans are retired, never deleted
        payment.credits = plan.credits_per_interval
        if subscription.organisation_id is not None:
            # an organisation plan fills the organisation's wallet
            payment.organisation_id = subscription.organisation_id
            owner = Owner.organisation(subscription.organisation_id)
            if plan.credits_per_interval > 0:
                await credits.change(
                    db,
                    owner,
                    "assessment",
                    plan.credits_per_interval,
                    "subscription_grant",
                    payment_id=payment.id,
                )
            if plan.ai_credits_per_interval > 0:
                await credits.change(
                    db,
                    owner,
                    "ai",
                    plan.ai_credits_per_interval,
                    "subscription_grant",
                    idempotency_key=f"payment:{payment.id}:ai",
                )
        elif plan.credits_per_interval > 0:
            await credits.change(
                db,
                Owner.learner(payment.learner_id),
                "assessment",
                plan.credits_per_interval,
                "subscription_grant",
                payment_id=payment.id,
            )
        return
    pack_kind = await db.scalar(
        select(CreditPack.kind).where(CreditPack.pack_id == payment.item_id)
    )
    owner = (
        Owner.organisation(payment.organisation_id)
        if payment.organisation_id is not None
        else Owner.learner(payment.learner_id)
    )
    await credits.change(
        db, owner, pack_kind or "assessment", payment.credits, "purchase", payment_id=payment.id
    )


async def settle(
    db: AsyncSession, reference: str, transaction: Transaction, source: str
) -> Payment | None:
    """Apply what the provider says about a payment, once. Returns the payment (None if
    unknown)."""
    # populate_existing: a caller may hold this payment from before the lock; read it again under
    # the lock, or a webhook that settled it meanwhile looks pending and it is paid twice
    payment = await db.scalar(
        select(Payment)
        .where(Payment.reference == reference)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if payment is None:
        logger.warning("payment_unknown_reference", reference=reference, source=source)
        return None
    if payment.status != "pending":
        return payment  # already settled: a retry or a race, nothing to do
    if transaction.status == "success":
        if transaction.amount != payment.amount or transaction.currency != payment.currency:
            logger.error(
                "payment_amount_mismatch",
                reference=reference,
                expected=payment.amount,
                got=transaction.amount,
                currency=transaction.currency,
                source=source,
            )
            return payment  # never pay on a wrong amount; stays pending for a person to look at
        payment.status = "paid"
        payment.paid_at = datetime.now(UTC)
        payment.paystack_transaction_id = transaction.transaction_id
        payment.channel = transaction.channel
        await db.flush()
        await _grant(db, payment, transaction)
        await invoices.issue(db, payment)
        logger.info("payment_paid", reference=reference, source=source)
    elif transaction.status in FAILED_STATUSES:
        payment.status = "failed"
        payment.failure_reason = transaction.gateway_response
        logger.info("payment_failed", reference=reference, source=source)
    elif transaction.status == "abandoned" and is_stale(payment):
        payment.status = "abandoned"
    await db.flush()
    return payment


def is_stale(payment: Payment) -> bool:
    created = payment.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=UTC)
    return datetime.now(UTC) - created > timedelta(minutes=PAYMENT_ABANDON_MINUTES)


async def check_with_provider(db: AsyncSession, payment: Payment, source: str) -> Payment:
    """Ask the provider about a pending payment and settle it; unchanged when it does not
    answer (its webhook, or the daily check, settles it later)."""
    provider = get_provider(payment.provider)
    if payment.status != "pending" or not provider.configured():
        return payment
    try:
        transaction = await provider.verify(payment.reference)
    except ProviderError:
        return payment
    return await settle(db, payment.reference, transaction, source=source) or payment


# ---------- reading ----------


async def invoice_numbers(db: AsyncSession, payment_ids: list[int]) -> dict[int, str]:
    if not payment_ids:
        return {}
    rows = await db.execute(
        select(Invoice.payment_id, Invoice.number).where(Invoice.payment_id.in_(payment_ids))
    )
    return dict(rows.tuples().all())


async def own_payment(db: AsyncSession, reference: str, learner_id: int) -> Payment:
    payment = await db.scalar(select(Payment).where(Payment.reference == reference))
    if payment is None or payment.learner_id != learner_id:
        raise NotFoundError(f"Payment {reference} not found")
    return payment


async def get_payment(db: AsyncSession, reference: str, learner_id: int) -> PaymentOut:
    payment = await own_payment(db, reference, learner_id)
    payment = await check_with_provider(db, payment, source="verify")
    numbers = await invoice_numbers(db, [payment.id])
    return payment_out(payment, numbers.get(payment.id))


async def _page(db: AsyncSession, query, limit: int, offset: int) -> Page[PaymentOut]:
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    payments = list(
        await db.scalars(
            query.order_by(Payment.created_at.desc(), Payment.id.desc()).limit(limit).offset(offset)
        )
    )
    numbers = await invoice_numbers(db, [p.id for p in payments])
    return Page[PaymentOut](
        items=[payment_out(p, numbers.get(p.id)) for p in payments],
        total=total,
        limit=limit,
        offset=offset,
    )


async def list_payments(
    db: AsyncSession, learner_id: int, limit: int, offset: int
) -> Page[PaymentOut]:
    """Every payment the person made (their own, and for their organisation)."""
    query = select(Payment).where(Payment.learner_id == learner_id)
    return await _page(db, query, limit, offset)


async def organisation_payments(
    db: AsyncSession, organisation_id: int, limit: int, offset: int
) -> Page[PaymentOut]:
    query = select(Payment).where(Payment.organisation_id == organisation_id)
    return await _page(db, query, limit, offset)
