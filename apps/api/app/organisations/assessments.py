"""An organisation's assessments: the one way routes reach them.

Checks the feature flag and the caller's organisation, then calls the assessment engine
(app/assessments: builder, org_results). Invitations to an assessment are recruiting
invitations bound to its published version: they may go to an email with no account yet (the
invitee registers with that email to accept), one live invitation per person per assessment.
"""

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments import builder, fixed_form, org_results
from app.core import rate_limit
from app.core.exceptions import ConflictError, ForbiddenError
from app.core.logging import get_logger
from app.models.recruiting import Candidate, Invitation
from app.organisations.access import Membership
from app.organisations.recruiting import invitations_out
from app.platform import flags
from app.schemas.common import Page
from app.schemas.integrity import IntegrityReport, IntegrityReviewIn
from app.schemas.invitations import Invitation as InvitationOut
from app.schemas.org_assessments import (
    AssessmentCreate,
    AssessmentInvitationCreate,
    AssessmentPreview,
    AssessmentSettings,
    AssessmentUpdate,
    BulkInvitationCreate,
    BulkInvitationResult,
    BulkInvitationRow,
    CandidateResult,
    CandidateResultDetail,
    OrgAssessmentDetail,
    OrgAssessmentSummary,
    QuestionIn,
    VersionDetail,
)

logger = get_logger(__name__)

FLAG = "organisation_assessments"
# AI requests one organisation may start per hour, by kind (the AI spending limits in the admin
# area apply as well)
AI_LIMITS_PER_HOUR = {"generate": 20, "regenerate": 60, "ai_report": 60}


class FeatureDisabledError(ForbiddenError):
    code = "feature_disabled"


class AlreadyInvitedError(ConflictError):
    code = "already_invited"


async def _check(db: AsyncSession, actor: Membership) -> int:
    if not await flags.is_on(db, FLAG, actor.organisation_id):
        raise FeatureDisabledError("Assessments are not turned on for your organisation yet")
    return actor.organisation_id


async def _ai_allowance(db: AsyncSession, organisation_id: int, kind: str) -> None:
    result = await rate_limit.hit(
        db,
        rate_limit.bucket(f"org-ai-{kind}", str(organisation_id)),
        limit=AI_LIMITS_PER_HOUR[kind],
        window_seconds=3600,
    )
    if not result.allowed:
        raise rate_limit.limited_error(
            result, "Your organisation has made many AI requests this hour. Try again later."
        )


def _now() -> datetime:
    return datetime.now(UTC)


# ---------- assessments ----------


async def _invitation_counts(
    db: AsyncSession, organisation_id: int, assessment_ids: list[int]
) -> dict[int, int]:
    if not assessment_ids:
        return {}
    rows = await db.execute(
        select(Invitation.assessment_id, func.count())
        .where(
            Invitation.organisation_id == organisation_id,
            Invitation.assessment_id.in_(assessment_ids),
            Invitation.status != "revoked",
        )
        .group_by(Invitation.assessment_id)
    )
    return dict(rows.all())  # type: ignore[arg-type]


async def _summaries(
    db: AsyncSession, organisation_id: int, rows: list
) -> list[OrgAssessmentDetail]:
    ids = [a.id for a in rows]
    versions = await builder.versions_of(db, ids)
    summaries = {s.version_id: s for s in await builder.version_summaries(db, versions)}
    invited = await _invitation_counts(db, organisation_id, ids)
    attempts = await org_results.attempt_counts(db, ids)
    out = []
    for a in rows:
        mine = [v for v in versions if v.assessment_id == a.id]  # newest first
        published = next((v.id for v in mine if v.status == "published"), None)
        out.append(
            OrgAssessmentDetail(
                assessment_id=a.id,
                name=a.name,
                description=a.description,
                created_at=a.created_at,
                archived=a.archived_at is not None,
                published_version_id=published,
                latest_version=summaries[mine[0].id],
                invited=invited.get(a.id, 0),
                completed=attempts.get(a.id, (0, 0))[1],
                versions=[summaries[v.id] for v in mine],
            )
        )
    return out


