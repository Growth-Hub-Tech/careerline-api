"""An organisation's billing, as its owners, admins and viewers see it."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing import credits, entitlements, invoices, payments, subscriptions
from app.billing.credits import Owner
from app.core.exceptions import NotFoundError
from app.models.payments import Payment
from app.schemas.billing import OrganisationBilling
from app.schemas.payments import Invoice


async def organisation_billing(
    db: AsyncSession, organisation_id: int, limit: int, offset: int
) -> OrganisationBilling:
    live = await subscriptions.live_organisation_plan(db, organisation_id)
    return OrganisationBilling(
        organisation_id=organisation_id,
        credits=await credits.organisation_credits(db, organisation_id),
        plan=await subscriptions.subscription_out(db, live) if live else None,
        entitlements=sorted(await entitlements.organisation_entitlements(db, organisation_id)),
        transactions=await credits.history(db, Owner.organisation(organisation_id)),
        payments=await payments.organisation_payments(db, organisation_id, limit, offset),
    )


async def organisation_invoice(db: AsyncSession, organisation_id: int, reference: str) -> Invoice:
    payment = await db.scalar(
        select(Payment).where(
            Payment.reference == reference, Payment.organisation_id == organisation_id
        )
    )
    if payment is None:
        raise NotFoundError(f"Payment {reference} not found")
    return await invoices.invoice_for(db, payment)
