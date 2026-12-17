"""In-app notifications: the one place that writes the notifications table.

CareerLine sends no email, so a notice waits in the app for the person it is addressed to (by
email: an invitee may not have an account yet). Delivery is tracked as the app sees it:
delivered when their app first fetches it, seen when they mark it seen, opened when they open
the invitation it is about. Another channel (email) would be another `channel` value.
"""

from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.models.platform import Notification
from app.schemas.notifications import NoticeSummary, NotificationOut

logger = get_logger(__name__)

MAX_LISTED = 50


def _now() -> datetime:
    return datetime.now(UTC)


async def notify(
    db: AsyncSession,
    *,
    email: str,
    kind: str,
    title: str,
    body: str | None = None,
    invitation_id: int | None = None,
    dedupe_key: str | None = None,
) -> bool:
    """Adds a notice in the caller's transaction. False: one with this dedupe key exists."""
    added = await db.execute(
        insert(Notification)
        .values(
            recipient_email=email.strip().lower(),
            kind=kind,
            title=title,
            body=body,
            invitation_id=invitation_id,
            dedupe_key=dedupe_key,
        )
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(Notification.id)
    )
    created = added.scalar_one_or_none() is not None
    if created:
        logger.info("notification_added", kind=kind, invitation_id=invitation_id)
    return created


def _out(row: Notification) -> NotificationOut:
    return NotificationOut(
        notification_id=row.id,
        kind=row.kind,
        title=row.title,
        body=row.body,
        invitation_id=row.invitation_id,
        created_at=row.created_at,
        delivered_at=row.delivered_at,
        seen_at=row.seen_at,
        opened_at=row.opened_at,
    )


async def for_recipient(db: AsyncSession, email: str) -> list[NotificationOut]:
    """The latest notices for this email; fetching them marks them delivered."""
    wanted = email.strip().lower()
    rows = list(
        await db.scalars(
            select(Notification)
            .where(Notification.recipient_email == wanted)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .limit(MAX_LISTED)
        )
    )
    now = _now()
    fresh = [r.id for r in rows if r.delivered_at is None]
    if fresh:
        await db.execute(
            update(Notification).where(Notification.id.in_(fresh)).values(delivered_at=now)
        )
        for row in rows:
            if row.id in fresh:
                row.delivered_at = now
    return [_out(r) for r in rows]


async def mark_seen(db: AsyncSession, email: str, notification_id: int) -> NotificationOut:
    row = await db.get(Notification, notification_id)
    if row is None or row.recipient_email != email.strip().lower():
        raise NotFoundError(f"Notification {notification_id} not found")
    now = _now()
    row.delivered_at = row.delivered_at or now
    row.seen_at = row.seen_at or now
    await db.flush()
    return _out(row)


async def mark_opened(db: AsyncSession, invitation_id: int) -> None:
    """The invitation's link was opened: its notices count as opened (and so delivered)."""
    now = _now()
    await db.execute(
        update(Notification)
        .where(Notification.invitation_id == invitation_id, Notification.opened_at.is_(None))
        .values(opened_at=now, delivered_at=func.coalesce(Notification.delivered_at, now))
    )


async def latest_by_invitation(
    db: AsyncSession, invitation_ids: set[int]
) -> dict[int, NoticeSummary]:
    """Each invitation's newest notice, for the organisation's view of delivery."""
    if not invitation_ids:
        return {}
    rows = await db.scalars(
        select(Notification)
        .where(Notification.invitation_id.in_(invitation_ids))
        .distinct(Notification.invitation_id)
        .order_by(
            Notification.invitation_id, Notification.created_at.desc(), Notification.id.desc()
        )
    )
    return {
        r.invitation_id: NoticeSummary(
            kind=r.kind,
            created_at=r.created_at,
            delivered_at=r.delivered_at,
            seen_at=r.seen_at,
            opened_at=r.opened_at,
        )
        for r in rows
        if r.invitation_id is not None
    }