async def list_assessments(
    db: AsyncSession, actor: Membership, archived: bool, limit: int, offset: int
) -> Page[OrgAssessmentSummary]:
    organisation_id = await _check(db, actor)
    rows, total = await builder.list_assessments(db, organisation_id, archived, limit, offset)
    items = [
        OrgAssessmentSummary(**d.model_dump(exclude={"versions"}))
        for d in await _summaries(db, organisation_id, rows)
    ]
    return Page[OrgAssessmentSummary](items=items, total=total, limit=limit, offset=offset)


async def get_assessment(
    db: AsyncSession, actor: Membership, assessment_id: int
) -> OrgAssessmentDetail:
    organisation_id = await _check(db, actor)
    row = await builder.own_assessment(db, organisation_id, assessment_id)
    (out,) = await _summaries(db, organisation_id, [row])
    return out


async def create_assessment(
    db: AsyncSession, actor: Membership, data: AssessmentCreate
) -> OrgAssessmentDetail:
    organisation_id = await _check(db, actor)
    row = await builder.create_assessment(db, organisation_id, actor.learner_id, data)
    (out,) = await _summaries(db, organisation_id, [row])
    return out


async def update_assessment(
    db: AsyncSession, actor: Membership, assessment_id: int, data: AssessmentUpdate
) -> OrgAssessmentDetail:
    organisation_id = await _check(db, actor)
    row = await builder.update_assessment(db, organisation_id, assessment_id, data)
    (out,) = await _summaries(db, organisation_id, [row])
    return out


async def set_archived(
    db: AsyncSession, actor: Membership, assessment_id: int, archived: bool
) -> OrgAssessmentDetail:
    organisation_id = await _check(db, actor)
    row = await builder.set_archived(db, organisation_id, assessment_id, archived)
    (out,) = await _summaries(db, organisation_id, [row])
    return out


# ---------- versions and questions ----------


async def get_version(
    db: AsyncSession, actor: Membership, assessment_id: int, version_id: int
) -> VersionDetail:
    organisation_id = await _check(db, actor)
    version = await builder.own_version(db, organisation_id, assessment_id, version_id)
    return await builder.version_out(db, version)


async def preview_version(
    db: AsyncSession, actor: Membership, assessment_id: int, version_id: int
) -> AssessmentPreview:
    """The version as a candidate will see it: no answer key, rubric or explanation."""
    organisation_id = await _check(db, actor)
    version = await builder.own_version(db, organisation_id, assessment_id, version_id)
    return await fixed_form.preview(db, version)


async def update_settings(
    db: AsyncSession,
    actor: Membership,
    assessment_id: int,
    version_id: int,
    settings: AssessmentSettings,
) -> VersionDetail:
    organisation_id = await _check(db, actor)
    version = await builder.update_settings(
        db, organisation_id, assessment_id, version_id, settings
    )
    return await builder.version_out(db, version)


async def clone_version(
    db: AsyncSession, actor: Membership, assessment_id: int, version_id: int
) -> VersionDetail:
    organisation_id = await _check(db, actor)
    version = await builder.clone_version(
        db, organisation_id, assessment_id, version_id, actor.learner_id
    )
    return await builder.version_out(db, version)


async def generate(
    db: AsyncSession, actor: Membership, assessment_id: int, version_id: int
) -> VersionDetail:
    organisation_id = await _check(db, actor)
    await _ai_allowance(db, organisation_id, "generate")
    version = await builder.start_generation(db, organisation_id, assessment_id, version_id)
    return await builder.version_out(db, version)


async def add_question(
    db: AsyncSession, actor: Membership, assessment_id: int, version_id: int, data: QuestionIn
) -> VersionDetail:
    organisation_id = await _check(db, actor)
    await builder.add_question(db, organisation_id, assessment_id, version_id, data)
    return await get_version(db, actor, assessment_id, version_id)


async def update_question(
    db: AsyncSession,
    actor: Membership,
    assessment_id: int,
    version_id: int,
    question_id: int,
    data: QuestionIn,
) -> VersionDetail:
    organisation_id = await _check(db, actor)
    await builder.update_question(db, organisation_id, assessment_id, version_id, question_id, data)
    return await get_version(db, actor, assessment_id, version_id)


async def delete_question(
    db: AsyncSession, actor: Membership, assessment_id: int, version_id: int, question_id: int
) -> VersionDetail:
    organisation_id = await _check(db, actor)
    await builder.delete_question(db, organisation_id, assessment_id, version_id, question_id)
    return await get_version(db, actor, assessment_id, version_id)


