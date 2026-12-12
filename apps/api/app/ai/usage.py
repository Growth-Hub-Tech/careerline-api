"""One ai_usage row per AI call, and the totals the admin and the budget checks read.

Rows are written in their own short transaction (not the caller's), so a call that fails, and
makes the caller's request roll back, is still on record.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.context import AIContext
from app.models.ai import AIUsage

GroupBy = Literal[
    "provider", "model", "organisation", "learner", "assessment", "task", "feature", "day"
]

GROUP_COLUMNS: dict[str, Any] = {
    "provider": AIUsage.provider,
    "model": AIUsage.model,
    "organisation": AIUsage.organisation_id,
    "learner": AIUsage.learner_id,
    "assessment": AIUsage.assessment_id,
    "task": AIUsage.task_key,
    "feature": AIUsage.feature,
    "day": func.date_trunc("day", AIUsage.created_at),
}


async def record(
    db: AsyncSession,
    *,
    ctx: AIContext,
    task_key: str,
    status: str,
    prompt_version: str | None = None,
    provider_id: int | None = None,
    provider: str | None = None,
    model: str | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cost_usd: Decimal | None = None,
    error_code: str | None = None,
    latency_ms: int | None = None,
    retries: int = 0,
    fallback_used: bool = False,
) -> AIUsage:
    row = AIUsage(
        request_id=ctx.request_id,
        provider_id=provider_id,
        provider=provider,
        model=model,
        task_key=task_key,
        prompt_version=prompt_version,
        feature=ctx.feature,
        organisation_id=ctx.organisation_id,
        learner_id=ctx.learner_id,
        assessment_id=ctx.assessment_id,
        attempt_id=ctx.attempt_id,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=input_tokens + output_tokens,
        estimated_cost_usd=cost_usd,
        status=status,
        error_code=error_code,
        latency_ms=latency_ms,
        retries=retries,
        fallback_used=fallback_used,
    )
    db.add(row)
    await db.flush()
    return row


def _scoped(query: Select, scope: str, scope_ref: str | None) -> Select:
    if scope == "organisation":
        return query.where(AIUsage.organisation_id == int(scope_ref or 0))
    if scope == "user":
        return query.where(AIUsage.learner_id == int(scope_ref or 0))
    if scope == "task":
        return query.where(AIUsage.task_key == scope_ref)
    return query


async def spent(
    db: AsyncSession, scope: str, scope_ref: str | None, since: datetime
) -> tuple[Decimal, int]:
    """Estimated dollars and tokens used in the scope since a moment."""
    query = select(
        func.coalesce(func.sum(AIUsage.estimated_cost_usd), 0),
        func.coalesce(func.sum(AIUsage.total_tokens), 0),
    ).where(AIUsage.created_at >= since)
    row = (await db.execute(_scoped(query, scope, scope_ref))).one()
    return Decimal(row[0]), int(row[1])


async def totals(
    db: AsyncSession, group_by: GroupBy, since: datetime, until: datetime, limit: int = 200
) -> list[dict[str, Any]]:
    column = GROUP_COLUMNS[group_by]
    rows = await db.execute(
        select(
            column.label("key"),
            func.count().label("calls"),
            func.count().filter(AIUsage.status != "ok").label("failed"),
            func.coalesce(func.sum(AIUsage.input_tokens), 0).label("input_tokens"),
            func.coalesce(func.sum(AIUsage.output_tokens), 0).label("output_tokens"),
            func.coalesce(func.sum(AIUsage.total_tokens), 0).label("total_tokens"),
            func.coalesce(func.sum(AIUsage.estimated_cost_usd), 0).label("cost_usd"),
            func.count()
            .filter(AIUsage.estimated_cost_usd.is_(None), AIUsage.status == "ok")
            .label("unpriced"),
            func.avg(AIUsage.latency_ms).label("avg_latency_ms"),
        )
        .where(AIUsage.created_at >= since, AIUsage.created_at < until)
        .group_by(column)
        .order_by(func.coalesce(func.sum(AIUsage.estimated_cost_usd), 0).desc())
        .limit(limit)
    )
    return [dict(row._mapping) for row in rows]
