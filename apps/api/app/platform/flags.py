"""Feature flags: large features ship turned off, then on for one organisation, then for all.

The server decides with is_on(); GET /features only tells the frontend what to show. A key with
no row is off, so code can check a flag before anyone has created it.
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.platform import FeatureFlag


def _on(flag: FeatureFlag, organisation_id: int | None) -> bool:
    return flag.enabled or (
        organisation_id is not None and organisation_id in flag.organisation_ids
    )


async def is_on(db: AsyncSession, key: str, organisation_id: int | None = None) -> bool:
    flag = await db.get(FeatureFlag, key)
    return flag is not None and _on(flag, organisation_id)


async def all_for(db: AsyncSession, organisation_id: int | None = None) -> dict[str, bool]:
    """Every flag, on or off for this caller (organisation_id: the caller's organisation)."""
    flags = (await db.scalars(select(FeatureFlag).order_by(FeatureFlag.key))).all()
    return {flag.key: _on(flag, organisation_id) for flag in flags}


async def list_flags(db: AsyncSession) -> list[FeatureFlag]:
    return list((await db.scalars(select(FeatureFlag).order_by(FeatureFlag.key))).all())


async def set_flag(
    db: AsyncSession,
    key: str,
    *,
    enabled: bool,
    organisation_ids: list[int],
    description: str | None,
) -> tuple[FeatureFlag, dict[str, object]]:
    """Create or change a flag; returns it and what it was before (empty for a new flag).

    The row is locked first, so two admins changing one flag at once can't both read the old
    value and record the wrong "before" in the audit log.
    """
    flag = await db.scalar(select(FeatureFlag).where(FeatureFlag.key == key).with_for_update())
    before: dict[str, object] = {}
    if flag is None:
        flag = FeatureFlag(key=key)
        db.add(flag)
    else:
        before = {"enabled": flag.enabled, "organisation_ids": list(flag.organisation_ids)}
    flag.enabled = enabled
    flag.organisation_ids = sorted(set(organisation_ids))
    flag.description = description
    flag.updated_at = func.now()
    await db.flush()
    await db.refresh(flag)
    return flag, before
