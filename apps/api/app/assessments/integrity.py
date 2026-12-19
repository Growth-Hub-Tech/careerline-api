"""Assessment integrity monitoring: which events count, the server's warnings and status, the
organisation's review.

The browser only reports; the server counts and decides. Nothing is decided automatically
beyond a flag: a flag is evidence for a person to review, and only a reviewer who upholds it
disqualifies (when the version's policy says disqualify). A browser cannot prevent or see
screenshots, other devices or the operating system, so this is never called proctoring.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments import sharing
from app.assessments.engine import clock
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.logging import get_logger
from app.models.assessments import AssessmentAttempt
from app.models.integrity import AttemptIntegrityEvent
from app.models.models import AttemptStatus, TestAttempt
from app.schemas.integrity import (
    AccommodationOverrides,
    EventType,
    IntegrityDecision,
    IntegrityEventBatch,
    IntegrityEventOut,
    IntegrityMeta,
    IntegrityReport,
    IntegrityReviewIn,
    IntegrityStatus,
    MonitoringNotice,
    MonitoringPolicy,
    Thresholds,
)

logger = get_logger(__name__)

AttemptKind = str  # "test" (test_attempt) | "org" (assessment_attempts), as in attempt_requests
Attempt = TestAttempt | AssessmentAttempt

INDIVIDUAL_CONSENT_VERSION = "2026-12-15"
# An individual skill test: tab switches and fullscreen exits are recorded and the person is
# told, with no flag and no penalty
INDIVIDUAL_POLICY = MonitoringPolicy(
    consent_required=True,
    track_visibility=True,
    track_clipboard=False,
    thresholds=Thresholds(warn_from=1, flag_after=100, action="none"),
)
INDIVIDUAL_NOTICE = (
    "While you take this test, CareerLine records when you switch away from its tab or window "
    "and when you leave fullscreen, with your browser's name and version, operating system and "
    "screen size. You will see a notice when this happens; it does not change your result. "
    "Nothing is recorded from your camera or microphone. Browser monitoring cannot see "
    "everything (other devices, screenshots, other programs), so it is not proctoring."
)
# Kinds that are recorded but never counted
INFORMATIONAL: frozenset[str] = frozenset({"interruption", "camera_check_passed"})
STATUS_RANK: dict[str, int] = {"clear": 0, "warned": 1, "flagged": 2, "disqualified": 3}
LABELS: dict[str, str] = {
    "visibility_hidden": "Leaving the assessment tab",
    "window_blur": "Switching to another window",
    "fullscreen_exit": "Leaving fullscreen",
    "copy": "Copying",
    "paste": "Pasting",
    "cut": "Cutting",
    "camera_unavailable": "The camera becoming unavailable",
}
RATE_LIMIT_PER_MINUTE = 30


class MonitoringNotConsentedError(ConflictError):
    code = "monitoring_not_consented"


class AttemptNotInProgressError(ConflictError):
    code = "attempt_not_in_progress"


class EventNotMonitoredError(AppError):
    status_code = 422
    code = "event_not_monitored"


class ConsentOutdatedError(AppError):
    status_code = 422
    code = "consent_outdated"


def individual_notice() -> MonitoringNotice:
    return MonitoringNotice(
        policy=INDIVIDUAL_POLICY, consent_version=INDIVIDUAL_CONSENT_VERSION, text=INDIVIDUAL_NOTICE
    )


def effective_policy(
    policy: MonitoringPolicy | None, overrides: AccommodationOverrides | None
) -> MonitoringPolicy:
    """A version's policy (none set: the defaults) with a granted accommodation applied."""
    out = (policy or MonitoringPolicy()).model_copy(deep=True)
    if overrides is not None:
        if overrides.camera_waived:
            out.camera_check = "off"
        if overrides.fullscreen_waived:
            out.fullscreen = "off"
    return out


def counted(policy: MonitoringPolicy) -> frozenset[str]:
    kinds: set[str] = set()
    if policy.track_visibility:
        kinds |= {"visibility_hidden", "window_blur"}
    if policy.fullscreen == "required":
        kinds.add("fullscreen_exit")
    if policy.track_clipboard:
        kinds |= {"copy", "paste", "cut"}
    if policy.camera_check == "required":
        kinds.add("camera_unavailable")
    return frozenset(kinds)


def accepted(policy: MonitoringPolicy) -> frozenset[str]:
    """Counted kinds, the informational ones, and a fullscreen exit (logged even when fullscreen
    is not required: the person entered it themselves)."""
    return counted(policy) | INFORMATIONAL | {"fullscreen_exit"}


