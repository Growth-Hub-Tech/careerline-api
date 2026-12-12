"""Which provider and model answer a task, from the admin's settings.

For a task: the task's own provider and model when the admin set them, else the active provider
and the default model. When no provider is set up in the admin area, OPENAI_API_KEY from the
environment is used (the way the API worked before). A provider is used only once it is
verified and its key can be decrypted.

Settings are read on every call (three small rows), so a change in the admin area applies at
once, in every web and worker process.
"""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import secrets
from app.ai.errors import AIUnavailableError
from app.ai.providers import factory
from app.ai.providers.base import AIProvider
from app.core.config import settings
from app.core.logging import get_logger
from app.models.ai import AIConfig, AITaskSetting
from app.models.ai import AIProvider as ProviderRow

logger = get_logger(__name__)

ENV_PROVIDER_NAME = "openai-env"
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"


@dataclass(frozen=True)
class Target:
    provider: AIProvider
    provider_id: int | None  # None: the environment's OpenAI key
    provider_name: str
    model: str


@dataclass(frozen=True)
class Route:
    primary: Target
    fallback: Target | None
    temperature: float | None
    max_output_tokens: int | None


def adapter_for(row: ProviderRow) -> AIProvider | None:
    """The adapter for a provider row, or None when its key cannot be decrypted."""
    api_key = secrets.decrypt(row.api_key_encrypted)
    if api_key is None:
        logger.error("ai_provider_key_unreadable", provider=row.name)
        return None
    return factory.build(
        name=row.name,
        kind=row.kind,
        api_key=api_key,
        base_url=row.base_url,
        capabilities=row.capabilities,
    )


def _env_target(model: str) -> Target | None:
    if not settings.OPENAI_API_KEY:
        return None
    provider = factory.build(
        name=ENV_PROVIDER_NAME,
        kind="openai",
        api_key=settings.OPENAI_API_KEY,
        base_url=None,
        capabilities=None,
    )
    return Target(provider, None, ENV_PROVIDER_NAME, model)


async def _usable(
    db: AsyncSession, provider_id: int | None
) -> tuple[ProviderRow, AIProvider] | None:
    if provider_id is None:
        return None
    row = await db.get(ProviderRow, provider_id)
    if row is None or row.status != "verified":
        return None
    adapter = adapter_for(row)
    return (row, adapter) if adapter is not None else None


async def resolve(db: AsyncSession, task_key: str) -> Route:
    """Raises AIUnavailableError when the task is switched off or no provider is set up."""
    config = await db.get(AIConfig, 1)
    task = await db.get(AITaskSetting, task_key)
    if task is not None and not task.enabled:
        raise AIUnavailableError("This AI feature is switched off")
    model = (task.model if task else None) or (config.default_model if config else None)
    model = model or DEFAULT_MODEL

    primary: Target | None = None
    for provider_id in (
        task.provider_id if task else None,
        config.active_provider_id if config else None,
    ):
        found = await _usable(db, provider_id)
        if found:
            row, adapter = found
            primary = Target(adapter, row.id, row.name, model)
            break
    if primary is None:
        primary = _env_target(model)
    if primary is None:
        raise AIUnavailableError("AI is not set up on this server")

    fallback: Target | None = None
    if config is not None and config.fallback_provider_id is not None:
        found = await _usable(db, config.fallback_provider_id)
        if found:
            row, adapter = found
            fallback_model = config.fallback_model or model
            if (row.id, fallback_model) != (primary.provider_id, primary.model):
                fallback = Target(adapter, row.id, row.name, fallback_model)
    elif config is not None and config.fallback_model and config.fallback_model != model:
        # A fallback model on the same provider
        fallback = Target(
            primary.provider, primary.provider_id, primary.provider_name, config.fallback_model
        )

    return Route(
        primary=primary,
        fallback=fallback,
        temperature=float(task.temperature) if task and task.temperature is not None else None,
        max_output_tokens=task.max_output_tokens if task else None,
    )


async def resolve_embeddings(db: AsyncSession) -> Target:
    config = await db.get(AIConfig, 1)
    model = (config.embedding_model if config else None) or DEFAULT_EMBEDDING_MODEL
    found = await _usable(db, config.active_provider_id if config else None)
    if found and found[1].capabilities.embeddings:
        return Target(found[1], found[0].id, found[0].name, model)
    target = _env_target(model)
    if target is None:
        raise AIUnavailableError("No AI provider for embeddings is set up on this server")
    return target
