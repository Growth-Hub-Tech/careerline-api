"""The audit log: one row per change worth answering for (admin changes, settings, access).

record() adds the row in the caller's transaction, so the entry and the change it describes are
saved together or not at all. There is no update path, and the database refuses UPDATE.
"""

import hashlib
import hmac
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.platform import AuditLog

ActorKind = Literal["account", "admin", "system"]


def hash_ip(ip: str | None) -> str | None:
    if not ip:
        return None
    return hmac.new(
        settings.SECRET_KEY.encode(), f"audit-ip:{ip}".encode(), hashlib.sha256
    ).hexdigest()


async def record(
    db: AsyncSession,
    *,
    action: str,
    actor_kind: ActorKind,
    actor_id: int | None = None,
    organisation_id: int | None = None,
    target_type: str | None = None,
    target_id: str | int | None = None,
    ip: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        action=action,
        actor_kind=actor_kind,
        actor_id=actor_id,
        organisation_id=organisation_id,
        target_type=target_type,
        target_id=None if target_id is None else str(target_id),
        ip_hash=hash_ip(ip),
        details=details or {},
    )
    db.add(entry)
    await db.flush()
    return entry
