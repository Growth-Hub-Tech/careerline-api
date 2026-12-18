"""The admin area's AI settings (/admin/ai/*): models, tasks, prices, budgets, usage and
balance. The provider's key is never here: it lives only in the server's environment
(OPENAI_API_KEY). Every change is recorded in the audit log."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.sessions import CurrentAdmin
from app.ai import admin as ai_admin
from app.ai import usage
from app.api.deps import get_current_admin, get_db
from app.core.exceptions import BadRequestError
from app.core.rate_limit import client_ip
from app.core.responses import EnvelopeRoute, errors
from app.schemas.admin_ai import (
    AIAlertOut,
    AIBalance,
    AIBudgetCreate,
    AIBudgetOut,
    AIBudgetUpdate,
    AIConfigOut,
    AIConfigUpdate,
    AIPriceCreate,
    AIPriceOut,
    AITaskOut,
    AITaskUpdate,
    AIUsageReport,
    AIUsageRow,
)
from app.schemas.admin_management import AIFailure, AIProviderCheck, AIProviderStatus
from app.schemas.common import Page

router = APIRouter(prefix="/admin/ai", tags=["Admin"], route_class=EnvelopeRoute)
DB = Depends(get_db, scope="function")
ADMIN = Depends(get_current_admin)
TASK_KEY = Path(pattern=r"^[a-z][a-z0-9_]{0,59}$")


def _actor(current: CurrentAdmin, request: Request) -> ai_admin.Actor:
    return ai_admin.Actor(current.admin.id, client_ip(request))


@router.get("/config", response_model=AIConfigOut, responses=errors(401, 403))
async def get_config(db: AsyncSession = DB):
    return await ai_admin.get_config(db)


@router.put(
    "/config",
    response_model=AIConfigOut,
    responses=errors(401, 403, 422),
)
async def update_config(
    data: AIConfigUpdate, request: Request, current: CurrentAdmin = ADMIN, db: AsyncSession = DB
):
    return await ai_admin.update_config(db, _actor(current, request), data)


@router.get("/tasks", response_model=list[AITaskOut], responses=errors(401, 403))
async def list_tasks(db: AsyncSession = DB):
    return await ai_admin.list_tasks(db)


@router.put(
    "/tasks/{task_key}",
    response_model=AITaskOut,
    responses=errors(401, 403, 404, 409, 422),
    description="Empty fields use the platform's settings. enabled false switches the task off.",
)
async def update_task(
    data: AITaskUpdate,
    request: Request,
    task_key: str = TASK_KEY,
    current: CurrentAdmin = ADMIN,
    db: AsyncSession = DB,
):
    return await ai_admin.update_task(db, _actor(current, request), task_key, data)


@router.get("/prices", response_model=list[AIPriceOut], responses=errors(401, 403))
async def list_prices(db: AsyncSession = DB):
    return [
        AIPriceOut.model_validate(r, from_attributes=True) for r in await ai_admin.list_prices(db)
    ]


@router.post(
    "/prices",
    status_code=201,
    response_model=AIPriceOut,
    responses=errors(401, 403, 404, 422),
    description="A model's price from now on. Earlier usage keeps the cost it was recorded with.",
)
async def add_price(
    data: AIPriceCreate, request: Request, current: CurrentAdmin = ADMIN, db: AsyncSession = DB
):
    row = await ai_admin.add_price(db, _actor(current, request), data)
    return AIPriceOut.model_validate(row, from_attributes=True)


@router.get("/budgets", response_model=list[AIBudgetOut], responses=errors(401, 403))
async def list_budgets(db: AsyncSession = DB):
    return await ai_admin.list_budgets(db)


@router.post(
    "/budgets",
    status_code=201,
    response_model=AIBudgetOut,
    responses=errors(401, 403, 409, 422),
)
async def create_budget(
    data: AIBudgetCreate, request: Request, current: CurrentAdmin = ADMIN, db: AsyncSession = DB
):
    return await ai_admin.create_budget(db, _actor(current, request), data)


@router.patch(
    "/budgets/{budget_id}",
    response_model=AIBudgetOut,
    responses=errors(401, 403, 404, 409, 422),
)
async def update_budget(
    data: AIBudgetUpdate,
    request: Request,
    budget_id: int = Path(ge=1),
    current: CurrentAdmin = ADMIN,
    db: AsyncSession = DB,
):
    return await ai_admin.update_budget(db, _actor(current, request), budget_id, data)


@router.get("/alerts", response_model=list[AIAlertOut], responses=errors(401, 403))
async def list_alerts(limit: int = Query(100, ge=1, le=500), db: AsyncSession = DB):
    return [
        AIAlertOut.model_validate(r, from_attributes=True)
        for r in await ai_admin.list_alerts(db, limit)
    ]


@router.get(
    "/usage",
    response_model=AIUsageReport,
    responses=errors(401, 403, 422),
    description="Totals per provider, model, organisation, learner, assessment, task, feature "
    "or day, between since (default 30 days ago) and until (default now). Costs are estimates "
    "from CareerLine's price records.",
)
async def usage_report(
    group_by: usage.GroupBy = Query("task"),
    since: datetime | None = Query(None),
    until: datetime | None = Query(None),
    db: AsyncSession = DB,
):
    until = until or datetime.now(UTC)
    since = since or until - timedelta(days=30)
    if since >= until:
        raise BadRequestError("since must be before until")
    rows = await usage.totals(db, group_by, since, until)
    return AIUsageReport(
        group_by=group_by,
        since=since,
        until=until,
        rows=[AIUsageRow.model_validate(row) for row in rows],
    )


@router.get(
    "/balance",
    response_model=AIBalance,
    responses=errors(401, 403),
    description="provider_reported is the provider's own figure, only when its API exposes one "
    "(OpenAI's does not). internal is CareerLine's estimate from its own usage records.",
)
async def get_balance(db: AsyncSession = DB):
    return await ai_admin.balance(db)


@router.get(
    "/providers",
    response_model=list[AIProviderStatus],
    responses=errors(401, 403),
    description="The AI providers this server can use. Keys live only in the server's "
    "environment: whether one is set is shown, never the key.",
)
async def list_providers(db: AsyncSession = DB):
    return await ai_admin.providers(db)


@router.post(
    "/providers/{key}/validate",
    response_model=AIProviderCheck,
    responses=errors(401, 403, 404),
    description="One tiny live call with the server's key and the default model, to check the "
    "provider works. Recorded in the audit log.",
)
async def validate_provider(
    request: Request,
    key: str = Path(pattern=r"^[a-z][a-z0-9_]{0,39}$"),
    current: CurrentAdmin = ADMIN,
    db: AsyncSession = DB,
):
    return await ai_admin.validate_provider(db, _actor(current, request), key)


@router.get(
    "/failures",
    response_model=Page[AIFailure],
    responses=errors(401, 403),
    description="AI calls that gave no usable answer, newest first.",
)
async def list_failures(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = DB,
):
    items, total = await ai_admin.failures(db, limit, offset)
    return Page[AIFailure](items=items, total=total, limit=limit, offset=offset)
