from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import Money

Audience = Literal["individual", "recruiter", "organisation"]
Interval = Literal["monthly", "yearly"]
SubscriptionStatus = Literal["active", "past_due", "cancelled"]


class Plan(BaseModel):
    plan_id: int
    name: str
    audience: Audience
    interval: Interval
    price: Money
    credits_per_interval: int
    seats: int | None
    features: list[str]
    ai_credits_per_interval: int = Field(
        default=0, description="AI credits an organisation plan adds to its wallet each period"
    )
    entitlements: list[str] = Field(
        default_factory=list,
        description="What the plan unlocks, by key (team_audits, capability_heatmap)",
    )


class Subscription(BaseModel):
    subscription_id: int
    plan_id: int
    plan_name: str
    status: SubscriptionStatus
    current_period_start: datetime
    current_period_end: datetime
    cancel_at_period_end: bool
    seats: int | None
    # while past_due, the day the grace days end (the plan is cancelled after it); else null
    grace_ends_at: datetime | None = None


class SubscribeRequest(BaseModel):
    plan_id: int
    callback_url: str | None = None
