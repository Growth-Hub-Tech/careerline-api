"""Accommodations: a candidate who cannot meet an assessment's monitoring requirement (a camera,
fullscreen, the time limit) asks the inviting organisation for an alternative.

One per invitation. The candidate asks (or changes the request while it waits) before the
attempt starts; the organisation grants it, with overrides, or declines it. Granted overrides
apply when the attempt starts (app/assessments/fixed_form.start_for_invitation), never to one
already started.
"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.logging import get_logger
from app.models.models import Learner
from app.models.recruiting import AssessmentAccommodation, Invitation
from app.organisations.access import Membership
from app.schemas.integrity import (
    Accommodation,
    AccommodationDecision,
    AccommodationOverrides,
    AccommodationRequest,
)

logger = get_logger(__name__)


def _out(row: AssessmentAccommodation) -> Accommodation:
    return Accommodation(
        invitation_id=row.invitation_id,
        reason_category=row.reason_category,
        note=row.note,
        status=row.status,
        granted_overrides=AccommodationOverrides.model_validate(row.granted_overrides or {}),
        response_note=row.response_note,
        requested_at=row.requested_at,
        decided_at=row.decided_at,
    )


async def _row(db: AsyncSession, invitation_id: int) -> AssessmentAccommodation | None:
    return await db.scalar(
        select(AssessmentAccommodation)
        .where(AssessmentAccommodation.invitation_id == invitation_id)
        .with_for_update()
    )


async def for_invitations(db: AsyncSession, invitation_ids: set[int]) -> dict[int, Accommodation]:
    if not invitation_ids:
        return {}
    rows = await db.scalars(
        select(AssessmentAccommodation).where(
            AssessmentAccommodation.invitation_id.in_(invitation_ids)
        )
    )
    return {r.invitation_id: _out(r) for r in rows}


async def granted_overrides(db: AsyncSession, invitation_id: int) -> AccommodationOverrides | None:
    found = (await for_invitations(db, {invitation_id})).get(invitation_id)
    return found.granted_overrides if found and found.status == "granted" else None


async def request(
    db: AsyncSession,
    invitation: Invitation,
    learner: Learner,
    data: AccommodationRequest,
    *,
    started: bool,
) -> Accommodation:
    """The caller has checked the token. started: the invitation's attempt has begun."""
    if invitation.email != learner.email.strip().lower():
        raise ForbiddenError("This invitation is for another account")
    if invitation.assessment_version_id is None:
        raise ConflictError("Accommodations are for organisation assessments")
    if invitation.status in ("revoked", "completed") or started:
        raise ConflictError("This assessment has already started or ended")
    row = await _row(db, invitation.id)
    if row is not None and row.status != "requested":
        raise ConflictError(f"This request was already {row.status}")
    if row is None:
        row = AssessmentAccommodation(invitation_id=invitation.id, status="requested")
        db.add(row)
    row.reason_category, row.note = data.reason_category, data.note
    row.requested_at = datetime.now(UTC)
    await db.flush()
    logger.info("accommodation_requested", invitation_id=invitation.id)
    return _out(row)


async def _own_invitation(db: AsyncSession, actor: Membership, invitation_id: int) -> Invitation:
    row = await db.get(Invitation, invitation_id)
    if row is None or row.organisation_id != actor.organisation_id:
        raise NotFoundError(f"Invitation {invitation_id} not found")
    return row


async def get(db: AsyncSession, actor: Membership, invitation_id: int) -> Accommodation:
    await _own_invitation(db, actor, invitation_id)
    found = (await for_invitations(db, {invitation_id})).get(invitation_id)
    if found is None:
        raise NotFoundError("No accommodation was requested for this invitation")
    return found


async def decide(
    db: AsyncSession,
    actor: Membership,
    invitation_id: int,
    data: AccommodationDecision,
    *,
    started: bool,
) -> Accommodation:
    """Grant (with overrides) or decline. It can be changed until the attempt starts."""
    await _own_invitation(db, actor, invitation_id)
    row = await _row(db, invitation_id)
    if row is None:
        raise NotFoundError("No accommodation was requested for this invitation")
    if started:
        raise ConflictError("The candidate has already started: a decision no longer applies")
    row.status = data.status
    row.granted_overrides = data.granted_overrides.model_dump() if data.status == "granted" else {}
    row.response_note = data.response_note
    row.decided_at = datetime.now(UTC)
    row.decided_by = actor.learner_id
    await db.flush()
    logger.info("accommodation_decided", invitation_id=invitation_id, status=data.status)
    return _out(row)
