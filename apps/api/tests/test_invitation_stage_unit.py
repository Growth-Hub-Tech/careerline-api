"""An invitation's stage, and when a reminder is due (pure functions)."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.organisations.recruiting import invitation_stage
from app.organisations.reminders import due_reminder
from app.schemas.org_assessments import AttemptFacts

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC)
LATER = NOW + timedelta(days=2)
EARLIER = NOW - timedelta(days=1)


def _invitation(status: str = "sent", expires_at: datetime = LATER):
    return SimpleNamespace(status=status, expires_at=expires_at)


def _attempt(status: str = "submitted", score: float | None = 80.0, integrity="clear"):
    return AttemptFacts(
        attempt_id=1,
        status=status,
        started_at=EARLIER,
        submitted_at=NOW if status == "submitted" else None,
        duration_seconds=60 if status == "submitted" else None,
        score=score,
        passed=None,
        evaluation_status="scored" if score is not None else "pending_evaluation",
        integrity_status=integrity,
        assessed_level=None,
        result_available=score is not None,
    )


@pytest.mark.parametrize(
    ("invitation", "attempt", "stage"),
    [
        (_invitation(), None, "invited"),
        (_invitation("accepted"), None, "accepted"),
        (_invitation(expires_at=EARLIER), None, "expired"),
        (_invitation("accepted", expires_at=EARLIER), None, "expired"),
        (_invitation("accepted"), _attempt("in_progress", None), "in_progress"),
        # an attempt still open past the deadline is in progress until the sweeper ends it
        (_invitation("accepted", expires_at=EARLIER), _attempt("in_progress", None), "in_progress"),
        (_invitation("accepted"), _attempt(score=None), "submitted"),
        (_invitation("completed"), _attempt(), "completed"),
        (_invitation("completed", expires_at=EARLIER), _attempt(), "completed"),
        (_invitation("completed"), _attempt(integrity="disqualified"), "disqualified"),
        (_invitation("completed"), _attempt(integrity="flagged"), "completed"),
        (_invitation("revoked"), None, "revoked"),
        (_invitation("revoked"), _attempt(integrity="disqualified"), "revoked"),
        (_invitation("completed"), None, "completed"),  # a skill-test invitation
    ],
)
def test_each_combination_has_one_stage(invitation, attempt, stage):
    assert invitation_stage(invitation, attempt, NOW) == stage


def test_submitted_and_completed_differ_only_by_the_score():
    assert invitation_stage(_invitation("completed"), _attempt(score=None), NOW) == "submitted"
    assert invitation_stage(_invitation("completed"), _attempt(score=0.0), NOW) == "completed"


DEADLINE = NOW + timedelta(days=2, hours=12)


@pytest.mark.parametrize(
    ("sent_at", "now", "due"),
    [
        (NOW - timedelta(days=10), NOW, 3),  # 2.5 days left: the 3-day window
        (NOW - timedelta(days=10), DEADLINE - timedelta(hours=12), 1),  # the closest window wins
        (NOW - timedelta(days=10), NOW - timedelta(days=1), None),  # 3.5 days left: none yet
        (NOW - timedelta(hours=1), NOW, None),  # invited inside the window: no reminder at once
        (NOW - timedelta(days=10), DEADLINE, None),  # closed
    ],
)
def test_due_reminder(sent_at, now, due):
    assert due_reminder(sent_at, DEADLINE, now, [3, 1]) == due


def test_no_reminder_days_means_no_reminders():
    assert due_reminder(NOW - timedelta(days=10), DEADLINE, NOW, []) is None
