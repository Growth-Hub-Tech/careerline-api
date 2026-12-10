"""Referral links (GET and POST /referrals)."""

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import EMAIL_MAX_LENGTH


class Referral(BaseModel):
    code: str
    url: str = Field(description="The sign-up link to share")
    invited_email: str | None = Field(description="Only this email may sign up through it")
    signed_up: bool
    signed_up_at: datetime | None
    created_at: datetime


class ReferralCreate(BaseModel):
    invited_email: EmailStr | None = Field(default=None, max_length=EMAIL_MAX_LENGTH)
