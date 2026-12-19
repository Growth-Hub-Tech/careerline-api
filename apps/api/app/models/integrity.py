"""Assessment integrity monitoring (app/assessments owns these).

- IntegrityColumns: on both attempt tables (test_attempt, assessment_attempts). The policy the
  attempt runs under (set at the start, accommodations already applied), the monitoring consent,
  the server's count and status, and the organisation's review.
- attempt_integrity_events: what the browser reported, one row per event. Evidence for review,
  not proof.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base

INTEGRITY_STATUSES = "integrity_status IN ('clear', 'warned', 'flagged', 'disqualified')"


class IntegrityColumns:
    monitoring_policy: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    monitoring_consent_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    monitoring_consented_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    integrity_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="clear"
    )
    warnings_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    integrity_reviewed_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="SET NULL"), nullable=True, index=True
    )
    integrity_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    integrity_review_outcome: Mapped[str | None] = mapped_column(String(20), nullable=True)
    integrity_review_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class AttemptIntegrityEvent(Base):
    __tablename__ = "attempt_integrity_events"
    __table_args__ = (
        CheckConstraint("attempt_kind IN ('test', 'org')", name="ck_integrity_events_kind"),
        Index("ix_integrity_events_attempt", "attempt_kind", "attempt_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    attempt_kind: Mapped[str] = mapped_column(String(10), nullable=False)
    attempt_id: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(30), nullable=False)
    client_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    server_ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # the suspicious events counted so far, this one included (0: not a counted kind)
    count_in_attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    warning_issued: Mapped[bool] = mapped_column(Boolean, nullable=False)
    affected_status: Mapped[bool] = mapped_column(Boolean, nullable=False)
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
