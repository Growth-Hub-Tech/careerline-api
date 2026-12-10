from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import (
    EMAIL_MAX_LENGTH,
    FULL_NAME_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    PHONE_MAX_LENGTH,
)

AccountType = Literal["learner", "recruiter", "organisation_admin", "organisation_viewer"]


class Account(BaseModel):
    account_id: int
    full_name: str
    email: EmailStr
    phone: str | None
    account_type: AccountType
    organisation_id: int | None = None
    organisation_role: Literal["owner", "admin", "recruiter", "viewer"] | None = Field(
        default=None,
        description="The role in organisation_id (owner and admin = organisation_admin, "
        "viewer = organisation_viewer)",
    )
    account_kind: Literal["individual", "organisation"] = Field(
        default="individual",
        description="organisation while the account belongs to an organisation",
    )
    permissions: list[str] = Field(
        default_factory=list,
        description="What organisation_role may do (organisation.users.manage, ...), sorted; "
        "empty outside an organisation. The API checks every request itself.",
    )
    created_at: datetime


class AccountUpdate(BaseModel):
    """Send only the fields to change."""

    full_name: str | None = Field(default=None, min_length=1, max_length=FULL_NAME_MAX_LENGTH)
    phone: str | None = Field(default=None, max_length=PHONE_MAX_LENGTH)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=PASSWORD_MAX_LENGTH)
    new_password: str = Field(min_length=8, max_length=PASSWORD_MAX_LENGTH)


class PasswordResetConfirm(BaseModel):
    email: EmailStr = Field(max_length=EMAIL_MAX_LENGTH)
    pin: str = Field(min_length=1, max_length=10)
    new_password: str = Field(min_length=8, max_length=PASSWORD_MAX_LENGTH)
