from pydantic import BaseModel, Field

from app.schemas.common import Page
from app.schemas.payments import (
    CreditPack,
    CreditTransaction,
    OrganisationCredits,
    Payment,
    UsagePrice,
)
from app.schemas.subscriptions import Plan, Subscription


class Catalogue(BaseModel):
    """CareerLine's prices: the only source the website shows (and the only one checkout uses)."""

    credit_packs: list[CreditPack]
    plans: list[Plan]
    usage_prices: list[UsagePrice] = Field(
        description="What an organisation's paid actions cost; an action not listed is free"
    )


class OrganisationBilling(BaseModel):
    organisation_id: int
    credits: OrganisationCredits
    plan: Subscription | None = Field(description="The organisation's live plan, if any")
    entitlements: list[str] = Field(description="What its plan unlocks")
    transactions: list[CreditTransaction] = Field(description="The latest 50 changes")
    payments: Page[Payment]
