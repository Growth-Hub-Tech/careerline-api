from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.sessions import CurrentAdmin
from app.api.deps import get_current_admin, get_db
from app.core.rate_limit import client_ip
from app.core.responses import EnvelopeRoute, errors
from app.platform import audit_log, flags
from app.schemas.admin import (
    FLAG_KEY_PATTERN,
    AdminFeatureFlag,
    AdminFeatureFlagUpdate,
    AuditEntry,
)
from app.schemas.common import Page

router = APIRouter(prefix="/admin", tags=["Admin"], route_class=EnvelopeRoute)


@router.get("/feature-flags", response_model=list[AdminFeatureFlag], responses=errors(401, 403))
async def list_flags(db: AsyncSession = Depends(get_db, scope="function")):
    return [
        AdminFeatureFlag.model_validate(flag, from_attributes=True)
        for flag in await flags.list_flags(db)
    ]


@router.put(
    "/feature-flags/{key}",
    response_model=AdminFeatureFlag,
    responses=errors(401, 403, 422),
    description="Creates the flag or changes it. Recorded in the audit log.",
)
async def set_flag(
    data: AdminFeatureFlagUpdate,
    request: Request,
    key: str = Path(pattern=FLAG_KEY_PATTERN),
    current: CurrentAdmin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    flag, before = await flags.set_flag(
        db,
        key,
        enabled=data.enabled,
        organisation_ids=data.organisation_ids,
        description=data.description,
    )
    await audit_log.record(
        db,
        action="feature_flag.changed",
        actor_kind="admin",
        actor_id=current.admin.id,
        target_type="feature_flag",
        target_id=key,
        ip=client_ip(request),
        details={
            "before": before,
            "after": {"enabled": flag.enabled, "organisation_ids": list(flag.organisation_ids)},
        },
    )
    return AdminFeatureFlag.model_validate(flag, from_attributes=True)


@router.get("/audit-log", response_model=Page[AuditEntry], responses=errors(401, 403))
async def list_audit_log(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    action: str | None = Query(None, max_length=80),
    actor_kind: str | None = Query(None, pattern="^(account|admin|system)$"),
    organisation_id: int | None = Query(None, ge=1),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    rows, total = await audit_log.page(
        db,
        limit=limit,
        offset=offset,
        action=action,
        actor_kind=actor_kind,
        organisation_id=organisation_id,
    )
    return Page[AuditEntry](
        items=[AuditEntry.model_validate(row, from_attributes=True) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
