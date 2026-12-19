"""The platform admin's view of organisations: search, one organisation in full, suspension and
figures for the dashboard."""

from datetime import UTC, datetime

from sqlalchemy import func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments import stats as assessment_stats
from app.billing import credits, subscriptions
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.models.organisations import Organisation, OrganisationMember
from app.models.recruiting import Candidate, Invitation
from app.organisations.membership import list_users
from app.schemas.admin_management import (
    AccountState,
    AdminOrganisation,
    AdminOrganisationDetail,
    InvitationCounts,
)

logger = get_logger(__name__)


def state_of(organisation: Organisation) -> AccountState:
    if organisation.deleted_at is not None:
        return "deleted"
    return "suspended" if organisation.suspended_at is not None else "active"


async def _member_counts(db: AsyncSession, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = await db.execute(
        select(OrganisationMember.organisation_id, func.count())
        .where(OrganisationMember.organisation_id.in_(ids))
        .group_by(OrganisationMember.organisation_id)
    )
    return {organisation_id: int(count) for organisation_id, count in rows}


def _out(organisation: Organisation, members: int) -> AdminOrganisation:
    return AdminOrganisation(
        organisation_id=organisation.id,
        name=organisation.name,
        state=state_of(organisation),
        members=members,
        created_at=organisation.created_at,
        suspended_at=organisation.suspended_at,
        deleted_at=organisation.deleted_at,
    )


async def search(
    db: AsyncSession, q: str | None, limit: int, offset: int
) -> tuple[list[AdminOrganisation], int]:
    """Organisations whose name contains q (all without it), newest first."""
    where = Organisation.name.ilike(f"%{q.strip()}%") if q else true()
    total = await db.scalar(select(func.count()).select_from(Organisation).where(where))
    rows = list(
        (
            await db.scalars(
                select(Organisation)
                .where(where)
                .order_by(Organisation.id.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
    )
    members = await _member_counts(db, [row.id for row in rows])
    return [_out(row, members.get(row.id, 0)) for row in rows], int(total or 0)


async def get(db: AsyncSession, organisation_id: int, *, lock: bool = False) -> Organisation:
    organisation = await db.get(Organisation, organisation_id, with_for_update=lock)
    if organisation is None:
        raise NotFoundError("No such organisation")
    return organisation


async def detail(db: AsyncSession, organisation_id: int) -> AdminOrganisationDetail:
    organisation = await get(db, organisation_id)
    users = await list_users(db, organisation_id)
    by_status = dict(
        (
            await db.execute(
                select(Invitation.status, func.count())
                .where(Invitation.organisation_id == organisation_id)
                .group_by(Invitation.status)
            )
        )
        .tuples()
        .all()
    )
    candidates = await db.scalar(
        select(func.count()).where(Candidate.organisation_id == organisation_id)
    )
    counts = await assessment_stats.organisation_counts(db, organisation_id)
    plan = await subscriptions.live_organisation_plan(db, organisation_id)
    return AdminOrganisationDetail(
        **_out(organisation, len(users)).model_dump(),
        industry=organisation.industry,
        size=organisation.size,
        country=organisation.country,
        website=organisation.website,
        contact_email=organisation.contact_email,
        users=users,
        candidates=int(candidates or 0),
        assessments=counts.assessments,
        attempts_submitted=counts.attempts_submitted,
        invitations=InvitationCounts(
            **{status: int(by_status.get(status, 0)) for status in InvitationCounts.model_fields}
        ),
        credits=await credits.organisation_credits(db, organisation_id),
        plan=await subscriptions.subscription_out(db, plan) if plan else None,
    )


async def set_suspended(db: AsyncSession, organisation_id: int, suspended: bool) -> Organisation:
    """A suspended organisation's routes all answer 403 organisation_suspended."""
    organisation = await get(db, organisation_id, lock=True)
    if organisation.deleted_at is not None:
        raise NotFoundError("No such organisation")
    if suspended and organisation.suspended_at is None:
        organisation.suspended_at = datetime.now(UTC)
        logger.info("organisation_suspended", organisation_id=organisation_id)
    elif not suspended and organisation.suspended_at is not None:
        organisation.suspended_at = None
        logger.info("organisation_unsuspended", organisation_id=organisation_id)
    await db.flush()
    return organisation


async def stats(db: AsyncSession) -> tuple[int, int]:
    """Organisations (not deleted) and accounts that belong to one, now."""
    organisations = await db.scalar(
        select(func.count()).select_from(Organisation).where(Organisation.deleted_at.is_(None))
    )
    members = await db.scalar(select(func.count()).select_from(OrganisationMember))
    return int(organisations or 0), int(members or 0)
