"""Referral links: a person makes a link (optionally for one email); a sign-up through it is
recorded against them. Each link is used once. Tracking only: nothing is paid or credited."""

import secrets
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ConflictError
from app.core.logging import get_logger
from app.models.models import Learner
from app.models.referrals import Referral
from app.schemas.referrals import Referral as ReferralOut

logger = get_logger(__name__)

# A person cannot pile up unused links
OPEN_REFERRALS_LIMIT = 50


def _out(row: Referral) -> ReferralOut:
    return ReferralOut(
        code=row.code,
        url=f"{settings.FRONTEND_URL.rstrip('/')}/sign-up?ref={row.code}",
        invited_email=row.invited_email,
        signed_up=row.signed_up_learner_id is not None,
        signed_up_at=row.signed_up_at,
        created_at=row.created_at,
    )


async def mine(db: AsyncSession, learner_id: int) -> list[ReferralOut]:
    rows = await db.scalars(
        select(Referral).where(Referral.referrer_id == learner_id).order_by(Referral.id.desc())
    )
    return [_out(row) for row in rows]


async def create(db: AsyncSession, learner: Learner, invited_email: str | None) -> ReferralOut:
    unused = await db.scalar(
        select(func.count())
        .select_from(Referral)
        .where(Referral.referrer_id == learner.learner_id, Referral.signed_up_learner_id.is_(None))
    )
    if (unused or 0) >= OPEN_REFERRALS_LIMIT:
        raise ConflictError(f"You already have {OPEN_REFERRALS_LIMIT} unused referral links")
    row = Referral(
        referrer_id=learner.learner_id,
        code=secrets.token_urlsafe(12),
        invited_email=invited_email.strip().lower() if invited_email else None,
    )
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return _out(row)


async def redeem(db: AsyncSession, code: str | None, new_account: Learner) -> None:
    """Records a sign-up through `code`. Never fails the sign-up: a wrong code is ignored."""
    if not code:
        return
    row = await db.scalar(select(Referral).where(Referral.code == code.strip()).with_for_update())
    if (
        row is None
        or row.signed_up_learner_id is not None
        or (row.invited_email and row.invited_email != new_account.email)
    ):
        logger.info("referral_ignored", reason="unknown_used_or_other_email")
        return
    row.signed_up_learner_id = new_account.learner_id
    row.signed_up_at = datetime.now(UTC)
    logger.info("referral_redeemed", referral_id=row.id, learner_id=new_account.learner_id)
