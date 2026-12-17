"""In-app notifications. CareerLine sends no email: a notice waits in the app."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

NotificationKind = Literal["invitation", "reminder", "deadline_changed", "revoked", "result_ready"]


class NotificationOut(BaseModel):
    notification_id: int
    kind: NotificationKind
    title: str
    body: str | None
    invitation_id: int | None
    created_at: datetime
    delivered_at: datetime | None = Field(description="When the person's app first fetched it")
    seen_at: datetime | None
    opened_at: datetime | None = Field(description="When they opened the invitation link")


class NoticeSummary(BaseModel):
    """An invitation's newest notice and how far it got."""

    kind: NotificationKind
    created_at: datetime
    delivered_at: datetime | None
    seen_at: datetime | None
    opened_at: datetime | None
