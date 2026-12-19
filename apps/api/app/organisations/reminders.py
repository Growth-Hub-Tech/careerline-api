"""In-app reminders before an assessment invitation's deadline.

Every hour the invitation_reminders job looks at open invitations closing within the longest
reminder window and adds at most one reminder per invitation and window (the notice's dedupe
key). Each run queues the next in the same transaction; every process that runs jobs queues
one when it starts, so a restart restarts a chain that stopped.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments import builder
from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.jobs.queue import enqueue
from app.jobs.registry import job
from app.models.recruiting import Invitation
from app.organisations.recruiting import stages_of
from app.platform import notifications

logger = get_logger(__name__)

JOB_KIND = "invitation_reminders"
EVERY = timedelta(hours=1)
LONGEST_WINDOW = timedelta(days=30)  # MAX_REMINDER_DAYS in the version settings
BATCH = 500
OPEN_STAGES = frozenset({"invited", "accepted", "in_progress"})


def _now() -> datetime:
    return datetime.now(UTC)


def due_reminder(
    sent_at: datetime, expires_at: datetime, now: datetime, days_before: Sequence[int]
) -> int | None:
    """The reminder window now falls in (the closest to the deadline), or None.

    A window counts only if it opened after the invitation was sent: someone invited a day
    before the deadline is not reminded at once about the three-day window."""
    if now >= expires_at:
        return None
    started = [
        d
        for d in days_before
        if expires_at - timedelta(days=d) <= now and expires_at - timedelta(days=d) > sent_at
    ]
    return min(started) if started else None


async def schedule_next(session: AsyncSession) -> int:
    slot = int(_now().timestamp() // EVERY.total_seconds()) + 1
    run_after = datetime.fromtimestamp(slot * EVERY.total_seconds(), tz=UTC)
    return await enqueue(
        session, JOB_KIND, {}, dedupe_key=f"{JOB_KIND}:{slot}", run_after=run_after
    )


async def schedule_reminders() -> None:
    """For a process that runs jobs, when it starts. Without a database it only logs."""
    try:
        async with AsyncSessionLocal() as session:
            await schedule_next(session)
            await session.commit()
    except Exception as exc:
        logger.warning("reminders_not_scheduled", error=type(exc).__name__)


async def send_due(session: AsyncSession, now: datetime) -> int:
    """Adds the reminders due now; returns how many were added."""
    rows = list(
        await session.scalars(
            select(Invitation)
            .where(
                Invitation.assessment_version_id.is_not(None),
                Invitation.status.in_(("sent", "accepted")),
                Invitation.expires_at > now,
                Invitation.expires_at <= now + LONGEST_WINDOW,
            )
            .order_by(Invitation.expires_at)
            .limit(BATCH)
        )
    )
    stages = await stages_of(session, rows)
    facts = await builder.version_facts(
        session, {r.assessment_version_id for r in rows if r.assessment_version_id is not None}
    )
    added = 0
    for row in rows:
        if stages[row.id] not in OPEN_STAGES or row.assessment_version_id not in facts:
            continue
        days = builder.settings_of(facts[row.assessment_version_id][1])
        due = due_reminder(row.sent_at, row.expires_at, now, days.reminder_days_before_deadline)
        if due is None:
            continue
        added += await notifications.notify(
            session,
            email=row.email,
            kind="reminder",
            title="Your assessment closes soon",
            body=f"It closes on {row.expires_at:%d %b %Y at %H:%M} UTC.",
            invitation_id=row.id,
            dedupe_key=f"reminder:{row.id}:{due}",
        )
    return added


@job(JOB_KIND)
async def run(session: AsyncSession, payload: dict[str, Any]) -> None:
    added = await send_due(session, _now())
    await schedule_next(session)
    logger.info("invitation_reminders_sent", added=added)
