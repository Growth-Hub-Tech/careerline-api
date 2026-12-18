"""System health for the admin area: the database, the job queue, AI and payments."""

import time
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import admin as ai_admin
from app.billing import reports
from app.jobs import queue
from app.schemas.admin_management import DatabaseHealth, Monitoring

RECENT_FAILURES = 10


async def _database(db: AsyncSession) -> DatabaseHealth:
    """A database that does not answer fails the whole request (the page shows the error)."""
    started = time.perf_counter()
    await db.execute(text("SELECT 1"))
    return DatabaseHealth(ok=True, latency_ms=round((time.perf_counter() - started) * 1000, 1))


async def monitoring(db: AsyncSession) -> Monitoring:
    database = await _database(db)
    failures, _ = await ai_admin.failures(db, RECENT_FAILURES, 0)
    return Monitoring(
        checked_at=datetime.now(UTC),
        database=database,
        jobs=await queue.health(db),
        ai=await ai_admin.health(db),
        payments=await reports.health(db),
        recent_ai_failures=failures,
    )
