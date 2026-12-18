"""Refunds: a paid payment given back whole, started by a CareerLine admin.

request() asks the provider and records a pending refund (one per payment: a second request
is 409). The provider confirms by webhook; finish() then, in one transaction, marks the payment
refunded and takes its credits back from the wallet they went to, up to what is left: what was
already spent is recorded as the refund's shortfall, and a balance never goes below zero. A
failed refund leaves the payment paid. Both are applied once, whatever the retries.
"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing import credits, subscriptions
from app.billing.credits import Owner
from app.billing.providers import get_provider
from app.billing.providers.base import ProviderError
from app.core.exceptions import ConflictError, NotFoundError, ServiceUnavailableError
from app.core.logging import get_logger
from app.models.payments import CreditPack, CreditTransaction, Payment, Refund

logger = get_logger(__name__)


def _owner(payment: Payment) -> Owner:
    if payment.organisation_id is not None:
        return Owner.organisation(payment.organisation_id)
    return Owner.learner(payment.learner_id)


async def request(db: AsyncSession, reference: str, reason: str, admin_id: int | None) -> Refund:
    payment = await db.scalar(
        select(Payment).where(Payment.reference == reference).with_for_update()
    )
    if payment is None:
        raise NotFoundError(f"Payment {reference} not found")
    if payment.status != "paid":
        raise ConflictError(f"Only a paid payment can be refunded; this one is {payment.status}")
    open_refund = await db.scalar(
        select(Refund.id).where(
            Refund.payment_id == payment.id, Refund.status.in_(("pending", "processed"))
        )
    )
    if open_refund is not None:
        raise ConflictError("This payment already has a refund")
    provider = get_provider(payment.provider)
    try:
        started = await provider.refund(payment.reference, payment.amount)
    except ProviderError as exc:
        raise ServiceUnavailableError(
            "The payment provider did not take the refund: try again"
        ) from exc
    refund = Refund(
        payment_id=payment.id,
        amount=payment.amount,
        currency=payment.currency,
        status="pending",
        reason=reason[:300],
        provider_reference=started.provider_reference[:64] or None,
        requested_by_admin_id=admin_id,
    )
    db.add(refund)
    await db.flush()
    logger.info("refund_requested", reference=reference, refund_id=refund.id)
    return refund


async def _credit_kind(db: AsyncSession, payment: Payment) -> str:
    if payment.item_type != "credit_pack":
        return "assessment"
    kind = await db.scalar(select(CreditPack.kind).where(CreditPack.pack_id == payment.item_id))
    return kind or "assessment"


async def finish(db: AsyncSession, payment_reference: str, *, processed: bool) -> Refund | None:
    """The provider's answer about the pending refund of this payment (None: no such refund)."""
    payment = await db.scalar(
        select(Payment).where(Payment.reference == payment_reference).with_for_update()
    )
    if payment is None:
        return None
    refund = await db.scalar(
        select(Refund)
        .where(Refund.payment_id == payment.id)
        .order_by(Refund.created_at.desc(), Refund.id.desc())
        .limit(1)
        .with_for_update()
    )
    if refund is None or refund.status != "pending":
        return refund  # unknown, or already finished: a retry
    refund.processed_at = datetime.now(UTC)
    if not processed:
        refund.status = "failed"
        await db.flush()
        logger.warning("refund_failed", reference=payment_reference, refund_id=refund.id)
        return refund
    refund.status = "processed"
    payment.status = "refunded"
    removed, shortfall = await credits.take_back(
        db,
        _owner(payment),
        await _credit_kind(db, payment),
        payment.credits,
        "payment_refunded",
        idempotency_key=f"refund:{refund.id}",
    )
    # an organisation plan also filled the AI wallet: that comes back too
    ai_grant = await db.scalar(
        select(CreditTransaction.change).where(
            CreditTransaction.idempotency_key == f"payment:{payment.id}:ai"
        )
    )
    if ai_grant:
        ai_removed, ai_short = await credits.take_back(
            db,
            _owner(payment),
            "ai",
            ai_grant,
            "payment_refunded",
            idempotency_key=f"refund:{refund.id}:ai",
        )
        removed, shortfall = removed + ai_removed, shortfall + ai_short
    refund.credits_removed, refund.shortfall = removed, shortfall
    if payment.item_type == "subscription_plan":
        await subscriptions.end_after_refund(db, payment)
    await db.flush()
    logger.info(
        "refund_processed",
        reference=payment_reference,
        refund_id=refund.id,
        credits_removed=removed,
        shortfall=shortfall,
    )
    return refund