async def regenerate_question(
    db: AsyncSession, actor: Membership, assessment_id: int, version_id: int, question_id: int
) -> VersionDetail:
    organisation_id = await _check(db, actor)
    await _ai_allowance(db, organisation_id, "regenerate")
    await builder.regenerate_question(db, organisation_id, assessment_id, version_id, question_id)
    return await get_version(db, actor, assessment_id, version_id)


async def approve(
    db: AsyncSession, actor: Membership, assessment_id: int, version_id: int
) -> VersionDetail:
    organisation_id = await _check(db, actor)
    version = await builder.approve(
        db, organisation_id, assessment_id, version_id, actor.learner_id
    )
    return await builder.version_out(db, version)


async def publish(
    db: AsyncSession, actor: Membership, assessment_id: int, version_id: int
) -> VersionDetail:
    organisation_id = await _check(db, actor)
    version = await builder.publish(db, organisation_id, assessment_id, version_id)
    return await builder.version_out(db, version)


# ---------- invitations ----------


def _email(value: str) -> str:
    return value.strip().lower()


async def _candidate(db: AsyncSession, actor: Membership, email: str, full_name: str) -> Candidate:
    found = await db.scalar(
        select(Candidate).where(
            Candidate.organisation_id == actor.organisation_id, Candidate.email == email
        )
    )
    if found is not None:
        return found
    row = Candidate(
        organisation_id=actor.organisation_id,
        full_name=full_name.strip(),
        email=email,
        added_by=actor.learner_id,
        created_at=_now(),
    )
    db.add(row)
    await db.flush()
    return row


async def _send_one(
    db: AsyncSession,
    actor: Membership,
    assessment_id: int,
    version_id: int,
    first_skill: int,
    expires_at: datetime,
    email: str,
    full_name: str,
    message: str | None,
) -> Invitation:
    """One invitation, in a savepoint: a clash leaves everything else as it was."""
    try:
        async with db.begin_nested():
            candidate = await _candidate(db, actor, email, full_name)
            row = Invitation(
                token=secrets.token_urlsafe(32),
                organisation_id=actor.organisation_id,
                kind="candidate",
                candidate_id=candidate.id,
                email=email,
                full_name=full_name.strip(),
                skill_id=first_skill,
                message=message,
                status="sent",
                sent_by=actor.learner_id,
                sent_at=_now(),
                expires_at=expires_at,
                assessment_id=assessment_id,
                assessment_version_id=version_id,
            )
            db.add(row)
            await db.flush()
    except IntegrityError:
        raise AlreadyInvitedError(f"{email} already has an invitation to this assessment") from None
    return row


async def _target(
    db: AsyncSession, organisation_id: int, assessment_id: int, expires_in_days: int
) -> tuple[int, int, datetime]:
    """(version_id, first skill, when the invitations expire) for a published assessment."""
    _, version = await builder.published_version(db, organisation_id, assessment_id)
    settings = builder.settings_of(version)
    now = _now()
    expires = now + timedelta(days=expires_in_days)
    for limit in (settings.invitation_deadline, settings.available_until):
        if limit is not None:
            expires = min(expires, limit)
    if expires <= now:
        raise ConflictError("This assessment's invitation deadline has passed")
    return version.id, settings.skill_ids[0], expires


async def invite(
    db: AsyncSession, actor: Membership, assessment_id: int, data: AssessmentInvitationCreate
) -> InvitationOut:
    organisation_id = await _check(db, actor)
    version_id, skill, expires = await _target(
        db, organisation_id, assessment_id, data.expires_in_days
    )
    row = await _send_one(
        db,
        actor,
        assessment_id,
        version_id,
        skill,
        expires,
        _email(str(data.email)),
        data.full_name,
        data.message,
    )
    logger.info("assessment_invitation_sent", invitation_id=row.id, assessment_id=assessment_id)
    (out,) = await invitations_out(db, [row])
    return out


