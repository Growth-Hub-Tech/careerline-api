"""The daily check of billing against the provider and the ledger (queued by the cleanup job).

- Pending payments older than PAYMENT_ABANDON_MINUTES (up to RECONCILE_DAYS old) are checked
  with the provider and settled: a missed webhook never leaves a paid payment without credits.
- A paid payment with credits but no ledger entry is logged as an error, for a person to look at.
- An invitation charged when sent that expired without being accepted gets its credit back.
Each step is idempotent, so a retried job changes nothing more.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.billing import catalogue, entitlements, payments
from app.core.logging import get_logger
from app.jobs.queue import enqueue
from app.jobs.registry import job
from app.models.payments import CreditTransaction, Payment
from app.organisations.recruiting import expired_unaccepted

logger = get_logger(__name__)

JOB_KIND = "billing_reconciliation"
RECONCILE_DAYS = 7
RECONCILE_BATCH = 200


async def schedule(session: AsyncSession, day: str) -> int:
    return await enqueue(session, JOB_KIND, {}, dedupe_key=f"{JOB_KIND}:{day}")


async def settle_stale(db: AsyncSession) -> int:
    now = datetime.now(UTC)
    stale = (
        await db.scalars(
            select(Payment)
            .where(
                Payment.status == "pending",
                Payment.created_at < now - timedelta(minutes=payments.PAYMENT_ABANDON_MINUTES),
                Payment.created_at > now - timedelta(days=RECONCILE_DAYS),
            )
            .order_by(Payment.id)
            .limit(RECONCILE_BATCH)
        )
    ).all()
    settled = 0
    for payment in stale:
        after = await payments.check_with_provider(db, payment, source="reconciliation")
        settled += after.status != "pending"
    return settled


async def paid_without_credits(db: AsyncSession) -> int:
    count = await db.scalar(
        select(func.count())
        .select_from(Payment)
        .where(
            Payment.status == "paid",
            Payment.credits > 0,
            ~exists().where(CreditTransaction.payment_id == Payment.id),
        )
    )
    return int(count or 0)


async def release_expired_invitations(db: AsyncSession) -> int:
    """Pages through every invitation charge not given back yet, oldest first."""
    refund = aliased(CreditTransaction)
    released, after = 0, 0
    while True:
        rows = (
            (
                await db.execute(
                    select(CreditTransaction.id, CreditTransaction.idempotency_key)
                    .where(
                        CreditTransaction.id > after,
                        CreditTransaction.reason == "invitation_sent",
                        CreditTransaction.idempotency_key.like(
                            f"{entitlements.INVITATION_KEY_PREFIX}%"
                        ),
                        ~exists().where(
                            refund.idempotency_key == CreditTransaction.idempotency_key + ":refund"
                        ),
                    )
                    .order_by(CreditTransaction.id)
                    .limit(RECONCILE_BATCH)
                )
            )
            .tuples()
            .all()
        )
        if not rows:
            return released
        after = rows[-1][0]
        ids = [int(key.removeprefix(entitlements.INVITATION_KEY_PREFIX)) for _, key in rows if key]
        for invitation_id, organisation_id in await expired_unaccepted(db, ids):
            released += await entitlements.release(
                db,
                organisation_id,
                catalogue.ORG_INVITATION,
                entitlements.invitation_key(invitation_id),
            )


@job(JOB_KIND)
async def reconcile(session: AsyncSession, payload: dict[str, Any]) -> None:
    settled = await settle_stale(session)
    missing = await paid_without_credits(session)
    released = await release_expired_invitations(session)
    if missing:
        logger.error("payments_paid_without_credits", count=missing)
    logger.info("billing_reconciled", settled=settled, released_invitations=released)
