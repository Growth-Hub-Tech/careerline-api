"""The AI errors callers see. Every provider failure is turned into one of these, so business
code never handles an SDK's own exceptions."""

from app.core.exceptions import AppError, ServiceUnavailableError


class AIUnavailableError(ServiceUnavailableError):
    """No provider is set up, the feature is off, or the provider did not give a usable answer."""

    code = "ai_unavailable"


class AIBudgetExceededError(AppError):
    """A spending limit with hard_stop would be passed: the call was never made."""

    status_code = 402
    code = "ai_budget_exceeded"


class AICreditsRequiredError(AIBudgetExceededError):
    """The organisation's wallet has too few AI credits for this task: the call was never made.
    A kind of budget refusal, so callers that handle one handle both."""

    code = "insufficient_credits"


class AIOutputRejectedError(AppError):
    """The model answered, but the answer failed the task's checks, so it was not kept."""

    status_code = 502
    code = "ai_output_rejected"


class AIConfigError(AppError):
    """An admin's AI setting cannot be used (e.g. a budget without a limit)."""

    status_code = 409
    code = "ai_config_invalid"


class ProviderError(Exception):
    """A provider call failed. kind: timeout | rate_limited | connection | server | auth |
    bad_request | not_found. retryable: trying again (later) may work."""

    RETRYABLE = frozenset({"timeout", "rate_limited", "connection", "server"})

    def __init__(self, kind: str, message: str = ""):
        super().__init__(message or kind)
        self.kind = kind

    @property
    def retryable(self) -> bool:
        return self.kind in self.RETRYABLE
