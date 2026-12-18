"""The admin area's dashboard, people, organisations, payments and monitoring (Phase 16)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import Money
from app.schemas.organisation_users import OrganisationRole, OrganisationUser
from app.schemas.payments import OrganisationCredits, Payment
from app.schemas.results import ResultSummary
from app.schemas.subscriptions import Subscription

AccountState = Literal["active", "suspended", "deleted"]


class DailyPoint(BaseModel):
    day: date
    value: float


class DashboardTotals(BaseModel):
    individuals: int = Field(description="Active individual accounts now")
    organisations: int = Field(description="Organisations now (not deleted)")
    organisation_members: int = Field(description="Accounts that belong to an organisation now")
    signups: int = Field(description="New accounts in the period")
    assessments_created: int = Field(description="Organisation assessments created in the period")
    attempts_started: int = Field(description="Skill tests and organisation assessments started")
    attempts_completed: int = Field(description="Skill tests and organisation assessments finished")
    ai_requests: int
    ai_failed_requests: int
    ai_tokens: int
    ai_cost_usd: Decimal = Field(description="Estimated from CareerLine's price records")
    ai_remaining_this_month_usd: Decimal | None = Field(
        description="The platform's monthly AI budget left (null: no budget set)"
    )
    revenue: Money = Field(description="Paid (not refunded) payments in the period, in NGN")
    payments_succeeded: int
    payments_failed: int
    active_subscriptions: int = Field(description="Live plans now")


class DashboardSeries(BaseModel):
    signups: list[DailyPoint]
    attempts_completed: list[DailyPoint]
    revenue: list[DailyPoint] = Field(description="Kobo per day (NGN payments)")
    ai_cost_usd: list[DailyPoint]


class Dashboard(BaseModel):
    since: date
    until: date
    totals: DashboardTotals
    series: DashboardSeries = Field(description="One point per day of the period, zeros included")


class AdminUser(BaseModel):
    learner_id: int
    full_name: str
    email: str
    account_kind: str
    state: AccountState
    created_at: datetime | None
    suspended_at: datetime | None


class AdminUserOrganisation(BaseModel):
    organisation_id: int
    name: str
    role: OrganisationRole


class AdminUserDetail(AdminUser):
    phone_number: str | None
    organisation: AdminUserOrganisation | None
    results: list[ResultSummary] = Field(description="The latest 20 finished skill tests")
    learning_paths: int
    learning_paths_completed: int
    credits: int = Field(description="The person's own assessment credits")
    payments: list[Payment] = Field(description="The latest 20")


class AdminOrganisation(BaseModel):
    organisation_id: int
    name: str
    state: AccountState
    members: int
    created_at: datetime
    suspended_at: datetime | None
    deleted_at: datetime | None


class InvitationCounts(BaseModel):
    sent: int
    accepted: int
    completed: int
    revoked: int


class AdminOrganisationDetail(AdminOrganisation):
    industry: str | None
    size: str | None
    country: str | None
    website: str | None
    contact_email: str | None
    users: list[OrganisationUser]
    candidates: int
    assessments: int
    attempts_submitted: int = Field(description="Finished candidate attempts (results)")
    invitations: InvitationCounts
    credits: OrganisationCredits
    plan: Subscription | None


class OrganisationDeletion(BaseModel):
    organisation_id: int
    memberships_ended: int
    invitations_revoked: int
    invitation_credits_returned: int
    versions_retired: int
    result_links_revoked: int
    plan_cancelled: bool


class AdminPayment(Payment):
    learner_id: int
    learner_email: str
    refund_status: Literal["pending", "processed", "failed"] | None


class RefundRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


class RefundStarted(BaseModel):
    refund_id: int
    reference: str
    status: Literal["pending", "processed", "failed"]
    amount: Money
    created_at: datetime


class AIProviderStatus(BaseModel):
    key: str
    configured: bool = Field(description="Its API key is set in the server's environment")
    default_model: str
    fallback_model: str | None
    last_success_at: datetime | None
    last_failure_at: datetime | None
    last_error_code: str | None


class AIProviderCheck(BaseModel):
    key: str
    ok: bool
    model: str
    latency_ms: int | None
    error: str | None
    checked_at: datetime


class AIFailure(BaseModel):
    id: int
    created_at: datetime
    task_key: str
    feature: str | None
    provider: str | None
    model: str | None
    status: str
    error_code: str | None
    organisation_id: int | None


class DatabaseHealth(BaseModel):
    ok: bool
    latency_ms: float | None


class DeadJob(BaseModel):
    id: int
    kind: str
    last_error: str | None
    finished_at: datetime | None


class JobsHealth(BaseModel):
    queued: int
    running: int
    succeeded: int
    dead: int
    oldest_queued_at: datetime | None
    recent_dead: list[DeadJob]


class AIHealth(BaseModel):
    configured: bool
    last_success_at: datetime | None
    last_failure_at: datetime | None
    failures_24h: int


class PaymentsHealth(BaseModel):
    configured: bool
    last_webhook_at: datetime | None
    failed_24h: int
    pending_over_an_hour: int


class Monitoring(BaseModel):
    checked_at: datetime
    database: DatabaseHealth
    jobs: JobsHealth
    ai: AIHealth
    payments: PaymentsHealth
    recent_ai_failures: list[AIFailure] = Field(description="The latest 10")
