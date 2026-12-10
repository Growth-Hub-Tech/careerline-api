"""The admin area (/admin/*)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import EMAIL_MAX_LENGTH, PASSWORD_MAX_LENGTH

FLAG_KEY_PATTERN = r"^[a-z0-9][a-z0-9_.-]{0,79}$"


class AdminLogin(BaseModel):
    email: EmailStr = Field(max_length=EMAIL_MAX_LENGTH)
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class AdminAccount(BaseModel):
    email: str
    role: Literal["superadmin"]
    must_change_password: bool = Field(
        description="Every admin route but changing the password answers 403 "
        "password_change_required until this is false"
    )
    last_login_at: datetime | None


class AdminPasswordChange(BaseModel):
    current_password: str = Field(max_length=PASSWORD_MAX_LENGTH)
    new_password: str = Field(
        max_length=PASSWORD_MAX_LENGTH,
        description="At least 12 characters, not a well-known password and not the email",
    )


class AdminFeatureFlag(BaseModel):
    key: str
    enabled: bool = Field(description="On for everyone")
    organisation_ids: list[int] = Field(description="On for these organisations while off")
    description: str | None
    updated_at: datetime


class AdminFeatureFlagUpdate(BaseModel):
    enabled: bool
    organisation_ids: list[int] = Field(default_factory=list, max_length=100)
    description: str | None = Field(default=None, max_length=300)


class AuditEntry(BaseModel):
    id: int
    occurred_at: datetime
    actor_kind: Literal["account", "admin", "system"]
    actor_id: int | None
    organisation_id: int | None
    action: str
    target_type: str | None
    target_id: str | None
    details: dict[str, Any]
