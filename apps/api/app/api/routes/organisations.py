"""The organisation audit: the organisation, its team roster, audits, the capability
heatmap and targets. Always the caller's own organisation (another one's id is a 404).
Access: app/core/permissions.py."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_session, get_db
from app.api.routes.organisation_users import acting_member
from app.core.responses import EnvelopeRoute, errors
from app.organisations import audits, capability, profile, team
from app.organisations.access import Membership
from app.schemas.common import Page
from app.schemas.organisations import (
    Audit,
    AuditCreate,
    AuditDeltas,
    AuditRetest,
    AuditSummary,
    GroupBy,
    Heatmap,
    Organisation,
    OrganisationUpdate,
    RosterResult,
    RosterUpload,
    Targets,
    TargetsUpdate,
    TeamMember,
)

router = APIRouter(
    prefix="/organisations",
    tags=["Organisation audit"],
    route_class=EnvelopeRoute,
    dependencies=[Depends(get_current_session)],
)


# MY ORGANISATION: with its seats (seats_used = people on the roster)
@router.get(
    "/me",
    response_model=Organisation,
    responses=errors(401, 403),
    description="Owners, admins and recruiters. seats_total: how many people the team roster "
    "may hold.",
)
async def get_my_organisation(
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await team.get_organisation(db, actor.organisation_id)


# THE ORGANISATION'S PROFILE: owners and admins change it; the name stays unique (409)
@router.patch(
    "/{organisation_id}",
    response_model=Organisation,
    responses=errors(401, 403, 404, 409, 422),
    description="Owners and admins. Send only the fields to change. 409 "
    "organisation_name_taken: another organisation has this name (ignoring case and spacing).",
)
async def update_organisation(
    organisation_id: int,
    data: OrganisationUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    await profile.update_profile(db, actor.organisation_id, data.fields())
    return await team.get_organisation(db, actor.organisation_id)


# TEAM ROSTER: everyone the organisation tests, each mapped to a job role (PRD 7.2 step 1)
@router.get(
    "/{organisation_id}/members",
    response_model=Page[TeamMember],
    responses=errors(401, 403, 404, 422),
    description="Owners and admins. By name. department: only that department (any case). "
    "status follows the member's team invitations: not_invited, invited, in_progress, "
    "completed. latest_level: their newest team result in their role's main skill.",
)
async def list_team_members(
    organisation_id: int,
    department: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await team.list_members(db, actor.organisation_id, department, limit, offset)


# UPLOAD THE ROSTER: adds new people and updates existing ones (matched by email)
@router.post(
    "/{organisation_id}/members",
    response_model=RosterResult,
    responses=errors(400, 401, 402, 403, 404, 422),
    description="Owners and admins. Up to 1000 people. People already on the roster (same "
    "email, any case) get the uploaded name, department and role. 402 payment_required: more "
    "people than seats. 404: an unknown role_id. 400: the same email twice. In every error "
    "case nothing is saved.",
)
async def upload_roster(
    organisation_id: int,
    data: RosterUpload,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await team.upload_roster(db, actor.organisation_id, data)


# AUDITS: test the team for their roles, then compare with targets and the industry
@router.get(
    "/{organisation_id}/audits",
    response_model=Page[AuditSummary],
    responses=errors(401, 403, 404, 422),
    description="Owners and admins. Newest first.",
)
async def list_audits(
    organisation_id: int,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await audits.list_audits(db, actor.organisation_id, limit, offset)


@router.post(
    "/{organisation_id}/audits",
    status_code=201,
    response_model=Audit,
    responses=errors(400, 401, 403, 404, 422),
    description="Owners and admins. The audit's members are the roster people in role_ids "
    "(or member_ids, who must be on the roster and in those roles) whose role has a test. "
    "send_invitations=true (the default) emails each of them an invitation for every testable "
    "skill of their role (free for them, any account can accept it); false makes a draft: "
    "start it with POST .../audits/{audit_id}/start. 404: an unknown role or member. 400: a "
    "member outside the roles, nobody on the roster in those roles, or no test for them.",
)
async def start_audit(
    organisation_id: int,
    data: AuditCreate,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await audits.create_audit(db, actor, data)


@router.get(
    "/{organisation_id}/audits/{audit_id}",
    response_model=Audit,
    responses=errors(401, 403, 404),
    description="Owners and admins. status: draft, in_progress, or completed once every "
    "member has finished every test of the audit. benchmarks: one per role and skill with a "
    "finished test: the target level, the team's average score, how many reached the target, "
    "and the industry average (null until 5 people on CareerLine have a result in that skill).",
)
async def get_audit(
    organisation_id: int,
    audit_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await audits.get_audit(db, actor.organisation_id, audit_id)


# START A DRAFT: sends its invitations
@router.post(
    "/{organisation_id}/audits/{audit_id}/start",
    response_model=Audit,
    responses=errors(401, 403, 404, 409),
    description="Owners and admins. 409: already started.",
)
async def start_draft_audit(
    organisation_id: int,
    audit_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await audits.start_audit(db, actor, audit_id)


# RE-TEST: the same people and tests again, e.g. after training (PRD: pre/post re-test)
@router.post(
    "/{organisation_id}/audits/{audit_id}/retest",
    status_code=201,
    response_model=Audit,
    responses=errors(400, 401, 403, 404, 409, 422),
    description="Owners and admins. A new audit (baseline_audit_id = this one) for this audit's "
    "people (or member_ids: some of them) and the same tests. Its benchmarks carry "
    "baseline_average_score and score_delta; GET .../deltas shows each person's change. "
    "send_invitations=false makes a draft (start it with .../start). 409: the audit is still a "
    "draft. 400: a member who was not in the audit.",
)
async def retest_audit(
    organisation_id: int,
    audit_id: int,
    data: AuditRetest,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await audits.retest_audit(db, actor, audit_id, data)


@router.get(
    "/{organisation_id}/audits/{audit_id}/deltas",
    response_model=AuditDeltas,
    responses=errors(400, 401, 403, 404),
    description="Owners and admins. For a re-test: each person's newest score and level per "
    "skill in the baseline audit (before) and in this one (after), and the change "
    "(score_delta = after - before; null until both exist). By name. 400: not a re-test.",
)
async def get_audit_deltas(
    organisation_id: int,
    audit_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await audits.audit_deltas(db, actor.organisation_id, audit_id)


# CAPABILITY HEATMAP: rows by department, role or person; columns are skills
@router.get(
    "/{organisation_id}/heatmap",
    response_model=Heatmap,
    responses=errors(401, 403, 404, 422),
    description="Owners and admins. Columns: the skills of the people's roles. A cell averages "
    "the people's newest team result in that skill; level is that average's level; band "
    "compares it with the target (the organisation's target, else what the role needs; the "
    "highest in the row): strong meets it, developing is one level short, weak further, "
    "not_tested nobody has a result. department rows: key is the department in lower case "
    "(none: no department). audit_id: only that audit's people and results (null: everyone's "
    "newest team results).",
)
async def get_heatmap(
    organisation_id: int,
    group_by: GroupBy = "department",
    audit_id: int | None = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await capability.heatmap(db, actor.organisation_id, group_by, audit_id)


# TARGETS: the level each role should reach in each skill, and progress towards it
@router.get(
    "/{organisation_id}/targets",
    response_model=Targets,
    responses=errors(401, 403, 404),
    description="Owners and admins. By role, then skill. members_meeting: people in that role "
    "whose newest team result in that skill is at or above the target.",
)
async def get_targets(
    organisation_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await capability.get_targets(db, actor.organisation_id)


@router.put(
    "/{organisation_id}/targets",
    response_model=Targets,
    responses=errors(400, 401, 403, 404, 422),
    description="Owners and admins. Replaces all targets (an empty list clears them). Audit "
    "benchmarks and the heatmap use them instead of what the role needs. 400: the same role "
    "and skill twice. 404: an unknown role or skill. Nothing changes on an error.",
)
async def set_targets(
    organisation_id: int,
    data: TargetsUpdate,
    db: AsyncSession = Depends(get_db, scope="function"),
    actor: Membership = Depends(acting_member),
):
    return await capability.set_targets(db, actor.organisation_id, data)
