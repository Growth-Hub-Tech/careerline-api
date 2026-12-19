"""What the two attempt routers share for integrity events (not a router of its own)."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments import integrity
from app.core import rate_limit
from app.models.models import Learner
from app.schemas.integrity import IntegrityDecision, IntegrityEventBatch

EVENTS_DESCRIPTION = (
    "Monitoring events the browser saw (up to 20 at a time), in order. The server counts them "
    "against the attempt's policy and answers whether to show a warning, with the message. "
    "Evidence for review, not proof; a flag is for a person to review and nothing is "
    "disqualified automatically. Only while the attempt is in progress (409 "
    "attempt_not_in_progress) and only after monitoring was consented to (409 "
    "monitoring_not_consented); an event type the policy does not monitor is a 422 "
    "event_not_monitored. meta keeps only browser, browser_version, os, device_type, viewport "
    "and fullscreen_supported. At most 30 calls a minute per attempt."
)


async def record(
    db: AsyncSession, kind: str, attempt_id: int, learner: Learner, data: IntegrityEventBatch
) -> IntegrityDecision:
    limited = await rate_limit.hit(
        db,
        rate_limit.bucket("integrity_events", f"{kind}:{attempt_id}"),
        limit=integrity.RATE_LIMIT_PER_MINUTE,
        window_seconds=60,
    )
    if not limited.allowed:
        raise rate_limit.limited_error(limited, "Too many monitoring reports. Slow down.")
    return await integrity.record_events(db, kind, attempt_id, learner.learner_id, data)
