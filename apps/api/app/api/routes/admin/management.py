"""The admin area's dashboard, people, organisations, payments and monitoring. Every change is
recorded in the audit log."""

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts import directory as accounts
from app.admin import dashboard as admin_dashboard
from app.admin import monitoring as admin_monitoring
from app.admin import users as admin_users
from app.admin.sessions import CurrentAdmin
from app.api.deps import get_current_admin, get_db
from app.billing import refunds, reports
from app.core.rate_limit import client_ip
from app.core.responses import EnvelopeRoute, errors
from app.organisations import deletion
from app.organisations import directory as organisations
from app.platform import audit_log
from app.schemas.admin_management import (
    AdminOrganisation,
    AdminOrganisationDetail,
    AdminPayment,
    AdminUser,
    AdminUserDetail,
    Dashboard,
    Monitoring,
    OrganisationDeletion,
    RefundRequest,
    RefundStarted,
)
from app.schemas.common import Money, Page
from app.schemas.payments import PaymentStatus
from app.services import privacy

router = APIRouter(prefix="/admin", tags=["Admin"], route_class=EnvelopeRoute)
DB = Depends(get_db, scope="function")
ADMIN = Depends(get_current_admin)
SEARCH = Query(None, max_length=100, description="Part of a name or email")
LIMIT = Query(50, ge=1, le=200)
OFFSET = Query(0, ge=0)


async def _audit(
    db: AsyncSession,
    current: CurrentAdmin,
    request: Request,
    action: str,
    target_type: str,
    target_id: str | int,
    details: dict | None = None,
) -> None:
    await audit_log.record(
        db,
        action=action,
        actor_kind="admin",
        actor_id=current.admin.id,
        target_type=target_type,
        target_id=target_id,
        ip=client_ip(request),
        details=details or {},
    )


# ---------- dashboard and monitoring ----------


@router.get(
    "/dashboard",
    response_model=Dashboard,
    responses=errors(400, 401, 403, 422),
    description="Platform figures for [since, until] (dates, both included; the last 30 days by "
    "default, at most 366), with one point per day for the charts.",
)
async def get_dashboard(
    since: date | None = Query(None), until: date | None = Query(None), db: AsyncSession = DB
):
    return await admin_dashboard.dashboard(db, since, until)


@router.get(
    "/monitoring",
    response_model=Monitoring,
    responses=errors(401, 403),
    description="The database, the job queue, AI and payments right now.",
)
async def get_monitoring(db: AsyncSession = DB):
    return await admin_monitoring.monitoring(db)


# ---------- people ----------


@router.get("/users", response_model=Page[AdminUser], responses=errors(401, 403, 422))
async def list_users(
    q: str | None = SEARCH, limit: int = LIMIT, offset: int = OFFSET, db: AsyncSession = DB
):
    rows, total = await accounts.search(db, q, limit, offset)
    return Page[AdminUser](
        items=[admin_users.user_out(row) for row in rows], total=total, limit=limit, offset=offset
    )


@router.get("/users/{learner_id}", response_model=AdminUserDetail, responses=errors(401, 403, 404))
async def get_user(learner_id: int, db: AsyncSession = DB):
    return await admin_users.detail(db, learner_id)


async def _suspend_user(
    db: AsyncSession, current: CurrentAdmin, request: Request, learner_id: int, suspended: bool
) -> AdminUser:
    learner = await accounts.set_suspended(db, learner_id, suspended)
    action = "account.suspended" if suspended else "account.unsuspended"
    await _audit(db, current, request, action, "learner", learner_id)
    return admin_users.user_out(learner)


@router.post(
    "/users/{learner_id}/suspend",
    response_model=AdminUser,
    responses=errors(401, 403, 404),
    description="Ends the person's sessions at once and refuses sign-in until lifted.",
)
async def suspend_user(
    learner_id: int, request: Request, current: CurrentAdmin = ADMIN, db: AsyncSession = DB
):
    return await _suspend_user(db, current, request, learner_id, True)


@router.post(
    "/users/{learner_id}/unsuspend", response_model=AdminUser, responses=errors(401, 403, 404)
)
async def unsuspend_user(
    learner_id: int, request: Request, current: CurrentAdmin = ADMIN, db: AsyncSession = DB
):
    return await _suspend_user(db, current, request, learner_id, False)


