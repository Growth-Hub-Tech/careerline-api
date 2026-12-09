from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts import referrals
from app.accounts.session_service import CurrentSession
from app.api.deps import get_current_session, get_db
from app.core.responses import EnvelopeRoute, errors
from app.schemas.referrals import Referral, ReferralCreate

router = APIRouter(prefix="/referrals", tags=["Referrals"], route_class=EnvelopeRoute)


# MY REFERRAL LINKS: newest first; signed_up once someone made an account through one
@router.get("", response_model=list[Referral], responses=errors(401))
async def list_my_referrals(
    current: CurrentSession = Depends(get_current_session),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    return await referrals.mine(db, current.learner.learner_id)


# A NEW REFERRAL LINK: used once; with invited_email, only that email can use it
@router.post("", response_model=Referral, status_code=201, responses=errors(401, 409, 422))
async def create_referral(
    data: ReferralCreate,
    current: CurrentSession = Depends(get_current_session),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    return await referrals.create(db, current.learner, str(data.invited_email or "") or None)
