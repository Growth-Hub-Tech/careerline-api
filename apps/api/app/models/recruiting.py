"""Recruiting: an organisation's candidates and the invitations it sends.

- candidates: one per email per organisation (emails kept in lower case).
- invitations: a link (token) to take one catalogue test. sent -> accepted (the invitee signs
  in, accepts and gets an attempt) -> completed (that test finished); or revoked. An invitation
  still "sent" after expires_at shows as expired. The token is shown to the sender (their list
  carries invite_url), so it is stored as it is.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class Candidate(Base):
    __tablename__ = "candidates"
    __table_args__ = (
        UniqueConstraint("organisation_id", "email", name="uq_candidates_organisation_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    role_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("job_roles.role_id", ondelete="SET NULL"), nullable=True
    )
    added_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('sent', 'accepted', 'completed', 'revoked')", name="ck_invitations_status"
        ),
        CheckConstraint("kind IN ('candidate', 'team_member')", name="ck_invitations_kind"),
        Index("ix_invitations_organisation", "organisation_id", "sent_at"),
        Index("ix_invitations_candidate", "candidate_id"),
        Index("ix_invitations_team_member", "team_member_id"),
        Index("ix_invitations_audit", "audit_id"),
        # GET /invitations/received: the invitations sent to one account's email
        Index("ix_invitations_email", "email"),
        Index("ix_invitations_assessment", "assessment_id", "sent_at"),
        # one live invitation per person per assessment (a revoked one can be sent again)
        Index(
            "uq_invitations_assessment_email",
            "assessment_id",
            "email",
            unique=True,
            postgresql_where=text("assessment_id IS NOT NULL AND status <> 'revoked'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    candidate_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("candidates.id", ondelete="SET NULL"), nullable=True
    )
    # kind team_member: the roster entry it tests
    team_member_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("team_members.id", ondelete="SET NULL"), nullable=True
    )
    # the audit that sent it
    audit_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("audits.id", ondelete="SET NULL"), nullable=True
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    skill_id: Mapped[int] = mapped_column(Integer, ForeignKey("skills.skill_id"), nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="sent")
    sent_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="SET NULL"), nullable=True, index=True
    )
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="SET NULL"), nullable=True, index=True
    )
    attempt_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("test_attempt.attempt_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # An organisation assessment (skill_id then holds its first skill, for older readers)
    assessment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("assessments.id", ondelete="SET NULL"), nullable=True
    )
    assessment_version_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("assessment_versions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # when the link was first opened, and how often a new link was sent
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resent_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    last_resent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InvitationConsent(Base):
    """What the invitee agreed to before starting: one row per consent, with the wording's
    version, when, a hash of the IP address and the browser."""

    __tablename__ = "invitation_consents"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('on_behalf', 'terms', 'monitoring')", name="ck_invitation_consents_kind"
        ),
        UniqueConstraint(
            "invitation_id", "learner_id", "kind", "version", name="uq_invitation_consents"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invitation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invitations.id", ondelete="CASCADE"), nullable=False
    )
    learner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    version: Mapped[str] = mapped_column(String(20), nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(300), nullable=True)


class AssessmentAccommodation(Base):
    """A candidate who cannot meet a monitoring requirement asks the organisation for an
    alternative. Granted overrides apply when the attempt starts (not to one already started)."""

    __tablename__ = "assessment_accommodations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('requested', 'granted', 'declined')", name="ck_accommodations_status"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invitation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invitations.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    reason_category: Mapped[str] = mapped_column(String(30), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="requested")
    # {"camera_waived", "fullscreen_waived", "extra_minutes"}
    granted_overrides: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    response_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="SET NULL"), nullable=True, index=True
    )


class InvitationBatch(Base):
    """A bulk invitation, sent by the job queue (bulk_invitations): the people asked for, then
    each row's outcome. Re-running the job skips anyone already invited."""

    __tablename__ = "invitation_batches"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'done', 'failed')", name="ck_invitation_batches_status"
        ),
        Index("ix_invitation_batches_assessment", "assessment_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assessment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False
    )
    created_by: Mapped[int] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="queued")
    # {invitations: [{email, full_name}], message, expires_in_days}
    request: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    total: Mapped[int] = mapped_column(Integer, nullable=False)
    sent: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    skipped: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    rows: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, server_default="[]")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
