"""Billing: CareerLine's prices, and an organisation's wallet, plan, payments and invoices.
Access: app/core/permissions.py (organisation.billing.read / .manage)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_learner, get_db
from app.api.routes.organisation_users import acting_member
from app.billing import catalogue
from app.billing import payments as payment_service
from app.billing.organisation import organisation_billing, organisation_invoice
from app.core.responses import EnvelopeRoute, errors
from app.models.models import Learner
from app.organisations.access import Membership
from app.schemas.billing import Catalogue, OrganisationBilling
from app.schemas.payments import Checkout, CheckoutRequest, Invoice

router = APIRouter(tags=["Billing"], route_class=EnvelopeRoute)

DB = Depends(get_db, scope="function")


@router.get(
    "/billing/catalogue",
    response_model=Catalogue,
    description="Every credit pack (assessment and AI), plan and usage price on sale. Public. "
    "The only prices to show: checkout charges these, never a price the browser sends.",
)
async def get_catalogue(db: AsyncSession = DB):
    return await catalogue.catalogue(db)


@router.get(
    "/organisations/{organisation_id}/billing",
    response_model=OrganisationBilling,
    responses=errors(401, 403, 404, 422),
    description="The organisation's credits (assessment and AI), live plan, what it unlocks, "
    "the latest 50 credit changes and its payments (paged).",
)
async def get_organisation_billing(
    organisation_id: int,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = DB,
    actor: Membership = Depends(acting_member),
):
    return await organisation_billing(db, actor.organisation_id, limit, offset)


@router.post(
    "/organisations/{organisation_id}/billing/checkout",
    status_code=201,
    response_model=Checkout,
    responses=errors(400, 401, 403, 404, 409, 429, 503),
    description="Buy credits (a credit pack, assessment or AI) or an organisation plan for the "
    "organisation's wallet; then as POST /payments/checkout. The credits are added only once "
    "the payment provider confirms the payment.",
)
async def start_organisation_checkout(
    organisation_id: int,
    data: CheckoutRequest,
    db: AsyncSession = DB,
    actor: Membership = Depends(acting_member),
    current_learner: Learner = Depends(get_current_learner),
):
    return await payment_service.start_checkout(
        db, current_learner, data, organisation_id=actor.organisation_id
    )


@router.get(
    "/organisations/{organisation_id}/billing/payments/{reference}/invoice",
    response_model=Invoice,
    responses=errors(401, 403, 404),
    description="The invoice of one of the organisation's paid payments.",
)
async def get_organisation_invoice(
    organisation_id: int,
    reference: str,
    db: AsyncSession = DB,
    actor: Membership = Depends(acting_member),
):
    return await organisation_invoice(db, actor.organisation_id, reference)
