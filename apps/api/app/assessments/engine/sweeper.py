"""Closing attempts whose time ran out while nobody had them open.

Every few minutes the expire_overdue_attempts job ends both kinds of attempt past their time
(and the grace): an adaptive test is scored on its answers, or EXPIRED with too few; an
organisation attempt is submitted with the answers saved. Each run queues the next in the same
transaction (one job per time slot, by its dedupe key); every process that runs jobs queues one
when it starts, so a restart restarts a chain that stopped.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments.engine import clock
from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.jobs.queue import enqueue
from app.jobs.registry import job
from app.models.assessments import AssessmentAttempt
from app.models.models import AttemptStatus, TestAttempt

logger = get_logger(__name__)

JOB_KIND = "expire_overdue_attempts"
EVERY = timedelta(minutes=5)
BATCH = 200


async def schedule_next(session: AsyncSession) -> int:
    slot = int(clock.now().timestamp() // EVERY.total_seconds()) + 1
    run_after = datetime.fromtimestamp(slot * EVERY.total_seconds(), tz=UTC)
    return await enqueue(
        session, JOB_KIND, {}, dedupe_key=f"{JOB_KIND}:{slot}", run_after=run_after
    )


async def schedule_sweeper() -> None:
    """For a process that runs jobs, when it starts. Without a database it only logs."""
    try:
        async with AsyncSessionLocal() as session:
            await schedule_next(session)
            await session.commit()
    except Exception as exc:
        logger.warning("sweeper_not_scheduled", error=type(exc).__name__)


async def sweep(session: AsyncSession) -> tuple[int, int]:
    """(adaptive tests ended, organisation attempts submitted)."""
    from app.assessments import fixed_form, test_taking_service

    cutoff = clock.now() - clock.GRACE
    tests = list(
        await session.scalars(
            select(TestAttempt)
            .where(
                TestAttempt.attempt_status == AttemptStatus.IN_PROGRESS,
                TestAttempt.test_format == "adaptive",
                TestAttempt.expires_at < cutoff,
            )
            .order_by(TestAttempt.attempt_id)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        )
    )
    for attempt in tests:
        await test_taking_service.expire(session, attempt)
    attempts = list(
        await session.scalars(
            select(AssessmentAttempt)
            .where(
                AssessmentAttempt.status == "in_progress",
                AssessmentAttempt.expires_at < cutoff,
            )
            .order_by(AssessmentAttempt.id)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        )
    )
    for row in attempts:
        await fixed_form.submit_locked(session, row, "time_up")
    return len(tests), len(attempts)


@job(JOB_KIND)
async def expire_overdue_attempts(session: AsyncSession, payload: dict[str, Any]) -> None:
    tests, attempts = await sweep(session)
    await schedule_next(session)
    if tests or attempts:
        logger.info("overdue_attempts_closed", tests=tests, organisation_attempts=attempts)
