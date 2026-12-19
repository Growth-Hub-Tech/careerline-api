"""Provider webhooks: authenticated, stored once, safe to retry.

The signature is checked before anything is read (401 otherwise). Each event is stored once by
(event, provider id): a retried event is recognised and changes nothing. charge_success and
charge_failed settle the payment (payments.settle, which applies at most once);
refund_processed and refund_failed finish a refund (refunds.py).
"""

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing import payments, refunds
from app.billing.providers import get_provider
from app.core.exceptions import BadRequestError, UnauthorizedError
from app.core.logging import get_logger
from app.models.payments import PaystackEvent

logger = get_logger(__name__)


async def handle_webhook(db: AsyncSession, body: bytes, signature: str | None) -> None:
    payments.require_provider()
    provider = get_provider()
    if not provider.valid_signature(body, signature):
        logger.warning("webhook_bad_signature", provider=provider.NAME)
        raise UnauthorizedError("Invalid webhook signature")
    try:
        event = provider.parse_event(body)
    except ValueError as exc:
        raise BadRequestError("The webhook body is not a JSON object") from exc

    stored = await db.execute(
        insert(PaystackEvent)
        .values(
            event=event.name,
            paystack_id=event.event_id,
            reference=event.reference,
            payload=event.payload,
            outcome="received",
        )
        .on_conflict_do_nothing(constraint="uq_paystack_events_event")
        .returning(PaystackEvent.id)
    )
    event_row = stored.scalar()
    if event_row is None:
        logger.info("webhook_event_repeated", paystack_event=event.name, reference=event.reference)
        return  # seen before: the provider retried

    outcome = "ignored"
    if event.kind in ("charge_success", "charge_failed") and event.reference:
        assert event.transaction is not None
        payment = await payments.settle(db, event.reference, event.transaction, source="webhook")
        outcome = "unknown_reference" if payment is None else f"payment_{payment.status}"
    elif event.kind in ("refund_processed", "refund_failed") and event.reference:
        refund = await refunds.finish(
            db, event.reference, processed=event.kind == "refund_processed"
        )
        outcome = "unknown_refund" if refund is None else f"refund_{refund.status}"
    row = await db.get(PaystackEvent, event_row)
    if row is not None:
        row.outcome = outcome
    logger.info(
        "webhook_event", paystack_event=event.name, reference=event.reference, outcome=outcome
    )
