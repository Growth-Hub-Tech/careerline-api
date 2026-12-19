"""The public privacy policy (apps/landing/src/content/legal.ts) states the retention periods the
code applies, so a change to one without the other fails here."""

from pathlib import Path

from app.assessments.integrity import MONITORING_EVENT_RETENTION
from app.jobs.cleanup import KEEP
from app.services.privacy import ACCOUNT_DELETION_GRACE_DAYS, DATA_EXPORT_DAYS

POLICY = (Path(__file__).resolve().parents[2] / "landing/src/content/legal.ts").read_text(
    encoding="utf-8"
)

STATEMENTS = (
    f"we wait {ACCOUNT_DELETION_GRACE_DAYS} days so you can change your mind",
    f"is deleted after {DATA_EXPORT_DAYS} days",
    f"Records of expired sign-ins are deleted {KEEP.days} days after they end",
    f"monitoring records are deleted after {MONITORING_EVENT_RETENTION.days} days",
    f"We delete them {MONITORING_EVENT_RETENTION.days} days after they are recorded",
)


def test_the_privacy_policy_states_each_retention_period_the_code_applies():
    missing = [statement for statement in STATEMENTS if statement not in POLICY]
    assert missing == [], f"legal.ts no longer says: {missing}"
