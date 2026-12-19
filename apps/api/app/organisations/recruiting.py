"""Recruiting: candidates and invitations, always within the caller's organisation.

- A candidate is one email per organisation. Their status follows their invitations: completed
  when one is completed, in_progress when one is accepted, invited when one is waiting (sent and
  not expired), otherwise added.
- Invitations are in-app (nothing is emailed): the invitee sees an in-app notice and the
  invitation in GET /invitations/received. Any email can be invited as a candidate (they sign
  up from the link with that email); a shortlisted candidate and a team member need an account
  (409 no_account otherwise). Stages (invitation_stage) tell accepted, submitted and completed
  apart. POST /invitations (kind candidate) finds or adds the candidate by candidate_id or
  email. Revoking a sent or accepted invitation is allowed (again: no change); an expired or
  completed one is a 409.
- Another organisation's candidates and invitations are a 404, never a 403.
- The invitee: GET /invitations/token/{token} is public (who invited them, which test); accepting
  needs the invited account (another account is a 403), starts the invited test free of charge
  (the organisation invited them) and ties the invitation to that account. Expired: 410.
  Revoked or completed: 409.
"""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments import builder, fixed_form, integrity, org_results
from app.assessments.adaptive_engine import DEFAULT_PLAN
from app.assessments.test_taking_service import start_or_resume
from app.billing import catalogue, entitlements
from app.billing.entitlements import invitation_key
from app.core.config import settings
from app.core.exceptions import ConflictError, ExpiredError, ForbiddenError, NotFoundError
from app.core.logging import get_logger
from app.models.history import SkillHistory
from app.models.models import (
    AttemptStatus,
    Learner,
    LearnerStatus,
    LevelName,
    Skill,
    Subskill,
    TestAttempt,
)
from app.models.organisations import Organisation, OrganisationMember
from app.models.recruiting import Candidate, Invitation
from app.models.roles import JobRole, JobRoleSkill
from app.organisations import accommodations, consents
from app.platform import notifications
from app.schemas.common import Page
from app.schemas.integrity import (
    Accommodation,
    AccommodationDecision,
    AccommodationRequest,
    AccommodationStatus,
)
from app.schemas.invitations import Invitation as InvitationOut
from app.schemas.invitations import InvitationCreate, InvitationPublic, InvitationStage
from app.schemas.notifications import NoticeSummary
from app.schemas.org_assessments import (
    AttemptFacts,
    ConsentGiven,
    InvitedAssessment,
    InvitingOrganisation,
)
from app.schemas.recruiter import Candidate as CandidateOut
from app.schemas.recruiter import CandidateCreate, CandidateReport, CandidateTestResult
from app.services import reports, test_catalogue

logger = get_logger(__name__)

RECRUITER_SHORTLIST_LIMIT = 25  # a recruiter's shortlist (the organisation's candidates)


def _now() -> datetime:
    return datetime.now(UTC)


def _email(value: str) -> str:
    return value.strip().lower()


class NoAccountError(ConflictError):
    code = "no_account"


async def emails_with_accounts(db: AsyncSession, emails: set[str]) -> set[str]:
    """The (lowercase) emails of these that belong to an account that can sign in."""
    wanted = {_email(e) for e in emails}
    if not wanted:
        return set()
    found = await db.scalars(
        select(func.lower(Learner.email)).where(
            func.lower(Learner.email).in_(wanted),
            Learner.learner_status.is_distinct_from(LearnerStatus.INACTIVE),
        )
    )
    return set(found)


async def _require_account(db: AsyncSession, email: str) -> None:
    """Candidates and invitees are accounts: invitations are in-app."""
    if not await emails_with_accounts(db, {email}):
        raise NoAccountError(
            f"{email} has no CareerLine account yet. Ask them to sign up with this email, "
            "then invite them."
        )


def invite_url(token: str) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/invitations/{token}"


def invitation_status(row: Invitation) -> str:
    if row.status == "sent" and row.expires_at <= _now():
        return "expired"
    return row.status


