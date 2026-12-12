"""The admin area's AI settings (/admin/ai/*). A provider's API key is accepted, never returned:
only its last 4 characters are shown."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl, model_validator

MODEL_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:/@-]{0,99}$"


class ProviderCapabilities(BaseModel):
    json_schema: bool = Field(False, description="Can constrain answers to a JSON schema")
    streaming: bool = False
    embeddings: bool = False


class AIProviderOut(BaseModel):
    id: int
    name: str
    kind: Literal["openai", "compatible"]
    base_url: str | None
    key_last4: str = Field(description="The key's last 4 characters; the key itself is never shown")
    capabilities: ProviderCapabilities
    status: Literal["unverified", "verified", "failed"] = Field(
        description="Only a verified provider answers AI requests"
    )
    verified_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class AIProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._-]*$")
    kind: Literal["openai", "compatible"]
    base_url: HttpUrl | None = Field(None, description="Required for compatible; https only")
    api_key: str = Field(min_length=8, max_length=500, repr=False)
    capabilities: ProviderCapabilities = ProviderCapabilities()
    verify_model: str | None = Field(
        None,
        pattern=MODEL_PATTERN,
        description="The model the key is checked with (default: the platform's default model)",
    )

    @model_validator(mode="after")
    def _url(self):
        if self.kind == "compatible":
            if self.base_url is None:
                raise ValueError("a compatible provider needs base_url")
            if self.base_url.scheme != "https":
                raise ValueError("base_url must be https")
        elif self.base_url is not None:
            raise ValueError("an openai provider uses OpenAI's own address: leave base_url empty")
        return self


class AIProviderUpdate(BaseModel):
    name: str | None = Field(
        None, min_length=1, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._-]*$"
    )
    base_url: HttpUrl | None = None
    api_key: str | None = Field(
        None,
        min_length=8,
        max_length=500,
        repr=False,
        description="A new key; the provider is checked again with it",
    )
    capabilities: ProviderCapabilities | None = None
    verify_model: str | None = Field(None, pattern=MODEL_PATTERN)


class AIProviderVerify(BaseModel):
    model: str | None = Field(None, pattern=MODEL_PATTERN)


class AIConfigOut(BaseModel):
    active_provider_id: int | None = Field(
        description="None: the server's OPENAI_API_KEY is used, when set"
    )
    default_model: str | None
    embedding_model: str | None
    fallback_provider_id: int | None
    fallback_model: str | None
    environment_key_set: bool = Field(description="Whether OPENAI_API_KEY is set on the server")
    secrets_key_set: bool = Field(
        description="Whether AI_SECRETS_KEY is set, so provider keys can be saved"
    )
    updated_at: datetime | None


class AIConfigUpdate(BaseModel):
    active_provider_id: int | None = None
    default_model: str | None = Field(None, pattern=MODEL_PATTERN)
    embedding_model: str | None = Field(None, pattern=MODEL_PATTERN)
    fallback_provider_id: int | None = None
    fallback_model: str | None = Field(None, pattern=MODEL_PATTERN)


class AITaskOut(BaseModel):
    task_key: str
    prompt_version: str
    provider_id: int | None
    model: str | None
    temperature: Decimal | None
    max_output_tokens: int | None
    enabled: bool
    effective_provider: str | None = Field(description="Who would answer now; None: nobody")
    effective_model: str | None


class AITaskUpdate(BaseModel):
    provider_id: int | None = None
    model: str | None = Field(None, pattern=MODEL_PATTERN)
    temperature: Decimal | None = Field(None, ge=0, le=2, decimal_places=2)
    max_output_tokens: int | None = Field(None, ge=16, le=32000)
    enabled: bool = True


class AIPriceOut(BaseModel):
    id: int
    provider_id: int | None = Field(
        description="None: OpenAI's list price, for every OpenAI provider"
    )
    model: str
    input_per_mtok: Decimal = Field(description="US dollars per million input tokens")
    output_per_mtok: Decimal
    effective_from: datetime


class AIPriceCreate(BaseModel):
    provider_id: int | None = None
    model: str = Field(pattern=MODEL_PATTERN)
    input_per_mtok: Decimal = Field(ge=0, le=100000, decimal_places=6)
    output_per_mtok: Decimal = Field(ge=0, le=100000, decimal_places=6)


class AIBudgetOut(BaseModel):
    id: int
    scope: Literal["platform", "organisation", "user", "task"]
    scope_ref: str | None
    period: Literal["day", "month"]
    limit_usd: Decimal | None
    limit_tokens: int | None
    alert_percents: list[int]
    hard_stop: bool
    active: bool
    spent_usd: Decimal = Field(description="Estimated from CareerLine's usage records, this period")
    spent_tokens: int
    percent_used: int
    period_start: datetime


class AIBudgetCreate(BaseModel):
    scope: Literal["platform", "organisation", "user", "task"]
    scope_ref: str | None = Field(
        None, max_length=60, description="The organisation id, learner id or task key"
    )
    period: Literal["day", "month"]
    limit_usd: Decimal | None = Field(None, gt=0, le=1000000, decimal_places=4)
    limit_tokens: int | None = Field(None, gt=0)
    alert_percents: list[int] = Field(default_factory=lambda: [80, 100], max_length=10)
    hard_stop: bool = True

    @model_validator(mode="after")
    def _valid(self):
        if self.limit_usd is None and self.limit_tokens is None:
            raise ValueError("set limit_usd, limit_tokens or both")
        if (self.scope == "platform") != (self.scope_ref is None):
            raise ValueError("scope_ref is required, except for the platform")
        if self.scope in ("organisation", "user") and not str(self.scope_ref).isdigit():
            raise ValueError("scope_ref must be the organisation or learner id")
        if any(p < 1 or p > 1000 for p in self.alert_percents):
            raise ValueError("alert percentages are between 1 and 1000")
        return self


class AIBudgetUpdate(BaseModel):
    limit_usd: Decimal | None = Field(None, gt=0, le=1000000, decimal_places=4)
    limit_tokens: int | None = Field(None, gt=0)
    alert_percents: list[int] | None = Field(None, max_length=10)
    hard_stop: bool | None = None
    active: bool | None = None


class AIAlertOut(BaseModel):
    id: int
    budget_id: int
    period_start: datetime
    percent: int
    spent_usd: Decimal | None
    spent_tokens: int | None
    created_at: datetime


class AIUsageRow(BaseModel):
    key: Any = Field(description="The group's value (a provider, model, id, task or day)")
    calls: int
    failed: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_usd: Decimal = Field(description="Estimated from CareerLine's price records")
    unpriced: int = Field(description="Answered calls whose model has no price on record")
    avg_latency_ms: float | None


class AIUsageReport(BaseModel):
    group_by: str
    since: datetime
    until: datetime
    rows: list[AIUsageRow]


class ProviderReportedBalance(BaseModel):
    available: bool
    available_usd: float | None
    source: str | None
    reason: str | None = Field(description="Why there is no figure, when there is none")


class InternalBudgetView(BaseModel):
    note: str
    spent_today_usd: Decimal
    spent_this_month_usd: Decimal
    platform_monthly_limit_usd: Decimal | None
    remaining_this_month_usd: Decimal | None
    projected_month_usd: Decimal = Field(
        description="This month's spend so far, extended to the whole month"
    )


class AIBalance(BaseModel):
    provider: str | None
    provider_reported: ProviderReportedBalance
    internal: InternalBudgetView
