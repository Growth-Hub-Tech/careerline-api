"""Server time for attempts. Browsers show a countdown corrected by the server_now in every
attempt response; the server alone decides when time is up."""

from datetime import UTC, datetime, timedelta

# An answer that left the browser before the end but arrives a moment late still counts
GRACE = timedelta(seconds=5)


def now() -> datetime:
    return datetime.now(UTC)


def accepts_answers(expires_at: datetime | None, at: datetime | None = None) -> bool:
    """Still open for answers (the grace included)."""
    return expires_at is None or (at or now()) < expires_at + GRACE


def is_over(expires_at: datetime | None, at: datetime | None = None) -> bool:
    return not accepts_answers(expires_at, at)


def ended_at(expires_at: datetime | None, at: datetime | None = None) -> datetime:
    """When the attempt ended: now, but never after its time ran out."""
    moment = at or now()
    return min(moment, expires_at) if expires_at is not None else moment


def duration_seconds(started_at: datetime, ended: datetime) -> int:
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=UTC)
    return max(0, int((ended - started_at).total_seconds()))
