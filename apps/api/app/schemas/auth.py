from typing import Literal

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.schemas.common import (
    EMAIL_MAX_LENGTH,
    FULL_NAME_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    PHONE_MAX_LENGTH,
)
from app.schemas.organisations import OrganisationProfile


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=FULL_NAME_MAX_LENGTH)
    # Must look like an email (email-validator, no DNS lookup); the length is checked after that
    email: EmailStr = Field(max_length=EMAIL_MAX_LENGTH)
    phone: str = Field(max_length=PHONE_MAX_LENGTH)
    password: str = Field(min_length=8, max_length=PASSWORD_MAX_LENGTH)
    account_type: Literal["individual", "organisation"] = Field(
        default="individual",
        description="organisation: also creates `organisation`, with this account as its owner",
    )
    organisation: OrganisationProfile | None = Field(
        default=None, description="Required for (and only for) an organisation account"
    )
    referral_code: str | None = Field(
        default=None,
        max_length=24,
        description="From a referral link. An unknown, used or not-for-you code is ignored.",
    )
    invitation_token: str | None = Field(
        default=None,
        max_length=64,
        description="Signing up from an invitation link: the email must be the invited one "
        "(422 invitation_email_mismatch); 404 for an unknown link.",
    )

    @model_validator(mode="after")
    def _organisation_matches_account_type(self) -> "RegisterRequest":
        if (self.account_type == "organisation") != (self.organisation is not None):
            raise ValueError("Send organisation exactly when account_type is organisation")
        return self


# OAuth2 token response: kept at the top level (not in the envelope) so /docs "Authorize" and OAuth2 clients work
class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    learner_id: int
    full_name: str
