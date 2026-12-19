"""Figures about tests and organisation assessments for the platform admin, and closing an
organisation's assessments when it is deleted."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from sqlalchemy import Date, cast, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments import sharing
from app.models.assessments import Assessment, AssessmentAttempt, AssessmentVersion
from app.models.models import AttemptStatus, TestAttempt


@dataclass
class AssessmentStats:
    assessments_created: int = 0
    attempts_started: int = 0
    attempts_completed: int = 0
    # finished attempts per day, skill tests and organisation assessments together
    completed_by_day: dict[date, int] = field(default_factory=dict)


def _add(into: dict[date, int], rows) -> None:
    for day, count in rows:
        into[day] = into.get(day, 0) + int(count)


async def stats(db: AsyncSession, since: date, until: date) -> AssessmentStats:
    """Assessments created, attempts started and attempts finished in [since, until]."""
    out = AssessmentStats()
    created = cast(Assessment.created_at, Date)
    out.assessments_created = int(
        await db.scalar(select(func.count()).where(created >= since, created <= until)) or 0
    )
    test_start, test_end = cast(TestAttempt.start_time, Date), cast(TestAttempt.end_time, Date)
    org_start, org_end = (
        cast(AssessmentAttempt.started_at, Date),
        cast(AssessmentAttempt.submitted_at, Date),
    )
    for start in ((test_start, TestAttempt), (org_start, AssessmentAttempt)):
        column, table = start
        out.attempts_started += int(
            await db.scalar(
                select(func.count()).select_from(table).where(column >= since, column <= until)
            )
            or 0
        )
    test_done = await db.execute(
        select(test_end, func.count())
        .where(
            TestAttempt.attempt_status == AttemptStatus.COMPLETED,
            test_end >= since,
            test_end <= until,
        )
        .group_by(test_end)
    )
    _add(out.completed_by_day, test_done)
    org_done = await db.execute(
        select(org_end, func.count())
        .where(AssessmentAttempt.status == "submitted", org_end >= since, org_end <= until)
        .group_by(org_end)
    )
    _add(out.completed_by_day, org_done)
    out.attempts_completed = sum(out.completed_by_day.values())
    return out


@dataclass(frozen=True)
class OrganisationAssessmentCounts:
    assessments: int
    attempts_submitted: int


async def organisation_counts(
    db: AsyncSession, organisation_id: int
) -> OrganisationAssessmentCounts:
    assessments = await db.scalar(
        select(func.count()).where(Assessment.organisation_id == organisation_id)
    )
    submitted = await db.scalar(
        select(func.count())
        .select_from(AssessmentAttempt)
        .join(AssessmentVersion, AssessmentVersion.id == AssessmentAttempt.version_id)
        .join(Assessment, Assessment.id == AssessmentVersion.assessment_id)
        .where(
            Assessment.organisation_id == organisation_id, AssessmentAttempt.status == "submitted"
        )
    )
    return OrganisationAssessmentCounts(int(assessments or 0), int(submitted or 0))


@dataclass(frozen=True)
class Closed:
    versions_retired: int
    result_links_revoked: int


async def close_organisation(db: AsyncSession, organisation_id: int) -> Closed:
    """Retire every published version and archive every assessment of the organisation, and
    withdraw its results' public links. Candidates keep their attempts and results."""
    owned = select(Assessment.id).where(Assessment.organisation_id == organisation_id)
    retired = await db.execute(
        update(AssessmentVersion)
        .where(AssessmentVersion.assessment_id.in_(owned), AssessmentVersion.status == "published")
        .values(status="retired")
    )
    await db.execute(
        update(Assessment)
        .where(Assessment.organisation_id == organisation_id, Assessment.archived_at.is_(None))
        .values(archived_at=datetime.now(UTC))
    )
    revoked = await sharing.revoke_organisation_results(db, organisation_id)
    return Closed(int(retired.rowcount), revoked)  # type: ignore[attr-defined]
