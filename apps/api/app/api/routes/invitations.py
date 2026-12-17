"""Invitations: an organisation invites someone to take one test from the catalogue.
Access: app/core/permissions.py."""

from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_learner, get_db
from app.api.routes.organisation_users import acting_member
from app.core.rate_limit import client_ip
from app.core.responses import EnvelopeRoute, errors
from app.models.models import Learner
from app.organisations import accommodations, recruiting
from app.organisations.access import Membership
from app.schemas.common import Page
from app.schemas.integrity import Accommodation, AccommodationDecision, AccommodationRequest
from app.schemas.invitations import (
    Invitation,
    InvitationCreate,
    InvitationDeadline,
    InvitationPublic,
)
from app.schemas.org_assessments import InvitationAccept

router = APIRouter(prefix="/invitations", tags=["Invitations"], route_class=EnvelopeRoute)

FLOW = (
    "sent -> accepted (the invitee finds it in GET /invitations/received and calls POST "
    "/invitations/token/{token}/accept, which starts the test) -> completed (that test finished; "
    "result_id is set). A sent invitation past expires_at shows as expired."
)


@router.post(
    "",
    status_code=201,
    response_model=Invitation,
    responses=errors(401, 403, 404, 409, 422),
    description="Invites someone who already has a CareerLine account; nothing is emailed. An "
    "email with no account is a 409 no_account. kind candidate (the default) adds the candidate "
    "by candidate_id or email when needed. 404: unknown test_id, candidate_id or another "
    "organisation_id. " + FLOW,
)
async def send_invitation(
    data: InvitationCreate,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await recruiting.send_invitation(db, actor, data)


@router.get("", response_model=Page[Invitation], responses=errors(401, 403, 422))
async def list_sent_invitations(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await recruiting.list_invitations(db, actor, limit, offset)


# THE INVITEE: my invitations (declared before /{invitation_id}, which would match the path)
@router.get(
    "/received",
    response_model=Page[InvitationPublic],
    responses=errors(401, 422),
    description="The invitations sent to my account's email, newest first; revoked ones are "
    "left out. Open one with /invitations/token/{token}.",
)
async def list_received_invitations(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await recruiting.received_invitations(db, current_learner, limit, offset)


@router.get("/{invitation_id}", response_model=Invitation, responses=errors(401, 403, 404))
async def get_sent_invitation(
    invitation_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await recruiting.get_invitation(db, actor, invitation_id)


@router.post(
    "/{invitation_id}/revoke",
    response_model=Invitation,
    responses=errors(401, 403, 404, 409),
    description="Revoking twice is fine. 409: the invitation is expired or completed.",
)
async def revoke_invitation(
    invitation_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await recruiting.revoke_invitation(db, actor, invitation_id)


@router.post(
    "/{invitation_id}/resend",
    response_model=Invitation,
    responses=errors(401, 403, 404, 409),
    description="A new link for a waiting or expired invitation: the old link stops working and "
    "expires_at starts again (never past an assessment's deadline). Share the new invite_url. "
    "409: accepted, completed or revoked.",
)
async def resend_invitation(
    invitation_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await recruiting.resend_invitation(db, actor, invitation_id)


@router.patch(
    "/{invitation_id}",
    response_model=Invitation,
    responses=errors(401, 403, 404, 409, 422),
    description="Sets a new deadline (the link stays the same) and notifies the invitee in the "
    "app. 409 invitation_closed once the attempt is submitted, or the invitation was revoked or "
    "disqualified; 409 for a deadline in the past.",
)
async def change_deadline(
    invitation_id: int,
    data: InvitationDeadline,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await recruiting.change_deadline(db, actor, invitation_id, data.expires_at)


@router.post(
    "/{invitation_id}/remind",
    response_model=Invitation,
    responses=errors(401, 403, 404, 409),
    description="An in-app reminder to the invitee; the link and deadline stay. 409 "
    "invitation_closed once submitted, revoked, disqualified or expired.",
)
async def remind(
    invitation_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await recruiting.remind(db, actor, invitation_id)


# THE INVITEE: public view of one invitation, then accept (signed in as the invited account)
@router.get(
    "/token/{token}",
    response_model=InvitationPublic,
    responses=errors(404, 410),
    description="Public, so the page can show who invited them before they sign in. 410: expired.",
)
async def open_invitation(token: str, db: AsyncSession = Depends(get_db, scope="function")):
    return await recruiting.open_invitation(db, token)


@router.post(
    "/token/{token}/accept",
    response_model=InvitationPublic,
    responses=errors(401, 403, 404, 409, 410),
    description="Starts the invited test (free: the organisation invited them) and returns its "
    "attempt_id; take it with /attempts/{attempt_id}/... Only the invited account may accept "
    "(another one is a 403). Accepting twice is fine; a revoked or completed invitation is a "
    "409; expired is a 410. Send back the consents_required the invitation lists (kind and "
    "version): each is recorded with the time, a hash of the IP address and the browser. An "
    "organisation assessment needs all of them (422 consent_required otherwise) and returns "
    "assessment_attempt_id: take it with /assessment-attempts/{id}. 409 not_available: "
    "outside the assessment's availability.",
)
async def accept_invitation(
    token: str,
    request: Request,
    data: InvitationAccept | None = Body(default=None),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await recruiting.accept_invitation(
        db,
        token,
        current_learner,
        data.consents if data else [],
        client_ip(request),
        request.headers.get("user-agent"),
        {k: v.value for k, v in data.claimed_levels.items()}
        if data and data.claimed_levels
        else None,
    )


# ACCOMMODATIONS: a candidate who cannot meet a monitoring requirement asks for an alternative
@router.post(
    "/token/{token}/accommodation",
    response_model=Accommodation,
    responses=errors(401, 403, 404, 409, 410, 422),
    description="The invited candidate asks the organisation for an accommodation (for "
    "example no camera, no fullscreen, more time) before starting. It can be changed while it "
    "waits. 409: the assessment has started or ended, or the request was already decided.",
)
async def request_accommodation(
    token: str,
    data: AccommodationRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await recruiting.accommodation_request(db, token, current_learner, data)


@router.get(
    "/{invitation_id}/accommodation",
    response_model=Accommodation,
    responses=errors(401, 403, 404),
    description="The candidate's accommodation request. 404: none was made.",
)
async def get_accommodation(
    invitation_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await accommodations.get(db, actor, invitation_id)


@router.patch(
    "/{invitation_id}/accommodation",
    response_model=Accommodation,
    responses=errors(401, 403, 404, 409, 422),
    description="Grants (with granted_overrides: camera_waived, fullscreen_waived, "
    "extra_minutes) or declines the request. Applies when the candidate starts; 409 once they "
    "have started.",
)
async def decide_accommodation(
    invitation_id: int,
    data: AccommodationDecision,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await recruiting.accommodation_decision(db, actor, invitation_id, data)