def invitation_stage(
    row: Invitation, attempt: AttemptFacts | None, now: datetime
) -> InvitationStage:
    """Where an invitation is. Accepted, submitted and completed differ: submitted is handed in
    but not scored yet (written answers with the AI), completed is scored. A reviewer's
    disqualification outranks the rest; a revoked invitation stays revoked."""
    if row.status == "revoked":
        return "revoked"
    if attempt is not None:
        if attempt.integrity_status == "disqualified":
            return "disqualified"
        if attempt.status == "submitted":
            return "completed" if attempt.score is not None else "submitted"
        return "in_progress"
    if row.status == "completed":  # a skill-test invitation, finished outside this table
        return "completed"
    if row.expires_at <= now:
        return "expired"
    return "accepted" if row.status == "accepted" else "invited"


CLOSED_STAGES: frozenset[str] = frozenset({"submitted", "completed", "revoked", "disqualified"})


async def expired_unaccepted(db: AsyncSession, invitation_ids: list[int]) -> list[tuple[int, int]]:
    """(invitation id, organisation id) of these that expired without being accepted."""
    if not invitation_ids:
        return []
    rows = await db.execute(
        select(Invitation.id, Invitation.organisation_id).where(
            Invitation.id.in_(invitation_ids),
            Invitation.status == "sent",
            Invitation.expires_at <= _now(),
        )
    )
    return [(row.id, row.organisation_id) for row in rows]


async def stages_of(db: AsyncSession, rows: list[Invitation]) -> dict[int, InvitationStage]:
    facts = await org_results.attempt_facts(db, {r.id for r in rows})
    now = _now()
    return {r.id: invitation_stage(r, facts.get(r.id), now) for r in rows}


# ---------- candidates ----------


async def _role_titles(db: AsyncSession, role_ids: set[int]) -> dict[int, str]:
    if not role_ids:
        return {}
    rows = await db.execute(
        select(JobRole.role_id, JobRole.title).where(JobRole.role_id.in_(role_ids))
    )
    return {role_id: title for role_id, title in rows.all()}


LEVEL_ORDER = [level.value for level in LevelName]


def _meets(level: str, target: str | None) -> bool:
    """Without a role target, JUNIOR and up counts as a pass."""
    return LEVEL_ORDER.index(level) >= LEVEL_ORDER.index(target or "JUNIOR")


def fit_for(results: list[tuple[str, str | None]]) -> str:
    """(level, the role's target level or None) per result -> strong_fit when every level meets
    its target, possible_fit when the worst is one level short, otherwise not_a_fit. Without a
    target: MID and up strong, JUNIOR possible, BEGINNER not."""
    worst = 0
    for level, target in results:
        gap = LEVEL_ORDER.index(target or "MID") - LEVEL_ORDER.index(level)
        worst = max(worst, gap)
    return "strong_fit" if worst <= 0 else "possible_fit" if worst == 1 else "not_a_fit"


def _shared_with_recruiters(invitation: Invitation) -> bool:
    """the marker each result carries. Today a completed invited test is shared with the
    organisation that invited the candidate; nothing hides a result yet."""
    return invitation.status == "completed"


async def _completed_results(
    db: AsyncSession, candidates: list[Candidate]
) -> dict[int, list[tuple[CandidateTestResult, SkillHistory]]]:
    """Every finished invited test per candidate, newest first."""
    by_id = {c.id: c for c in candidates}
    out: dict[int, list[tuple[CandidateTestResult, SkillHistory]]] = {c.id: [] for c in candidates}
    if not by_id:
        return out
    rows = (
        await db.execute(
            select(Invitation, SkillHistory, Skill.skill_name)
            .join(SkillHistory, SkillHistory.attempt_id == Invitation.attempt_id)
            .join(Skill, Skill.skill_id == Invitation.skill_id)
            .where(Invitation.candidate_id.in_(by_id), Invitation.status == "completed")
            .order_by(SkillHistory.recorded_at.desc(), SkillHistory.id.desc())
        )
    ).all()
    role_ids = {c.role_id for c in candidates if c.role_id is not None}
    targets: dict[tuple[int, int], str] = {}
    if role_ids:
        for role_id, skill_id, target in (
            await db.execute(
                select(
                    JobRoleSkill.role_id, JobRoleSkill.skill_id, JobRoleSkill.target_level
                ).where(JobRoleSkill.role_id.in_(role_ids))
            )
        ).all():
            targets[(role_id, skill_id)] = target.value
    for invitation, history, skill_name in rows:
        candidate = by_id[invitation.candidate_id]
        target = (
            targets.get((candidate.role_id, invitation.skill_id))
            if candidate.role_id is not None
            else None
        )
        result = CandidateTestResult(
            test_id=test_catalogue.TEST_ID_OFFSET + invitation.skill_id,
            test_title=skill_name,
            level=history.level,
            percentage_score=float(history.score),
            passed=_meets(history.level.value, target),
            completed_at=history.recorded_at,
            result_id=history.attempt_id,
            shared=_shared_with_recruiters(invitation),
        )
        out[candidate.id].append((result, history))
    return out