@dataclass(frozen=True)
class Step:
    count: int
    warning: bool
    status: str
    affected: bool


def step(policy: MonitoringPolicy, status: str, count: int, event: EventType) -> Step:
    """One event: the suspicious-event count after it, whether it warns, and the new status.
    A status never goes down here (only a review clears it)."""
    if event not in counted(policy):
        return Step(count, False, status, False)
    n = count + 1
    t = policy.thresholds
    warning = n >= t.warn_from
    target = "clear"
    if t.action != "none" and n >= t.flag_after:
        target = "flagged"
    elif warning:
        target = "warned"
    new = target if STATUS_RANK[target] > STATUS_RANK[status] else status
    return Step(n, warning, new, new != status)


def message(policy: MonitoringPolicy, status: str, warnings: int, event: str | None) -> str | None:
    if status == "flagged":
        return (
            "This attempt has been flagged for review because of repeated monitoring events. "
            "A person will review them; they are not treated as proof."
        )
    if event is None:
        return None
    label = LABELS.get(event, "This action")
    left = policy.thresholds.flag_after - warnings
    if policy.thresholds.action != "none" and left > 0:
        return (
            f"Warning {warnings}: {label.lower()} was recorded. Please stay on the assessment. "
            f"After {left} more, this attempt will be flagged for review."
        )
    return f"Notice: {label.lower()} was recorded."


async def _load(db: AsyncSession, kind: AttemptKind, attempt_id: int, learner_id: int) -> Attempt:
    """The learner's attempt, locked; in progress and within its time, or a 409."""
    row: Attempt | None
    if kind == "org":
        org = await db.scalar(
            select(AssessmentAttempt).where(AssessmentAttempt.id == attempt_id).with_for_update()
        )
        live = org is not None and org.status == "in_progress"
        row = org
    else:
        test = await db.scalar(
            select(TestAttempt).where(TestAttempt.attempt_id == attempt_id).with_for_update()
        )
        live = test is not None and test.attempt_status == AttemptStatus.IN_PROGRESS
        row = test
    if row is None or row.learner_id != learner_id:
        raise NotFoundError(f"Attempt {attempt_id} not found")
    if not live or row.expires_at is None or clock.is_over(row.expires_at):
        raise AttemptNotInProgressError("This attempt is no longer in progress")
    return row


async def _suspicious_so_far(db: AsyncSession, kind: AttemptKind, attempt_id: int) -> int:
    found = await db.scalar(
        select(func.max(AttemptIntegrityEvent.count_in_attempt)).where(
            AttemptIntegrityEvent.attempt_kind == kind,
            AttemptIntegrityEvent.attempt_id == attempt_id,
        )
    )
    return int(found or 0)


async def record_events(
    db: AsyncSession,
    kind: AttemptKind,
    attempt_id: int,
    learner_id: int,
    batch: IntegrityEventBatch,
) -> IntegrityDecision:
    attempt = await _load(db, kind, attempt_id, learner_id)
    if attempt.monitoring_policy is None or attempt.monitoring_consented_at is None:
        raise MonitoringNotConsentedError("Monitoring was not consented to for this attempt")
    policy = MonitoringPolicy.model_validate(attempt.monitoring_policy)
    allowed = accepted(policy)
    refused = sorted({e.type for e in batch.events} - allowed)
    if refused:
        raise EventNotMonitoredError(
            "This attempt does not monitor these events", details={"event_types": refused}
        )
    meta = batch.meta.model_dump(exclude_none=True)
    count = await _suspicious_so_far(db, kind, attempt_id)
    status = attempt.integrity_status
    warned_by: str | None = None
    for event in sorted(batch.events, key=lambda e: e.client_ts):
        result = step(policy, status, count, event.type)
        db.add(
            AttemptIntegrityEvent(
                attempt_kind=kind,
                attempt_id=attempt_id,
                event_type=event.type,
                client_ts=event.client_ts,
                count_in_attempt=result.count if event.type in counted(policy) else 0,
                warning_issued=result.warning,
                affected_status=result.affected,
                meta=meta,
            )
        )
        if result.warning:
            attempt.warnings_count += 1
            warned_by = event.type
        count, status = result.count, result.status
    attempt.integrity_status = status
    await db.flush()
    logger.info(
        "integrity_events_recorded",
        attempt_kind=kind,
        attempt_id=attempt_id,
        events=len(batch.events),
        integrity_status=status,
    )
    return IntegrityDecision(
        warning=warned_by is not None,
        warnings_count=attempt.warnings_count,
        integrity_status=status,
        message=message(policy, status, attempt.warnings_count, warned_by)
        if warned_by is not None
        else None,
    )


