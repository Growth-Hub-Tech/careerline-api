"""The admin area's AI settings: the platform's models, per-task choices, prices, budgets,
alerts, usage and balance. Only the admin routes call these.

The provider's key lives only on the server (OPENAI_API_KEY): the admin area never sees or
stores one. Every change is written to the audit log with what it was before and after.
"""

import asyncio
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import config, guard, usage
from app.ai.errors import AIConfigError, AIUnavailableError, ProviderError
from app.ai.providers.base import ChatRequest
from app.ai.tasks import TASKS
from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.models.ai import AIAlert, AIBudget, AIConfig, AIModelPrice, AITaskSetting, AIUsage
from app.platform import audit_log
from app.schemas.admin_ai import (
    AIBalance,
    AIBudgetCreate,
    AIBudgetOut,
    AIBudgetUpdate,
    AIConfigOut,
    AIConfigUpdate,
    AIPriceCreate,
    AITaskOut,
    AITaskUpdate,
    InternalBudgetView,
    ProviderReportedBalance,
)
from app.schemas.admin_management import AIFailure, AIHealth, AIProviderCheck, AIProviderStatus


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


# ---------- platform settings ----------


def _config_facts(row: AIConfig | None) -> dict[str, Any]:
    if row is None:
        return {}
    return {
        "default_model": row.default_model,
        "embedding_model": row.embedding_model,
        "fallback_model": row.fallback_model,
    }


def config_out(row: AIConfig | None) -> AIConfigOut:
    return AIConfigOut(
        **(
            _config_facts(row)
            or dict.fromkeys(("default_model", "embedding_model", "fallback_model"))
        ),
        environment_key_set=bool(settings.OPENAI_API_KEY),
        updated_at=row.updated_at if row else None,
    )


async def get_config(db: AsyncSession) -> AIConfigOut:
    return config_out(await db.get(AIConfig, 1))


async def update_config(db: AsyncSession, actor: Actor, data: AIConfigUpdate) -> AIConfigOut:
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
    row = await db.scalar(
        select(AITaskSetting).where(AITaskSetting.task_key == task_key).with_for_update()
    )
    before = (
        {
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
        reason="OPENAI_API_KEY is not set on this server",
    )
    try:
        # the provider itself, whichever tasks are switched on
        target = await config.resolve_embeddings(db)
        provider_name = target.provider_name
        figure = await asyncio.to_thread(target.provider.balance)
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
    except AIUnavailableError:
        pass  # no key on this server: the reason above says so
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


# ---------- providers, failures and health (Phase 16) ----------

VALIDATE_TIMEOUT_SECONDS = 15.0
VALIDATE_MAX_TOKENS = 5
HEALTH_WINDOW = timedelta(hours=24)


async def _last(db: AsyncSession, provider: str, ok: bool) -> AIUsage | None:
    status = AIUsage.status == "ok" if ok else AIUsage.status != "ok"
    return await db.scalar(
        select(AIUsage)
        .where(AIUsage.provider == provider, status)
        .order_by(AIUsage.created_at.desc())
        .limit(1)
    )


async def providers(db: AsyncSession) -> list[AIProviderStatus]:
    """The providers this server can use: today only OpenAI, with the key from its environment.
    The key itself is never returned."""
    row = await db.get(AIConfig, 1)
    success = await _last(db, config.PROVIDER_NAME, ok=True)
    failure = await _last(db, config.PROVIDER_NAME, ok=False)
    return [
        AIProviderStatus(
            key=config.PROVIDER_NAME,
            configured=bool(settings.OPENAI_API_KEY),
            default_model=(row.default_model if row else None) or config.DEFAULT_MODEL,
            fallback_model=row.fallback_model if row else None,
            last_success_at=success.created_at if success else None,
            last_failure_at=failure.created_at if failure else None,
            last_error_code=failure.error_code if failure else None,
        )
    ]


async def validate_provider(db: AsyncSession, actor: Actor, key: str) -> AIProviderCheck:
    """One tiny live call with the server's key and the default model; the outcome (never the
    key) is audited."""
    if key != config.PROVIDER_NAME:
        raise NotFoundError(f"No AI provider called {key}")
    row = await db.get(AIConfig, 1)
    model = (row.default_model if row else None) or config.DEFAULT_MODEL
    started = time.monotonic()
    error: str | None = None
    try:
        provider = config.provider()
        await asyncio.to_thread(
            provider.chat,
            ChatRequest(
                model=model,
                system="Reply with the word OK.",
                prompt="OK",
                max_tokens=VALIDATE_MAX_TOKENS,
                temperature=None,
                timeout=VALIDATE_TIMEOUT_SECONDS,
                json=False,
            ),
        )
    except AIUnavailableError as exc:
        error = str(exc)
    except ProviderError as exc:
        error = f"The provider refused the call ({exc.kind})"
    check = AIProviderCheck(
        key=key,
        ok=error is None,
        model=model,
        latency_ms=None if error else int((time.monotonic() - started) * 1000),
        error=error,
        checked_at=_now(),
    )
    await _audit(
        db, actor, "ai.provider_validated", "ai_provider", key, {"ok": check.ok, "error": error}
    )
    return check


def failure_out(row: AIUsage) -> AIFailure:
    return AIFailure(
        id=row.id,
        created_at=row.created_at,
        task_key=row.task_key,
        feature=row.feature,
        provider=row.provider,
        model=row.model,
        status=row.status,
        error_code=row.error_code,
        organisation_id=row.organisation_id,
    )


async def failures(db: AsyncSession, limit: int, offset: int) -> tuple[list[AIFailure], int]:
    """AI calls that gave no usable answer, newest first."""
    failed = AIUsage.status != "ok"
    total = await db.scalar(select(func.count()).select_from(AIUsage).where(failed))
    rows = await db.scalars(
        select(AIUsage)
        .where(failed)
        .order_by(AIUsage.created_at.desc(), AIUsage.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [failure_out(row) for row in rows], int(total or 0)


async def health(db: AsyncSession) -> AIHealth:
    success = await _last(db, config.PROVIDER_NAME, ok=True)
    failure = await _last(db, config.PROVIDER_NAME, ok=False)
    recent = await db.scalar(
        select(func.count()).where(
            AIUsage.status != "ok", AIUsage.created_at >= _now() - HEALTH_WINDOW
        )
    )
    return AIHealth(
        configured=bool(settings.OPENAI_API_KEY),
        last_success_at=success.created_at if success else None,
        last_failure_at=failure.created_at if failure else None,
        failures_24h=int(recent or 0),
    )


@dataclass
class UsageStats:
    requests: int = 0
    failed: int = 0
    tokens: int = 0
    cost_usd: Decimal = Decimal(0)
    cost_by_day: dict[date, Decimal] = field(default_factory=dict)


async def usage_stats(db: AsyncSession, since: datetime, until: datetime) -> UsageStats:
    """AI calls, tokens and estimated cost in [since, until), and cost per day."""
    out = UsageStats()
    for row in await usage.totals(db, "day", since, until, limit=1000):
        out.requests += int(row["calls"])
        out.failed += int(row["failed"])
        out.tokens += int(row["total_tokens"])
        out.cost_usd += Decimal(row["cost_usd"])
        out.cost_by_day[row["key"].date()] = Decimal(row["cost_usd"])
    return out