async def latest_results(
    db: AsyncSession, candidates: list[Candidate]
) -> dict[int, CandidateTestResult]:
    """The newest finished invited test per candidate."""
    return {
        cid: results[0][0]
        for cid, results in (await _completed_results(db, candidates)).items()
        if results
    }


def _candidate_status(invitations: list[Invitation]) -> str:
    states = {invitation_status(i) for i in invitations}
    if "completed" in states:
        return "completed"
    if "accepted" in states:
        return "in_progress"
    if "sent" in states:
        return "invited"
    return "added"


async def _candidates_out(db: AsyncSession, rows: list[Candidate]) -> list[CandidateOut]:
    ids = [c.id for c in rows]
    invitations: dict[int, list[Invitation]] = {i: [] for i in ids}
    if ids:
        for inv in await db.scalars(select(Invitation).where(Invitation.candidate_id.in_(ids))):
            invitations[inv.candidate_id].append(inv)  # type: ignore[index]
    titles = await _role_titles(db, {c.role_id for c in rows if c.role_id is not None})
    results = await latest_results(db, rows)
    return [
        CandidateOut(
            candidate_id=c.id,
            full_name=c.full_name,
            email=c.email,
            role_id=c.role_id,
            role_title=titles.get(c.role_id) if c.role_id is not None else None,
            status=_candidate_status(invitations[c.id]),
            added_at=c.created_at,
            latest_result=results.get(c.id),
        )
        for c in rows
    ]


async def own_candidate(db: AsyncSession, organisation_id: int, candidate_id: int) -> Candidate:
    row = await db.get(Candidate, candidate_id)
    if row is None or row.organisation_id != organisation_id:
        raise NotFoundError(f"Candidate {candidate_id} not found")
    return row


async def list_candidates(
    db: AsyncSession, actor: OrganisationMember, status: str | None, limit: int, offset: int
) -> Page[CandidateOut]:
    rows = list(
        await db.scalars(
            select(Candidate)
            .where(Candidate.organisation_id == actor.organisation_id)
            .order_by(Candidate.created_at.desc(), Candidate.id.desc())
        )
    )
    items = await _candidates_out(db, rows)
    if status:
        items = [c for c in items if c.status == status]
    return Page[CandidateOut](
        items=items[offset : offset + limit], total=len(items), limit=limit, offset=offset
    )


async def get_candidate(
    db: AsyncSession, actor: OrganisationMember, candidate_id: int
) -> CandidateOut:
    row = await own_candidate(db, actor.organisation_id, candidate_id)
    (out,) = await _candidates_out(db, [row])
    return out


async def _check_role(db: AsyncSession, role_id: int | None) -> None:
    if role_id is not None and await db.get(JobRole, role_id) is None:
        raise NotFoundError(f"Role {role_id} not found")


class ShortlistFullError(ConflictError):
    code = "shortlist_full"


async def add_candidate(
    db: AsyncSession, actor: OrganisationMember, data: CandidateCreate
) -> CandidateOut:
    await _check_role(db, data.role_id)
    email = _email(str(data.email))
    # one at a time per organisation, so the shortlist limit holds under concurrent adds
    await db.execute(
        select(Organisation.id).where(Organisation.id == actor.organisation_id).with_for_update()
    )
    exists = await db.scalar(
        select(Candidate.id).where(
            Candidate.organisation_id == actor.organisation_id, Candidate.email == email
        )
    )
    if exists is not None:
        raise ConflictError(f"{email} is already one of your candidates (candidate {exists})")
    await _require_account(db, email)
    limit = RECRUITER_SHORTLIST_LIMIT
    count = await db.scalar(
        select(func.count(Candidate.id)).where(Candidate.organisation_id == actor.organisation_id)
    )
    if (count or 0) >= limit:
        raise ShortlistFullError(
            f"Your shortlist is full: it holds {limit} candidates",
            details={"limit": limit, "count": count},
        )
    row = Candidate(
        organisation_id=actor.organisation_id,
        full_name=data.full_name.strip(),
        email=email,
        role_id=data.role_id,
        added_by=actor.learner_id,
        created_at=_now(),
    )
    db.add(row)
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError:
        raise ConflictError(f"{email} is already one of your candidates") from None
    (out,) = await _candidates_out(db, [row])
    return out


