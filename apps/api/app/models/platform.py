"""Platform tables: feature flags and the audit log. Only app/platform/ writes them."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base

AUDIT_ACTOR_KINDS = ("account", "admin", "system")


class FeatureFlag(Base):
    """A large feature's switch: on for everyone, or only for the organisations listed."""

    __tablename__ = "feature_flags"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # On for these organisations even while `enabled` is false (the internal test organisation)
    organisation_ids: Mapped[list[int]] = mapped_column(
        ARRAY(Integer), nullable=False, server_default=text("'{}'")
    )
    description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AuditLog(Base):
    """Who did what, and when. Rows are only ever added (a trigger refuses UPDATE)."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint(
            "actor_kind IN ('account', 'admin', 'system')", name="ck_audit_logs_actor_kind"
        ),
        Index("ix_audit_logs_occurred_at", "occurred_at"),
        Index("ix_audit_logs_organisation_id_occurred_at", "organisation_id", "occurred_at"),
        Index("ix_audit_logs_target", "target_type", "target_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    actor_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    # No foreign keys: an entry outlives the account, admin or organisation it names
    actor_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    organisation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    target_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # A keyed hash of the caller's IP, never the IP itself
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
