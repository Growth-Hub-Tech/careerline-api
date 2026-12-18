"""Which model answers a task, from the admin's settings.

The provider is always OpenAI with the server's OPENAI_API_KEY: the key lives only in the
server's environment, never in the database or the admin area. For a task: the task's own
model when the admin set one, else the default model; an optional fallback model is tried when
the first one fails.

Settings are read on every call (two small rows), so a change in the admin area applies at
once, in every web and worker process.
"""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.errors import AIUnavailableError
from app.ai.providers import factory
from app.ai.providers.base import AIProvider
from app.core.config import settings
from app.models.ai import AIConfig, AITaskSetting

PROVIDER_NAME = "openai"
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"


@dataclass(frozen=True)
class Target:
    provider: AIProvider
    provider_name: str
    model: str


@dataclass(frozen=True)
class Route:
    primary: Target
    fallback: Target | None
    temperature: float | None
    max_output_tokens: int | None


def provider() -> AIProvider:
    """The server's provider (AIUnavailableError when its key is not set)."""
    if not settings.OPENAI_API_KEY:
        raise AIUnavailableError("AI is not set up on this server")
    return factory.build(name=PROVIDER_NAME, api_key=settings.OPENAI_API_KEY)


async def resolve(db: AsyncSession, task_key: str) -> Route:
    """Raises AIUnavailableError when the task is switched off or OPENAI_API_KEY is not set."""
    config = await db.get(AIConfig, 1)
    task = await db.get(AITaskSetting, task_key)
    if task is not None and not task.enabled:
        raise AIUnavailableError("This AI feature is switched off")
    model = (task.model if task else None) or (config.default_model if config else None)
    model = model or DEFAULT_MODEL
    server_provider = provider()
    fallback_model = config.fallback_model if config else None
    return Route(
        primary=Target(server_provider, PROVIDER_NAME, model),
        fallback=Target(server_provider, PROVIDER_NAME, fallback_model)
        if fallback_model and fallback_model != model
        else None,
        temperature=float(task.temperature) if task and task.temperature is not None else None,
        max_output_tokens=task.max_output_tokens if task else None,
    )


async def resolve_embeddings(db: AsyncSession) -> Target:
    config = await db.get(AIConfig, 1)
    model = (config.embedding_model if config else None) or DEFAULT_EMBEDDING_MODEL
    return Target(provider(), PROVIDER_NAME, model)