# ---------- invitations ----------


async def _skill_names(db: AsyncSession, skill_ids: set[int]) -> dict[int, str]:
    if not skill_ids:
        return {}
    rows = await db.execute(
        select(Skill.skill_id, Skill.skill_name).where(Skill.skill_id.in_(skill_ids))
    )
    return {skill_id: name for skill_id, name in rows.all()}


def _invitation_out(
    row: Invitation,
    skill_name: str,
    assessment_name: str | None = None,
    assessment_attempt_id: int | None = None,
    accommodation_status: AccommodationStatus | None = None,
    stage: InvitationStage | None = None,
    last_notice: NoticeSummary | None = None,
) -> InvitationOut:
    status = invitation_status(row)
    return InvitationOut(
        invitation_id=row.id,
        token=row.token,
        kind=row.kind,
        status=status,
        email=row.email,
        full_name=row.full_name,
        test_id=test_catalogue.TEST_ID_OFFSET + row.skill_id,
        test_title=skill_name,
        candidate_id=row.candidate_id,
        organisation_id=row.organisation_id,
        attempt_id=row.attempt_id,
        result_id=row.attempt_id if status == "completed" else None,
        invite_url=invite_url(row.token),
        sent_at=row.sent_at,
        accepted_at=row.accepted_at,
        completed_at=row.completed_at,
        expires_at=row.expires_at,
        assessment_id=row.assessment_id,
        assessment_version_id=row.assessment_version_id,
        assessment_name=assessment_name,
        assessment_attempt_id=assessment_attempt_id,
        opened_at=row.opened_at,
        resent_count=row.resent_count or 0,
        accommodation_status=accommodation_status,
        stage=stage,
        last_notice=last_notice,
    )


async def invitations_out(db: AsyncSession, rows: list[Invitation]) -> list[InvitationOut]:
    names = await _skill_names(db, {r.skill_id for r in rows})
    facts = await builder.version_facts(
        db, {r.assessment_version_id for r in rows if r.assessment_version_id is not None}
    )
    assessment_ids = {r.id for r in rows if r.assessment_version_id is not None}
    attempts = await fixed_form.attempt_ids_for_invitations(db, assessment_ids)
    asked = await accommodations.for_invitations(db, assessment_ids)
    stages = await stages_of(db, rows)
    notices = await notifications.latest_by_invitation(db, {r.id for r in rows})
    return [
        _invitation_out(
            r,
            names.get(r.skill_id, ""),
            facts[r.assessment_version_id][0].name if r.assessment_version_id in facts else None,
            attempts.get(r.id),
            asked[r.id].status if r.id in asked else None,
            stages[r.id],
            notices.get(r.id),
        )
        for r in rows
    ]


async def _candidate_for(
    db: AsyncSession, actor: OrganisationMember, data: InvitationCreate, email: str
) -> Candidate:
    if data.candidate_id is not None:
        return await own_candidate(db, actor.organisation_id, data.candidate_id)
    found = await db.scalar(
        select(Candidate).where(
            Candidate.organisation_id == actor.organisation_id, Candidate.email == email
        )
    )
    if found is not None:
        return found
    row = Candidate(
        organisation_id=actor.organisation_id,
        full_name=data.full_name.strip(),
        email=email,
        added_by=actor.learner_id,
        created_at=_now(),
    )
    db.add(row)
    await db.flush()
    return row


