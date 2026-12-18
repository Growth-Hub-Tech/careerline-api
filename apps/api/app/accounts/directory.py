"""The platform admin's view of people's accounts: search, suspension and sign-up figures."""

from datetime import UTC, date, datetime

from sqlalchemy import Date, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.session_service import revoke_all_sessions
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.models.models import Learner, LearnerStatus

logger = get_logger(__name__)


def _search(query, q: str | None):
    if not q:
        return query
    pattern = f"%{q.strip()}%"
    return query.where(or_(Learner.full_name.ilike(pattern), Learner.email.ilike(pattern)))


async def search(
    db: AsyncSession, q: str | None, limit: int, offset: int
) -> tuple[list[Learner], int]:
    """People whose name or email contains q (everyone without it), newest first."""
    total = await db.scalar(_search(select(func.count()).select_from(Learner), q))
    rows = await db.scalars(
        _search(select(Learner), q).order_by(Learner.learner_id.desc()).limit(limit).offset(offset)
    )
    return list(rows.all()), int(total or 0)


async def get(db: AsyncSession, learner_id: int, *, lock: bool = False) -> Learner:
    learner = await db.get(Learner, learner_id, with_for_update=lock)
    if learner is None:
        raise NotFoundError("No such account")
    return learner


async def set_suspended(db: AsyncSession, learner_id: int, suspended: bool) -> Learner:
    """Suspending ends every session at once; sign-in is refused until it is lifted."""
    learner = await get(db, learner_id, lock=True)
    if suspended and learner.suspended_at is None:
        learner.suspended_at = datetime.now(UTC)
        ended = await revoke_all_sessions(db, learner_id, "suspended")
        logger.info("account_suspended", learner_id=learner_id, sessions_ended=ended)
    elif not suspended and learner.suspended_at is not None:
        learner.suspended_at = None
        logger.info("account_unsuspended", learner_id=learner_id)
    await db.flush()
    return learner


async def stats(db: AsyncSession, since: date, until: date) -> tuple[int, dict[date, int]]:
    """Active individual accounts now, and sign-ups per day in [since, until]."""
    total = await db.scalar(
        select(func.count())
        .select_from(Learner)
        .where(Learner.account_kind == "individual", Learner.learner_status == LearnerStatus.ACTIVE)
    )
    day = cast(Learner.created_at, Date)
    rows = await db.execute(
        select(day, func.count()).where(day >= since, day <= until).group_by(day)
    )
    return int(total or 0), {row[0]: int(row[1]) for row in rows}