def policy_of(attempt: Attempt) -> MonitoringPolicy | None:
    return (
        MonitoringPolicy.model_validate(attempt.monitoring_policy)
        if attempt.monitoring_policy
        else None
    )


def consent_at_start(
    attempt: Attempt, policy: MonitoringPolicy, consent_version: str | None
) -> None:
    """Sets the policy an attempt runs under, once consent is given (no consent: nothing is
    monitored, and events are refused)."""
    if consent_version is None:
        return
    attempt.monitoring_policy = policy.model_dump(mode="json")
    attempt.monitoring_consent_version = consent_version
    attempt.monitoring_consented_at = datetime.now(UTC)


def consent_individual(attempt: TestAttempt, consent_version: str | None) -> None:
    if consent_version is None or attempt.monitoring_consented_at is not None:
        return
    if consent_version != INDIVIDUAL_CONSENT_VERSION:
        raise ConsentOutdatedError(
            "The monitoring notice has changed: read it again",
            details={"consent_version": INDIVIDUAL_CONSENT_VERSION},
        )
    consent_at_start(attempt, INDIVIDUAL_POLICY, consent_version)


async def report(db: AsyncSession, kind: AttemptKind, attempt: Attempt) -> IntegrityReport:
    attempt_id = attempt.id if isinstance(attempt, AssessmentAttempt) else attempt.attempt_id
    rows = await db.scalars(
        select(AttemptIntegrityEvent)
        .where(
            AttemptIntegrityEvent.attempt_kind == kind,
            AttemptIntegrityEvent.attempt_id == attempt_id,
        )
        .order_by(AttemptIntegrityEvent.id)
    )
    return IntegrityReport(
        integrity_status=attempt.integrity_status,
        warnings_count=attempt.warnings_count,
        policy=policy_of(attempt),
        consent_version=attempt.monitoring_consent_version,
        consented_at=attempt.monitoring_consented_at,
        reviewed_at=attempt.integrity_reviewed_at,
        review_outcome=attempt.integrity_review_outcome,
        review_note=attempt.integrity_review_note,
        events=[
            IntegrityEventOut(
                type=r.event_type,
                client_ts=r.client_ts,
                server_ts=r.server_ts,
                count_in_attempt=r.count_in_attempt,
                warning_issued=r.warning_issued,
                affected_status=r.affected_status,
                meta=IntegrityMeta.model_validate(r.meta),
            )
            for r in rows
        ],
    )


def reviewed_status(policy: MonitoringPolicy | None, outcome: str) -> IntegrityStatus:
    if outcome == "cleared":
        return "clear"
    if policy is not None and policy.thresholds.action == "disqualify":
        return "disqualified"
    return "flagged"


async def review(
    db: AsyncSession, attempt: AssessmentAttempt, reviewer_id: int, data: IntegrityReviewIn
) -> IntegrityReport:
    """An organisation's decision on a finished attempt's monitoring evidence. It can be
    revised; the latest decision stands."""
    if attempt.status != "submitted":
        raise ConflictError("The candidate has not finished this assessment yet")
    policy = policy_of(attempt)
    attempt.integrity_status = reviewed_status(policy, data.outcome)
    attempt.integrity_review_outcome = data.outcome
    attempt.integrity_review_note = data.note
    attempt.integrity_reviewed_by = reviewer_id
    attempt.integrity_reviewed_at = datetime.now(UTC)
    await sharing.after_integrity_review(db, attempt)
    await db.flush()
    logger.info(
        "integrity_reviewed",
        attempt_id=attempt.id,
        outcome=data.outcome,
        integrity_status=attempt.integrity_status,
    )
    return await report(db, "org", attempt)


# Monitoring events are kept a year after they happen, long enough for an organisation to review
# an attempt and for a candidate to contest the review; the public privacy policy says so.
MONITORING_EVENT_RETENTION = timedelta(days=365)


async def delete_expired_events(db: AsyncSession, now: datetime) -> int:
    """Deletes monitoring events older than MONITORING_EVENT_RETENTION. The attempt keeps its
    integrity status and review outcome; only the event trail goes."""
    result = await db.execute(
        delete(AttemptIntegrityEvent).where(
            AttemptIntegrityEvent.server_ts < now - MONITORING_EVENT_RETENTION
        )
    )
    return int(result.rowcount)  # type: ignore[attr-defined]