async def send_invitation(
    db: AsyncSession, actor: OrganisationMember, data: InvitationCreate
) -> InvitationOut:
    if data.organisation_id is not None and data.organisation_id != actor.organisation_id:
        raise NotFoundError(f"Organisation {data.organisation_id} not found")
    test = await test_catalogue.get_test(db, data.test_id)  # 404 for a test nobody can take
    email = _email(str(data.email))
    if data.kind != "candidate":  # a candidate signs up from the link; team members have accounts
        await _require_account(db, email)
    candidate_id = None
    if data.kind == "candidate":
        candidate = await _candidate_for(db, actor, data, email)
        candidate_id = candidate.id
    now = _now()
    row = Invitation(
        token=secrets.token_urlsafe(32),
        organisation_id=actor.organisation_id,
        kind=data.kind,
        candidate_id=candidate_id,
        email=email,
        full_name=data.full_name.strip(),
        skill_id=test.skill_id,
        message=data.message,
        status="sent",
        sent_by=actor.learner_id,
        sent_at=now,
        expires_at=now + timedelta(days=data.expires_in_days),
    )
    db.add(row)
    await db.flush()
    await notify_invited(db, row)
    logger.info("invitation_sent", invitation_id=row.id, organisation_id=actor.organisation_id)
    (out,) = await invitations_out(db, [row])
    return out


async def _own_invitation(
    db: AsyncSession, actor: OrganisationMember, invitation_id: int
) -> Invitation:
    row = await db.get(Invitation, invitation_id)
    if row is None or row.organisation_id != actor.organisation_id:
        raise NotFoundError(f"Invitation {invitation_id} not found")
    return row