@router.delete(
    "/users/{learner_id}",
    response_model=AdminUser,
    responses=errors(401, 403, 404),
    description="Erases the account now, as a person's own deletion does after its grace "
    "period: personal data is removed and the account anonymised; payments are kept.",
)
async def delete_user(
    learner_id: int, request: Request, current: CurrentAdmin = ADMIN, db: AsyncSession = DB
):
    await accounts.get(db, learner_id)
    await privacy.erase_learner(db, learner_id)
    await _audit(db, current, request, "account.deleted", "learner", learner_id)
    return admin_users.user_out(await accounts.get(db, learner_id))


# ---------- organisations ----------


@router.get(
    "/organisations", response_model=Page[AdminOrganisation], responses=errors(401, 403, 422)
)
async def list_organisations(
    q: str | None = Query(None, max_length=100, description="Part of the name"),
    limit: int = LIMIT,
    offset: int = OFFSET,
    db: AsyncSession = DB,
):
    items, total = await organisations.search(db, q, limit, offset)
    return Page[AdminOrganisation](items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/organisations/{organisation_id}",
    response_model=AdminOrganisationDetail,
    responses=errors(401, 403, 404),
)
async def get_organisation(organisation_id: int, db: AsyncSession = DB):
    return await organisations.detail(db, organisation_id)


async def _suspend_organisation(
    db: AsyncSession, current: CurrentAdmin, request: Request, organisation_id: int, suspended: bool
) -> AdminOrganisationDetail:
    await organisations.set_suspended(db, organisation_id, suspended)
    action = "organisation.suspended" if suspended else "organisation.unsuspended"
    await _audit(db, current, request, action, "organisation", organisation_id)
    return await organisations.detail(db, organisation_id)


@router.post(
    "/organisations/{organisation_id}/suspend",
    response_model=AdminOrganisationDetail,
    responses=errors(401, 403, 404),
    description="Every route of the organisation answers 403 organisation_suspended until lifted.",
)
async def suspend_organisation(
    organisation_id: int, request: Request, current: CurrentAdmin = ADMIN, db: AsyncSession = DB
):
    return await _suspend_organisation(db, current, request, organisation_id, True)


@router.post(
    "/organisations/{organisation_id}/unsuspend",
    response_model=AdminOrganisationDetail,
    responses=errors(401, 403, 404),
)
async def unsuspend_organisation(
    organisation_id: int, request: Request, current: CurrentAdmin = ADMIN, db: AsyncSession = DB
):
    return await _suspend_organisation(db, current, request, organisation_id, False)


@router.delete(
    "/organisations/{organisation_id}",
    response_model=OrganisationDeletion,
    responses=errors(401, 403, 404, 409),
    description="Anonymise and close, in one transaction: memberships end, invitations not yet "
    "accepted are withdrawn (their credits returned), assessments close and their public result "
    "links are withdrawn, the plan ends, and the name, profile, candidates and staff roster are "
    "replaced with placeholders. Candidates keep their results; payments and the ledger are "
    "kept.",
)
async def delete_organisation(
    organisation_id: int, request: Request, current: CurrentAdmin = ADMIN, db: AsyncSession = DB
):
    result = await deletion.delete_organisation(db, organisation_id)
    await _audit(
        db,
        current,
        request,
        "organisation.deleted",
        "organisation",
        organisation_id,
        result.model_dump(),
    )
    return result


# ---------- payments ----------


@router.get("/billing/payments", response_model=Page[AdminPayment], responses=errors(401, 403, 422))
async def list_payments(
    status: PaymentStatus | None = Query(None),
    q: str | None = Query(None, max_length=100, description="Part of a reference or email"),
    limit: int = LIMIT,
    offset: int = OFFSET,
    db: AsyncSession = DB,
):
    return await reports.admin_payments(db, status, q, limit, offset)


@router.post(
    "/billing/payments/{reference}/refund",
    status_code=201,
    response_model=RefundStarted,
    responses=errors(401, 403, 404, 409, 422, 503),
    description="Asks the payment provider to give the whole payment back. The payment becomes "
    "refunded, and its credits are taken back, only when the provider confirms the refund by "
    "webhook. A payment is refunded once.",
)
async def refund_payment(
    reference: str,
    data: RefundRequest,
    request: Request,
    current: CurrentAdmin = ADMIN,
    db: AsyncSession = DB,
):
    refund = await refunds.request(db, reference, data.reason, current.admin.id)
    await _audit(
        db,
        current,
        request,
        "payment.refund_requested",
        "payment",
        reference,
        {"refund_id": refund.id, "reason": data.reason},
    )
    return RefundStarted(
        refund_id=refund.id,
        reference=reference,
        status=refund.status,
        amount=Money(amount=refund.amount, currency=refund.currency),
        created_at=refund.created_at,
    )
