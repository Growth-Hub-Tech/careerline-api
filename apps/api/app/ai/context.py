"""Who and what an AI call is for: recorded on its usage row and used for the budget checks."""

from dataclasses import dataclass, field

import structlog


def _request_id() -> str | None:
    value = structlog.contextvars.get_contextvars().get("request_id")
    return str(value)[:64] if value else None


@dataclass(frozen=True)
class AIContext:
    feature: str | None = None
    organisation_id: int | None = None
    learner_id: int | None = None
    assessment_id: int | None = None
    attempt_id: int | None = None
    request_id: str | None = field(default_factory=_request_id)
