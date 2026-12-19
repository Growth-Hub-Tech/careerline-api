"""Organisations and their accounts' roles."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base

ORGANISATION_ROLES = ("owner", "admin", "recruiter", "viewer")
# Seats of an organisation without an organisation plan
DEFAULT_SEATS = 25


class Organisation(Base):
    __tablename__ = "organisations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    # normalise_organisation_name(name) (app/organisations/profile.py): two organisations never
    # share a name, whatever the case, spacing or Unicode form
    name_normalized: Mapped[str | None] = mapped_column(String(160), nullable=True, unique=True)
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(80), nullable=True)
    size: Mapped[str | None] = mapped_column(String(40), nullable=True)
    website: Mapped[str | None] = mapped_column(String(200), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(100), nullable=True)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # Set by a platform admin: every organisation route answers 403 organisation_suspended
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set when a platform admin deletes it: anonymised and closed (app/organisations/deletion.py)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # How many people the team roster may hold. An organisation plan sets it
    seats_total: Mapped[int] = mapped_column(
        Integer, nullable=False, default=DEFAULT_SEATS, server_default=str(DEFAULT_SEATS)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class OrganisationMember(Base):
    """An account's role in an organisation. One organisation per account (for now)."""

    __tablename__ = "organisation_members"
    __table_args__ = (
        UniqueConstraint("learner_id", name="uq_organisation_members_learner_id"),
        CheckConstraint(
            "role IN ('owner', 'admin', 'recruiter', 'viewer')", name="ck_organisation_members_role"
        ),
        Index("ix_organisation_members_organisation_id", "organisation_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organisation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False
    )
    learner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("learner.learner_id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