async def invite_many(
    db: AsyncSession, actor: Membership, assessment_id: int, data: BulkInvitationCreate
) -> BulkInvitationResult:
    """Every row is tried; a repeated or already-invited email is skipped, not an error."""
    organisation_id = await _check(db, actor)
    version_id, skill, expires = await _target(
        db, organisation_id, assessment_id, data.expires_in_days
    )
    rows: list[BulkInvitationRow] = []
    seen: set[str] = set()
    sent: list[tuple[int, Invitation]] = []
    for number, person in enumerate(data.invitations, start=1):
        email = _email(str(person.email))
        if email in seen:
            rows.append(
                BulkInvitationRow(
                    row=number, email=email, status="skipped", reason="repeated in this list"
                )
            )
            continue
        seen.add(email)
        try:
            row = await _send_one(
                db,
                actor,
                assessment_id,
                version_id,
                skill,
                expires,
                email,
                person.full_name,
                data.message,
            )
        except AlreadyInvitedError:
            rows.append(
                BulkInvitationRow(
                    row=number, email=email, status="skipped", reason="already invited"
                )
            )
            continue
        sent.append((len(rows), row))
        rows.append(BulkInvitationRow(row=number, email=email, status="sent"))
    for (index, row), out in zip(
        sent, await invitations_out(db, [r for _, r in sent]), strict=True
    ):
        rows[index].invitation_id, rows[index].invite_url = row.id, out.invite_url
    logger.info(
        "assessment_invitations_sent", assessment_id=assessment_id, sent=len(sent), rows=len(rows)
    )
    return BulkInvitationResult(sent=len(sent), skipped=len(rows) - len(sent), rows=rows)


async def list_invitations(
    db: AsyncSession,
    actor: Membership,
    assessment_id: int,
    status: str | None,
    limit: int,
    offset: int,
) -> Page[InvitationOut]:
    organisation_id = await _check(db, actor)
    await builder.own_assessment(db, organisation_id, assessment_id)
    where = [
        Invitation.organisation_id == organisation_id,
        Invitation.assessment_id == assessment_id,
    ]
    now = _now()
    if status == "sent":
        where += [Invitation.status == "sent", Invitation.expires_at > now]
    elif status == "expired":
        where += [Invitation.status == "sent", Invitation.expires_at <= now]
    elif status:
        where.append(Invitation.status == status)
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
    return Page[InvitationOut](
        items=await invitations_out(db, rows), total=total or 0, limit=limit, offset=offset
    )


# ---------- results ----------


async def list_results(
    db: AsyncSession,
    actor: Membership,
    assessment_id: int,
    *,
    version_id: int | None,
    status: org_results.ResultFilter,
    search: str | None,
    sort: org_results.ResultSort,
    limit: int,
    offset: int,
) -> Page[CandidateResult]:
    organisation_id = await _check(db, actor)
    await builder.own_assessment(db, organisation_id, assessment_id)
    items, total = await org_results.list_results(
        db,
        assessment_id,
        version_id=version_id,
        status=status,
        search=search,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return Page[CandidateResult](items=items, total=total, limit=limit, offset=offset)


async def result_detail(
    db: AsyncSession, actor: Membership, assessment_id: int, attempt_id: int
) -> CandidateResultDetail:
    organisation_id = await _check(db, actor)
    assessment = await builder.own_assessment(db, organisation_id, assessment_id)
    return await org_results.result_detail(db, assessment_id, assessment.name, attempt_id)


async def ai_report(
    db: AsyncSession, actor: Membership, assessment_id: int, attempt_id: int
) -> CandidateResultDetail:
    organisation_id = await _check(db, actor)
    assessment = await builder.own_assessment(db, organisation_id, assessment_id)
    await _ai_allowance(db, organisation_id, "ai_report")
    return await org_results.make_ai_report(
        db, assessment_id, assessment.name, attempt_id, organisation_id=organisation_id
    )


async def integrity_review(
    db: AsyncSession,
    actor: Membership,
    assessment_id: int,
    attempt_id: int,
    data: IntegrityReviewIn,
) -> IntegrityReport:
    organisation_id = await _check(db, actor)
    await builder.own_assessment(db, organisation_id, assessment_id)
    return await org_results.integrity_review(db, assessment_id, attempt_id, actor.learner_id, data)


async def results_csv(
    db: AsyncSession, actor: Membership, assessment_id: int, version_id: int | None
) -> tuple[str, str]:
    organisation_id = await _check(db, actor)
    assessment = await builder.own_assessment(db, organisation_id, assessment_id)
    body = await org_results.results_csv(db, assessment_id, version_id)
    slug = "".join(c if c.isalnum() else "-" for c in assessment.name.lower()).strip("-")
    return body, f"{slug or 'assessment'}-results.csv"
