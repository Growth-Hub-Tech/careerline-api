"""The signed-in person's in-app notices (CareerLine sends no email). Access: app/core/permissions.py."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_learner, get_db
from app.core.responses import EnvelopeRoute, errors
from app.models.models import Learner
from app.platform import notifications
from app.schemas.notifications import NotificationOut

router = APIRouter(prefix="/notifications", tags=["Notifications"], route_class=EnvelopeRoute)


@router.get(
    "",
    response_model=list[NotificationOut],
    responses=errors(401),
    description="The newest 50 notices to your email, newest first. Fetching them marks them "
    "delivered.",
)
async def list_notifications(
    db: AsyncSession = Depends(get_db, scope="function"),
    learner: Learner = Depends(get_current_learner),
):
    return await notifications.for_recipient(db, learner.email)


@router.post(
    "/{notification_id}/seen",
    response_model=NotificationOut,
    responses=errors(401, 404),
    description="Marks one notice seen. 404: not yours.",
)
async def mark_seen(
    notification_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    learner: Learner = Depends(get_current_learner),
):
    return await notifications.mark_seen(db, learner.email, notification_id)
