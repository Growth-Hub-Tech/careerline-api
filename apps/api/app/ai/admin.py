"""The admin area's AI settings: providers, the platform's choices, per-task choices, prices,
budgets, alerts, usage and balance. Only the admin routes call these.

Every change is written to the audit log with what it was before and after, never with a key.
A provider's key is checked with one tiny real request whenever it is saved; only a verified
provider can be made active, fallback or a task's provider.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import config, guard, secrets, usage
from app.ai.context import AIContext
from app.ai.errors import AIConfigError, AIUnavailableError, ProviderError
from app.ai.tasks import TASKS
from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.models.ai import AIAlert, AIBudget, AIConfig, AIModelPrice, AIProvider, AITaskSetting
from app.platform import audit_log
from app.schemas.admin_ai import (
    AIBalance,
    AIBudgetCreate,
    AIBudgetOut,
    AIBudgetUpdate,
    AIConfigOut,
    AIConfigUpdate,
    AIPriceCreate,
    AIProviderCreate,
    AIProviderUpdate,
    AITaskOut,
    AITaskUpdate,
    InternalBudgetView,
    ProviderReportedBalance,
)

CHECK_TASK = "credential_check"


class Actor:
    """Who made a change, for the audit log."""

    def __init__(self, admin_id: int, ip: str | None):
        self.admin_id, self.ip = admin_id, ip


async def _audit(
    db: AsyncSession, actor: Actor, action: str, target_type: str, target_id: Any, details: dict
) -> None:
    await audit_log.record(
        db,
        action=action,
        actor_kind="admin",
        actor_id=actor.admin_id,
        target_type=target_type,
        target_id=target_id,
        ip=actor.ip,
        details=details,
    )


def _now() -> datetime:
    return datetime.now(UTC)


# ---------- providers ----------


def _provider_facts(row: AIProvider) -> dict[str, Any]:
    return {
        "name": row.name,
        "kind": row.kind,
        "base_url": row.base_url,
        "key_last4": row.key_last4,
        "capabilities": row.capabilities,
        "status": row.status,
    }


async def list_providers(db: AsyncSession) -> list[AIProvider]:
    return list((await db.scalars(select(AIProvider).order_by(AIProvider.id))).all())


async def _provider(db: AsyncSession, provider_id: int, *, lock: bool = False) -> AIProvider:
    query = select(AIProvider).where(AIProvider.id == provider_id)
    row = await db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise NotFoundError("No such AI provider")
    return row


async def _default_model(db: AsyncSession) -> str:
    row = await db.get(AIConfig, 1)
    return (row.default_model if row else None) or config.DEFAULT_MODEL


async def _check_key(db: AsyncSession, row: AIProvider, model: str | None) -> None:
    """Tries the key with one tiny request and records the outcome on the provider."""
    model = model or await _default_model(db)
    adapter = config.adapter_for(row)
    started = _now()
    error_kind: str | None = None
    if adapter is None:
        error_kind, message = (
            "key_unreadable",
            "The saved key cannot be decrypted with AI_SECRETS_KEY",
        )
    else:
        try:
            await asyncio.to_thread(adapter.validate_credentials, model)
            message = ""
        except ProviderError as error:
            error_kind, message = error.kind, str(error)
    row.status = "failed" if error_kind else "verified"
    row.verified_at = None if error_kind else _now()
    row.last_error = f"{message} (model {model})"[:300] if error_kind else None
    row.updated_at = _now()
    await usage.record(
        db,
        ctx=AIContext(feature="admin_provider_check"),
        task_key=CHECK_TASK,
        status="failed" if error_kind else "ok",
        provider_id=row.id,
        provider=row.name,
        model=model,
        error_code=error_kind,
        latency_ms=int((_now() - started).total_seconds() * 1000),
    )
    await db.flush()


async def create_provider(db: AsyncSession, actor: Actor, data: AIProviderCreate) -> AIProvider:
    if await db.scalar(select(AIProvider.id).where(AIProvider.name == data.name)):
        raise AIConfigError("A provider with this name exists")
    row = AIProvider(
        name=data.name,
        kind=data.kind,
        base_url=str(data.base_url).rstrip("/") if data.base_url else None,
        api_key_encrypted=secrets.encrypt(data.api_key),
        key_last4=secrets.last4(data.api_key),
        capabilities=data.capabilities.model_dump(),
        status="unverified",
    )
    db.add(row)
    await db.flush()
    await _check_key(db, row, data.verify_model)
    await _audit(
        db, actor, "ai.provider.created", "ai_provider", row.id, {"after": _provider_facts(row)}
    )
    return row


async def update_provider(
    db: AsyncSession, actor: Actor, provider_id: int, data: AIProviderUpdate
) -> AIProvider:
    row = await _provider(db, provider_id, lock=True)
    before = _provider_facts(row)
    if data.name is not None and data.name != row.name:
        if await db.scalar(select(AIProvider.id).where(AIProvider.name == data.name)):
            raise AIConfigError("A provider with this name exists")
        row.name = data.name
    if data.base_url is not None:
        if row.kind != "compatible" or data.base_url.scheme != "https":
            raise AIConfigError("Only a compatible provider has a base_url, and it must be https")
        row.base_url = str(data.base_url).rstrip("/")
    if data.capabilities is not None and row.kind == "compatible":
        row.capabilities = data.capabilities.model_dump()
    recheck = data.api_key is not None or data.base_url is not None
    if data.api_key is not None:
        row.api_key_encrypted = secrets.encrypt(data.api_key)
        row.key_last4 = secrets.last4(data.api_key)
    row.updated_at = _now()
    await db.flush()
    if recheck:
        await _check_key(db, row, data.verify_model)
    await _audit(
        db,
        actor,
        "ai.provider.changed",
        "ai_provider",
        row.id,
        {"before": before, "after": _provider_facts(row), "key_changed": data.api_key is not None},
    )
    return row


async def verify_provider(
    db: AsyncSession, actor: Actor, provider_id: int, model: str | None
) -> AIProvider:
    row = await _provider(db, provider_id, lock=True)
    await _check_key(db, row, model)
    await _audit(
        db,
        actor,
        "ai.provider.verified",
        "ai_provider",
        row.id,
        {"status": row.status, "error": row.last_error},
    )
    return row


async def _require_verified(db: AsyncSession, provider_id: int | None, role: str) -> None:
    if provider_id is None:
        return
    row = await db.get(AIProvider, provider_id)
    if row is None:
        raise NotFoundError("No such AI provider")
    if row.status != "verified":
        raise AIConfigError(f"Check the provider's key before making it the {role} provider")


# ---------- platform settings ----------


def _config_facts(row: AIConfig | None) -> dict[str, Any]:
    if row is None:
        return {}
    return {
        "active_provider_id": row.active_provider_id,
        "default_model": row.default_model,
        "embedding_model": row.embedding_model,
        "fallback_provider_id": row.fallback_provider_id,
        "fallback_model": row.fallback_model,
    }


def config_out(row: AIConfig | None) -> AIConfigOut:
    return AIConfigOut(
        **(
            _config_facts(row)
            or dict.fromkeys(
                (
                    "active_provider_id",
                    "default_model",
                    "embedding_model",
                    "fallback_provider_id",
                    "fallback_model",
                ),
            )
        ),
        environment_key_set=bool(settings.OPENAI_API_KEY),
        secrets_key_set=secrets.can_encrypt(),
        updated_at=row.updated_at if row else None,
    )


async def get_config(db: AsyncSession) -> AIConfigOut:
    return config_out(await db.get(AIConfig, 1))


async def update_config(db: AsyncSession, actor: Actor, data: AIConfigUpdate) -> AIConfigOut:
    await _require_verified(db, data.active_provider_id, "active")
    await _require_verified(db, data.fallback_provider_id, "fallback")
    row = await db.scalar(select(AIConfig).where(AIConfig.id == 1).with_for_update())
    before = _config_facts(row)
    if row is None:
        row = AIConfig(id=1)
        db.add(row)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    row.updated_at = _now()
    await db.flush()
    await _audit(
        db,
        actor,
        "ai.config.changed",
        "ai_config",
        1,
        {"before": before, "after": _config_facts(row)},
    )
    return config_out(row)


# ---------- tasks ----------


async def list_tasks(db: AsyncSession) -> list[AITaskOut]:
    rows = {r.task_key: r for r in (await db.scalars(select(AITaskSetting))).all()}
    out = []
    for key in sorted(TASKS):
        row = rows.get(key)
        provider: str | None
        model: str | None
        try:
            route = await config.resolve(db, key)
            provider, model = route.primary.provider_name, route.primary.model
        except AIUnavailableError:
            provider = model = None
        out.append(
            AITaskOut(
                task_key=key,
                prompt_version=TASKS[key].version,
                provider_id=row.provider_id if row else None,
                model=row.model if row else None,
                temperature=row.temperature if row else None,
                max_output_tokens=row.max_output_tokens if row else None,
                enabled=row.enabled if row else True,
                effective_provider=provider,
                effective_model=model,
            )
        )
    return out


async def update_task(
    db: AsyncSession, actor: Actor, task_key: str, data: AITaskUpdate
) -> AITaskOut:
    if task_key not in TASKS:
        raise NotFoundError("No such AI task")
    await _require_verified(db, data.provider_id, "task's")
    row = await db.scalar(
        select(AITaskSetting).where(AITaskSetting.task_key == task_key).with_for_update()
    )
    before = (
        {
            "provider_id": row.provider_id,
            "model": row.model,
            "temperature": str(row.temperature),
            "max_output_tokens": row.max_output_tokens,
            "enabled": row.enabled,
        }
        if row
        else {}
    )
    if row is None:
        row = AITaskSetting(task_key=task_key)
        db.add(row)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    row.updated_at = _now()
    await db.flush()
    after = data.model_dump(mode="json")
    await _audit(
        db,
        actor,
        "ai.task_setting.changed",
        "ai_task",
        task_key,
        {"before": before, "after": after},
    )
    return next(t for t in await list_tasks(db) if t.task_key == task_key)


# ---------- prices ----------


async def list_prices(db: AsyncSession) -> list[AIModelPrice]:
    rows = await db.scalars(
        select(AIModelPrice).order_by(AIModelPrice.model, AIModelPrice.effective_from.desc())
    )
    return list(rows.all())


async def add_price(db: AsyncSession, actor: Actor, data: AIPriceCreate) -> AIModelPrice:
    """A new price from now on; earlier usage keeps the cost it was recorded with."""
    if data.provider_id is not None:
        await _provider(db, data.provider_id)
    row = AIModelPrice(**data.model_dump())
    db.add(row)
    await db.flush()
    await db.refresh(row)
    await _audit(
        db, actor, "ai.price.added", "ai_price", row.id, {"after": data.model_dump(mode="json")}
    )
    return row


# ---------- budgets and alerts ----------


async def budget_out(db: AsyncSession, row: AIBudget) -> AIBudgetOut:
    start = guard.period_start(row.period)
    usd, tokens = await usage.spent(db, row.scope, row.scope_ref, start)
    return AIBudgetOut(
        id=row.id,
        scope=row.scope,
        scope_ref=row.scope_ref,
        period=row.period,
        limit_usd=row.limit_usd,
        limit_tokens=row.limit_tokens,
        alert_percents=list(row.alert_percents),
        hard_stop=row.hard_stop,
        active=row.active,
        spent_usd=usd,
        spent_tokens=tokens,
        percent_used=guard.percent_used(row, usd, tokens),
        period_start=start,
    )


async def list_budgets(db: AsyncSession) -> list[AIBudgetOut]:
    rows = (await db.scalars(select(AIBudget).order_by(AIBudget.id))).all()
    return [await budget_out(db, row) for row in rows]


def _budget_facts(row: AIBudget) -> dict[str, Any]:
    return {
        "scope": row.scope,
        "scope_ref": row.scope_ref,
        "period": row.period,
        "limit_usd": str(row.limit_usd) if row.limit_usd is not None else None,
        "limit_tokens": row.limit_tokens,
        "alert_percents": list(row.alert_percents),
        "hard_stop": row.hard_stop,
        "active": row.active,
    }


async def create_budget(db: AsyncSession, actor: Actor, data: AIBudgetCreate) -> AIBudgetOut:
    if data.scope == "task" and data.scope_ref not in TASKS and data.scope_ref != "embedding":
        raise AIConfigError("No such AI task")
    row = AIBudget(**{**data.model_dump(), "alert_percents": sorted(set(data.alert_percents))})
    db.add(row)
    await db.flush()
    await db.refresh(row)
    await _audit(db, actor, "ai.budget.created", "ai_budget", row.id, {"after": _budget_facts(row)})
    return await budget_out(db, row)


async def update_budget(
    db: AsyncSession, actor: Actor, budget_id: int, data: AIBudgetUpdate
) -> AIBudgetOut:
    row = await db.scalar(select(AIBudget).where(AIBudget.id == budget_id).with_for_update())
    if row is None:
        raise NotFoundError("No such AI budget")
    before = _budget_facts(row)
    changes = data.model_dump(exclude_unset=True)
    if "alert_percents" in changes and changes["alert_percents"] is not None:
        if any(p < 1 or p > 1000 for p in changes["alert_percents"]):
            raise AIConfigError("Alert percentages are between 1 and 1000")
        changes["alert_percents"] = sorted(set(changes["alert_percents"]))
    for key, value in changes.items():
        if value is not None or key in ("limit_usd", "limit_tokens"):
            setattr(row, key, value)
    if row.limit_usd is None and row.limit_tokens is None:
        raise AIConfigError("A budget needs limit_usd, limit_tokens or both")
    row.updated_at = _now()
    await db.flush()
    await _audit(
        db,
        actor,
        "ai.budget.changed",
        "ai_budget",
        row.id,
        {"before": before, "after": _budget_facts(row)},
    )
    return await budget_out(db, row)


async def list_alerts(db: AsyncSession, limit: int = 100) -> list[AIAlert]:
    rows = await db.scalars(select(AIAlert).order_by(AIAlert.created_at.desc()).limit(limit))
    return list(rows.all())


# ---------- balance ----------


async def balance(db: AsyncSession) -> AIBalance:
    """What the provider itself reports, kept apart from CareerLine's own estimate."""
    provider_name: str | None = None
    reported = ProviderReportedBalance(
        available=False,
        available_usd=None,
        source=None,
        reason="No AI provider is set up",
    )
    try:
        route = await config.resolve(db, "candidate_summary")
        provider_name = route.primary.provider_name
        figure = await asyncio.to_thread(route.primary.provider.balance)
        if figure is None:
            reported.reason = (
                "This provider does not report its remaining credit through its API. Check the "
                "provider's own billing page."
            )
        else:
            reported = ProviderReportedBalance(
                available=True,
                available_usd=figure.available_usd,
                source=figure.source,
                reason=None,
            )
    except Exception as error:  # a balance is informational: say why there is none
        reported.reason = f"The provider's balance could not be read ({type(error).__name__})"
    now = _now()
    today, _ = await usage.spent(db, "platform", None, guard.period_start("day", now))
    month_start = guard.period_start("month", now)
    month, _ = await usage.spent(db, "platform", None, month_start)
    limit = await db.scalar(
        select(func.min(AIBudget.limit_usd)).where(
            AIBudget.scope == "platform", AIBudget.period == "month", AIBudget.active.is_(True)
        )
    )
    elapsed = max((now - month_start).total_seconds(), 3600.0)
    next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
    whole = (next_month - month_start).total_seconds()
    projected = (month * Decimal(whole) / Decimal(elapsed)).quantize(Decimal("0.0001"))
    return AIBalance(
        provider=provider_name,
        provider_reported=reported,
        internal=InternalBudgetView(
            note="Estimated from CareerLine's own usage records and price list, not the "
            "provider's bill",
            spent_today_usd=today,
            spent_this_month_usd=month,
            platform_monthly_limit_usd=limit,
            remaining_this_month_usd=(limit - month) if limit is not None else None,
            projected_month_usd=projected,
        ),
    )
