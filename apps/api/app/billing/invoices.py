"""Invoices: one per paid payment, written in the transaction that marks it paid.

The number comes from invoice_number_seq (CL-<year>-<000123>), so numbers are unique and never
reused. The customer's name and email are copied when the invoice is issued: an invoice does not
change when the account does.
"""

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.models import Learner
from app.models.payments import Invoice, Payment
from app.organisations.profile import organisation_names
from app.schemas.common import Money
from app.schemas.payments import Invoice as InvoiceOut
from app.schemas.payments import InvoiceLine

NUMBER_PREFIX = "CL"


def number_for(year: int, sequence: int) -> str:
    return f"{NUMBER_PREFIX}-{year}-{sequence:06d}"


async def issue(db: AsyncSession, payment: Payment) -> Invoice:
    """The payment's invoice (the existing one when it was already issued)."""
    existing = await db.scalar(select(Invoice).where(Invoice.payment_id == payment.id))
    if existing is not None:
        return existing
    learner = await db.get(Learner, payment.learner_id)
    organisation_name = None
    if payment.organisation_id is not None:
        names = await organisation_names(db, {payment.organisation_id})
        organisation_name = names.get(payment.organisation_id)
    sequence = int(await db.scalar(text("SELECT nextval('invoice_number_seq')")) or 0)
    issued = payment.paid_at or payment.created_at
    invoice = Invoice(
        number=number_for(issued.year, sequence),
        payment_id=payment.id,
        customer_name=(learner.full_name if learner else "") or "",
        customer_email=(learner.email if learner else "") or "",
        organisation_name=organisation_name,
        lines=[
            {
                "description": payment.description,
                "quantity": 1,
                "amount": payment.amount,
                "currency": payment.currency,
            }
        ],
        amount=payment.amount,
        currency=payment.currency,
        issued_at=issued,
    )
    db.add(invoice)
    await db.flush()
    return invoice


def invoice_out(invoice: Invoice, payment: Payment) -> InvoiceOut:
    return InvoiceOut(
        number=invoice.number,
        reference=payment.reference,
        issued_at=invoice.issued_at,
        customer_name=invoice.customer_name,
        customer_email=invoice.customer_email,
        organisation_name=invoice.organisation_name,
        lines=[
            InvoiceLine(
                description=str(line["description"]),
                quantity=int(line["quantity"]),
                amount=Money(amount=int(line["amount"]), currency=str(line["currency"])),
            )
            for line in invoice.lines
        ],
        total=Money(amount=invoice.amount, currency=invoice.currency),
        status=payment.status,
    )


async def invoice_for(db: AsyncSession, payment: Payment) -> InvoiceOut:
    invoice = await db.scalar(select(Invoice).where(Invoice.payment_id == payment.id))
    if invoice is None:
        raise NotFoundError("This payment has no invoice: only paid payments have one")
    return invoice_out(invoice, payment)
