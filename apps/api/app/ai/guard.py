"""Spending limits, checked before every AI call, and the alerts they raise.

A budget names a scope (the platform, an organisation, a learner or a task) and a period (day or
month, in UTC). Before a call, its estimated cost and tokens are added to what the scope has
used this period: a hard_stop budget that would be passed refuses the call
(AIBudgetExceededError, nothing is sent to the provider). After a call, each budget that passed
one of its alert percentages raises an alert once per period (ai_alerts, shown in the admin area,
and an audit log entry).

Two calls running at the same moment can both pass the check: a budget can be passed by at most
the calls already in flight.
"""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import usage
from app.ai.context import AIContext
from app.ai.errors import AIBudgetExceededError
from app.core.logging import get_logger
from app.models.ai import AIAlert, AIBudget
from app.platform import audit_log

logger = get_logger(__name__)

REFUSAL = {
    "platform": "AI features are paused: the platform's AI budget for this {period} is used up.",
    "organisation": "Your organisation's AI budget for this {period} is used up.",
    "user": "Your AI allowance for this {period} is used up.",
    "task": "This AI feature's budget for this {period} is used up.",
}


def period_start(period: str, now: datetime | None = None) -> datetime:
    now = (now or datetime.now(UTC)).astimezone(UTC)
    if period == "day":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def budgets_for(db: AsyncSession, ctx: AIContext, task_key: str) -> list[AIBudget]:
    scopes = [
        AIBudget.scope == "platform",
        and_(AIBudget.scope == "task", AIBudget.scope_ref == task_key),
    ]
    if ctx.organisation_id is not None:
        scopes.append(
            and_(AIBudget.scope == "organisation", AIBudget.scope_ref == str(ctx.organisation_id))
        )
    if ctx.learner_id is not None:
        scopes.append(and_(AIBudget.scope == "user", AIBudget.scope_ref == str(ctx.learner_id)))
    rows = await db.scalars(
        select(AIBudget).where(AIBudget.active.is_(True), or_(*scopes)).order_by(AIBudget.id)
    )
    return list(rows.all())


def _refuses(
    budget: AIBudget, usd: Decimal, tokens: int, est_usd: Decimal, est_tokens: int
) -> bool:
    """A limit already reached, or that this call's estimate would pass. (A model with no
    price on record estimates 0 dollars, so the dollar limit still stops it once reached.)"""
    if budget.limit_usd is not None and (
        usd >= budget.limit_usd or usd + est_usd > budget.limit_usd
    ):
        return True
    return budget.limit_tokens is not None and (
        tokens >= budget.limit_tokens or tokens + est_tokens > budget.limit_tokens
    )


async def check(
    db: AsyncSession, ctx: AIContext, task_key: str, est_tokens: int, est_cost: Decimal | None
) -> None:
    for budget in await budgets_for(db, ctx, task_key):
        if not budget.hard_stop:
            continue
        usd, tokens = await usage.spent(
            db, budget.scope, budget.scope_ref, period_start(budget.period)
        )
        if _refuses(budget, usd, tokens, est_cost or Decimal(0), est_tokens):
            logger.warning(
                "ai_budget_refused", budget_id=budget.id, scope=budget.scope, task=task_key
            )
            raise AIBudgetExceededError(REFUSAL[budget.scope].format(period=budget.period))


def percent_used(budget: AIBudget, usd: Decimal, tokens: int) -> int:
    shares = []
    if budget.limit_usd:
        shares.append(usd / budget.limit_usd)
    if budget.limit_tokens:
        shares.append(Decimal(tokens) / Decimal(budget.limit_tokens))
    return int(max(shares) * 100) if shares else 0


async def raise_alerts(db: AsyncSession, ctx: AIContext, task_key: str) -> list[AIAlert]:
    raised: list[AIAlert] = []
    for budget in await budgets_for(db, ctx, task_key):
        start = period_start(budget.period)
        usd, tokens = await usage.spent(db, budget.scope, budget.scope_ref, start)
        used = percent_used(budget, usd, tokens)
        for percent in sorted(budget.alert_percents or []):
            if used < percent:
                break
            alert_id = await db.scalar(
                insert(AIAlert)
                .values(
                    budget_id=budget.id,
                    period_start=start,
                    percent=percent,
                    spent_usd=usd,
                    spent_tokens=tokens,
                )
                .on_conflict_do_nothing(constraint="uq_ai_alerts_once")
                .returning(AIAlert.id)
            )
            if alert_id is None:
                continue  # already raised this period
            alert = await db.get(AIAlert, alert_id)
            assert alert is not None
            raised.append(alert)
            logger.warning(
                "ai_budget_alert", budget_id=budget.id, scope=budget.scope, percent=percent
            )
            await audit_log.record(
                db,
                action="ai.budget_alert",
                actor_kind="system",
                organisation_id=(
                    int(budget.scope_ref)
                    if budget.scope == "organisation" and budget.scope_ref
                    else None
                ),
                target_type="ai_budget",
                target_id=budget.id,
                details={"percent": percent, "spent_usd": str(usd), "spent_tokens": tokens},
            )
    return raised
