"""Admin sessions: a random token in the admin cookie, only its SHA-256 in admin_sessions.

Unlike a learner's JWT, the token carries nothing: it means something only while its row is
open, so signing out, changing the password or disabling the admin ends it at once.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin import AdminSession, PlatformAdmin

# The admin area's cookie. It is scoped to the admin API's path and host-only, so the browser
# never sends it to learner routes or to another site.
ADMIN_SESSION_COOKIE = "careerline_admin_session"
# A working day: an admin signs in again each day
ADMIN_SESSION_HOURS = 8


@dataclass
class CurrentAdmin:
    session: AdminSession
    admin: PlatformAdmin


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def start(db: AsyncSession, admin: PlatformAdmin, user_agent: str | None) -> str:
    """Open a session for the admin; returns the token for the cookie."""
    token = secrets.token_urlsafe(32)
    db.add(
        AdminSession(
            id=uuid.uuid4(),
            admin_id=admin.id,
            token_hash=_digest(token),
            expires_at=datetime.now(UTC) + timedelta(hours=ADMIN_SESSION_HOURS),
            user_agent=(user_agent or "")[:300] or None,
        )
    )
    await db.flush()
    return token


async def find_active(db: AsyncSession, token: str) -> CurrentAdmin | None:
    if not token or len(token) > 200:
        return None
    row = (
        await db.execute(
            select(AdminSession, PlatformAdmin)
            .join(PlatformAdmin, PlatformAdmin.id == AdminSession.admin_id)
            .where(
                AdminSession.token_hash == _digest(token),
                AdminSession.revoked_at.is_(None),
                AdminSession.expires_at > datetime.now(UTC),
                PlatformAdmin.status == "active",
            )
        )
    ).first()
    if row is None:
        return None
    session, admin = row
    return CurrentAdmin(session=session, admin=admin)


def revoke(session: AdminSession, reason: str) -> None:
    session.revoked_at = datetime.now(UTC)
    session.revoked_reason = reason


async def revoke_all(
    db: AsyncSession, admin_id: int, reason: str, *, keep: uuid.UUID | None = None
) -> None:
    query = update(AdminSession).where(
        AdminSession.admin_id == admin_id, AdminSession.revoked_at.is_(None)
    )
    if keep is not None:
        query = query.where(AdminSession.id != keep)
    await db.execute(query.values(revoked_at=datetime.now(UTC), revoked_reason=reason))