async def list_invitations(
    db: AsyncSession, actor: OrganisationMember, limit: int, offset: int
) -> Page[InvitationOut]:
    where = Invitation.organisation_id == actor.organisation_id
    total = await db.scalar(select(func.count()).select_from(Invitation).where(where))
    rows = list(
        await db.scalars(
            select(Invitation)
            .where(where)
            .order_by(Invitation.sent_at.desc(), Invitation.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return Page[InvitationOut](
        items=await invitations_out(db, rows), total=total or 0, limit=limit, offset=offset
    )


async def get_invitation(
    db: AsyncSession, actor: OrganisationMember, invitation_id: int
) -> InvitationOut:
    (out,) = await invitations_out(db, [await _own_invitation(db, actor, invitation_id)])
    return out


async def revoke_invitation(
    db: AsyncSession, actor: OrganisationMember, invitation_id: int
) -> InvitationOut:
    row = await _own_invitation(db, actor, invitation_id)
    status = invitation_status(row)
    if status in ("expired", "completed"):
        raise ConflictError(f"This invitation is {status}: it cannot be revoked")
    if status != "revoked":
        row.status, row.revoked_at = "revoked", _now()
        await db.flush()
        # an invitation never accepted gives its credit back (an accepted one was used)
        if row.accepted_at is None:
            await entitlements.release(
                db, row.organisation_id, catalogue.ORG_INVITATION, invitation_key(row.id)
            )
        await notifications.notify(
            db,
            email=row.email,
            kind="revoked",
            title="An invitation was withdrawn",
            body="The organisation withdrew this invitation. Its link no longer works.",
            invitation_id=row.id,
        )
    (out,) = await invitations_out(db, [row])
    return out


async def accommodation_request(
    db: AsyncSession, token: str, learner: Learner, data: AccommodationRequest
) -> Accommodation:
    row = await _by_token(db, token, lock=True)
    started = row.id in await fixed_form.attempt_ids_for_invitations(db, {row.id})
    return await accommodations.request(db, row, learner, data, started=started)


async def accommodation_decision(
    db: AsyncSession, actor: OrganisationMember, invitation_id: int, data: AccommodationDecision
) -> Accommodation:
    started = invitation_id in await fixed_form.attempt_ids_for_invitations(db, {invitation_id})
    return await accommodations.decide(db, actor, invitation_id, data, started=started)


# ---------- the invitee ----------


async def _by_token(db: AsyncSession, token: str, *, lock: bool = False) -> Invitation:
    query = select(Invitation).where(Invitation.token == token)
    if lock:
        query = query.with_for_update()
    row = await db.scalar(query)
    if row is None:
        raise NotFoundError("This invitation link is not valid")
    if invitation_status(row) == "expired":
        raise ExpiredError("This invitation has expired. Ask for a new one.")
    return row


def _invited_assessment(facts: tuple) -> InvitedAssessment:
    assessment, version, skills = facts
    settings = builder.settings_of(version)
    return InvitedAssessment(
        assessment_id=assessment.id,
        name=assessment.name,
        description=assessment.description,
        assessment_type=settings.assessment_type,
        skills=skills,
        skill_ids=settings.skill_ids,
        question_count=settings.question_count,
        time_limit_minutes=settings.time_limit_minutes,
        available_from=settings.available_from,
        available_until=settings.available_until,
    )


async def _publics(db: AsyncSession, rows: list[Invitation]) -> list[InvitationPublic]:
    if not rows:
        return []
    organisations = {
        o.id: o
        for o in await db.scalars(
            select(Organisation).where(Organisation.id.in_({r.organisation_id for r in rows}))
        )
    }
    names = await _skill_names(db, {r.skill_id for r in rows})
    facts = await builder.version_facts(
        db, {r.assessment_version_id for r in rows if r.assessment_version_id is not None}
    )
    assessment_ids = {r.id for r in rows if r.assessment_version_id is not None}
    attempts = await fixed_form.attempt_ids_for_invitations(db, assessment_ids)
    asked = await accommodations.for_invitations(db, assessment_ids)
    out = []
    for row in rows:
        organisation = organisations.get(row.organisation_id)
        name = organisation.name if organisation else ""
        assessment = (
            _invited_assessment(facts[row.assessment_version_id])
            if row.assessment_version_id in facts
            else None
        )
        out.append(
            InvitationPublic(
                token=row.token,
                status=invitation_status(row),
                invited_by=name,
                full_name=row.full_name,
                test_id=test_catalogue.TEST_ID_OFFSET + row.skill_id,
                test_title=assessment.name if assessment else names.get(row.skill_id, ""),
                duration_minutes=assessment.time_limit_minutes
                if assessment
                else DEFAULT_PLAN.minutes,
                message=row.message,
                expires_at=row.expires_at,
                attempt_id=row.attempt_id,
                email=row.email,
                organisation=InvitingOrganisation(
                    name=name,
                    description=organisation.description,
                    industry=organisation.industry,
                    website=organisation.website,
                    country=organisation.country,
                )
                if organisation
                else None,
                assessment=assessment,
                assessment_attempt_id=attempts.get(row.id),
                consents_required=consents.requirements(name),
                monitoring=integrity.effective_policy(
                    builder.settings_of(facts[row.assessment_version_id][1]).monitoring,
                    asked[row.id].granted_overrides
                    if row.id in asked and asked[row.id].status == "granted"
                    else None,
                )
                if row.assessment_version_id in facts
                else None,
                accommodation=asked.get(row.id),
            )
        )
    return out


async def _public(db: AsyncSession, row: Invitation) -> InvitationPublic:
    return (await _publics(db, [row]))[0]


async def open_invitation(db: AsyncSession, token: str) -> InvitationPublic:
    row = await _by_token(db, token)
    if row.opened_at is None and row.status == "sent":
        row.opened_at = _now()
        await db.flush()
    await notifications.mark_opened(db, row.id)
    out = await _public(db, row)
    out.has_account = bool(await emails_with_accounts(db, {row.email}))
    return out


async def invited_email(db: AsyncSession, token: str) -> str:
    """The email an open invitation was sent to (signing up from its link must use it)."""
    row = await _by_token(db, token)
    return row.email


async def received_invitations(
    db: AsyncSession, learner: Learner, limit: int, offset: int
) -> Page[InvitationPublic]:
    """The invitations sent to the learner's email, newest first (revoked ones are left out)."""
    where = (Invitation.email == _email(learner.email), Invitation.status != "revoked")
    total = await db.scalar(select(func.count()).select_from(Invitation).where(*where))
    rows = list(
        await db.scalars(
            select(Invitation)
            .where(*where)
            .order_by(Invitation.sent_at.desc(), Invitation.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return Page[InvitationPublic](
        items=await _publics(db, rows), total=total or 0, limit=limit, offset=offset
    )


async def accept_invitation(
    db: AsyncSession,
    token: str,
    learner: Learner,
    given: list[ConsentGiven] | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
    claimed_levels: dict[int, str] | None = None,
) -> InvitationPublic:
    learner_id = learner.learner_id
    row = await _by_token(db, token, lock=True)
    if row.email != _email(learner.email):
        raise ForbiddenError("This invitation is for another account")
    if row.status in ("revoked", "completed"):
        raise ConflictError(f"This invitation is {row.status}")
    if row.assessment_version_id is not None:
        return await _accept_assessment(
            db, row, learner_id, given or [], ip, user_agent, claimed_levels
        )
    await consents.record(db, row.id, learner_id, given or [], ip, user_agent)
    if row.status == "accepted":
        if row.accepted_by != learner_id:
            raise ConflictError("This invitation was already accepted by another account")
        attempt = await db.get(TestAttempt, row.attempt_id) if row.attempt_id else None
        if attempt is not None and attempt.attempt_status == AttemptStatus.IN_PROGRESS:
            return await _public(db, row)
        # the test was cancelled or ran out before a result: start it again
    state = await start_or_resume(db, learner_id, row.skill_id, charge=False)
    row.status, row.accepted_at, row.accepted_by = "accepted", _now(), learner_id
    row.attempt_id = state.attempt_id
    await db.flush()
    logger.info("invitation_accepted", invitation_id=row.id, attempt_id=row.attempt_id)
    return await _public(db, row)


async def _accept_assessment(
    db: AsyncSession,
    row: Invitation,
    learner_id: int,
    given: list[ConsentGiven],
    ip: str | None,
    user_agent: str | None,
    claimed_levels: dict[int, str] | None = None,
) -> InvitationPublic:
    """An organisation assessment: every consent first, then its one attempt."""
    if row.status == "accepted" and row.accepted_by != learner_id:
        raise ConflictError("This invitation was already accepted by another account")
    consents.require_all(given)
    await consents.record(db, row.id, learner_id, given, ip, user_agent)
    assert row.assessment_version_id is not None
    attempt = await fixed_form.start_for_invitation(
        db,
        row.assessment_version_id,
        learner_id,
        row.id,
        monitoring_consent=next((g.version for g in given if g.kind == "monitoring"), None),
        overrides=await accommodations.granted_overrides(db, row.id),
        claimed_levels=claimed_levels,
    )
    if row.status != "accepted":
        row.status, row.accepted_at, row.accepted_by = "accepted", _now(), learner_id
    await db.flush()
    logger.info("invitation_accepted", invitation_id=row.id, assessment_attempt_id=attempt.id)
    return await _public(db, row)


async def resend_invitation(
    db: AsyncSession, actor: OrganisationMember, invitation_id: int
) -> InvitationOut:
    """A new link (the old one stops working) and a new expiry, as long as the original."""
    row = await db.scalar(
        select(Invitation).where(Invitation.id == invitation_id).with_for_update()
    )
    if row is None or row.organisation_id != actor.organisation_id:
        raise NotFoundError(f"Invitation {invitation_id} not found")
    status = invitation_status(row)
    if status not in ("sent", "expired"):
        raise ConflictError(f"This invitation is {status}: only a waiting or expired one is resent")
    now = _now()
    expires = now + max(row.expires_at - row.sent_at, timedelta(days=1))
    if row.assessment_version_id is not None:
        facts = await builder.version_facts(db, {row.assessment_version_id})
        if row.assessment_version_id in facts:
            settings = builder.settings_of(facts[row.assessment_version_id][1])
            for limit in (settings.invitation_deadline, settings.available_until):
                if limit is not None:
                    expires = min(expires, limit)
        if expires <= now:
            raise ConflictError("The assessment's invitation deadline has passed")
    row.token = secrets.token_urlsafe(32)
    row.expires_at, row.opened_at = expires, None
    row.resent_count = (row.resent_count or 0) + 1
    row.last_resent_at = now
    await db.flush()
    await notify_invited(db, row)
    logger.info("invitation_resent", invitation_id=row.id, count=row.resent_count)
    (out,) = await invitations_out(db, [row])
    return out


async def notify_invited(db: AsyncSession, row: Invitation) -> None:
    await notifications.notify(
        db,
        email=row.email,
        kind="invitation",
        title="You have a new invitation",
        body=f"Open it before {row.expires_at:%d %b %Y}.",
        invitation_id=row.id,
    )


class InvitationClosedError(ConflictError):
    code = "invitation_closed"


async def _open_for_change(
    db: AsyncSession, actor: OrganisationMember, invitation_id: int
) -> Invitation:
    row = await db.scalar(
        select(Invitation).where(Invitation.id == invitation_id).with_for_update()
    )
    if row is None or row.organisation_id != actor.organisation_id:
        raise NotFoundError(f"Invitation {invitation_id} not found")
    stage = (await stages_of(db, [row]))[row.id]
    if stage in CLOSED_STAGES:
        raise InvitationClosedError(f"This invitation is {stage}: it no longer changes")
    return row


async def change_deadline(
    db: AsyncSession, actor: OrganisationMember, invitation_id: int, expires_at: datetime
) -> InvitationOut:
    """A new deadline (the link stays the same); refused once the attempt was handed in."""
    row = await _open_for_change(db, actor, invitation_id)
    if expires_at <= _now():
        raise ConflictError("The deadline must be in the future")
    row.expires_at = expires_at
    await db.flush()
    await notifications.notify(
        db,
        email=row.email,
        kind="deadline_changed",
        title="Your invitation's deadline changed",
        body=f"It now closes on {expires_at:%d %b %Y at %H:%M} UTC.",
        invitation_id=row.id,
    )
    logger.info("invitation_deadline_changed", invitation_id=row.id)
    (out,) = await invitations_out(db, [row])
    return out


async def remind(db: AsyncSession, actor: OrganisationMember, invitation_id: int) -> InvitationOut:
    """A notice to the invitee; the link and deadline stay as they are."""
    row = await _open_for_change(db, actor, invitation_id)
    if row.expires_at <= _now():
        raise InvitationClosedError("This invitation has expired: change its deadline first")
    await notifications.notify(
        db,
        email=row.email,
        kind="reminder",
        title="A reminder about your invitation",
        body=f"It closes on {row.expires_at:%d %b %Y at %H:%M} UTC.",
        invitation_id=row.id,
    )
    logger.info("invitation_reminded", invitation_id=row.id)
    (out,) = await invitations_out(db, [row])
    return out


# ---------- the candidate report ----------


async def candidate_report(
    db: AsyncSession, actor: OrganisationMember, candidate_id: int, link_for: Any
) -> CandidateReport:
    candidate = await own_candidate(db, actor.organisation_id, candidate_id)
    results = (await _completed_results(db, [candidate]))[candidate.id]
    if not results:
        raise NotFoundError(f"Candidate {candidate_id} has not finished an invited test yet")
    titles = await _role_titles(db, {candidate.role_id} if candidate.role_id else set())
    targets: dict[int, str] = {}
    if candidate.role_id is not None:
        targets = {
            skill_id: target.value
            for skill_id, target in (
                await db.execute(
                    select(JobRoleSkill.skill_id, JobRoleSkill.target_level).where(
                        JobRoleSkill.role_id == candidate.role_id
                    )
                )
            ).all()
        }
    latest_per_test: dict[int, tuple[CandidateTestResult, SkillHistory]] = {}
    for result, history in results:  # newest first: keep each test's newest
        latest_per_test.setdefault(result.test_id, (result, history))
    fit = fit_for(
        [
            (r.level.value, targets.get(r.test_id - test_catalogue.TEST_ID_OFFSET))
            for r, _ in latest_per_test.values()
        ]
    )
    newest, history = results[0]
    subskills = await _subskill_names(db, set(history.strengths) | set(history.weaknesses))
    summary = f"Confirmed {newest.level.value} in {newest.test_title}"
    strong = [subskills[i] for i in history.strengths if i in subskills]
    weak = [subskills[i] for i in history.weaknesses if i in subskills]
    if strong:
        summary += f": strong on {', '.join(strong)}"
    if weak:
        summary += f"{',' if strong else ':'} developing on {', '.join(weak)}"
    report = await reports.recruiter_report_link(db, newest.result_id, link_for)
    return CandidateReport(
        candidate_id=candidate.id,
        full_name=candidate.full_name,
        role_title=titles.get(candidate.role_id) if candidate.role_id is not None else None,
        fit=fit,
        summary=summary + ".",
        results=[r for r, _ in results],
        report_url=report,
    )


async def _subskill_names(db: AsyncSession, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = await db.execute(
        select(Subskill.subskill_id, Subskill.subskill_name).where(Subskill.subskill_id.in_(ids))
    )
    return {i: name for i, name in rows.all()}
