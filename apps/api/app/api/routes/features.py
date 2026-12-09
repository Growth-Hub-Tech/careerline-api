from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_membership, get_db
from app.core.responses import EnvelopeRoute
from app.models.organisations import OrganisationMember
from app.platform import flags
from app.schemas.platform import Features

router = APIRouter(prefix="/features", tags=["Features"], route_class=EnvelopeRoute)


# FEATURE FLAGS: which large features are on for the caller. Only for showing or hiding screens:
# the routes behind a feature check the same flag on the server.
@router.get("", response_model=Features)
async def list_features(
    membership: OrganisationMember | None = Depends(current_membership),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    organisation_id = membership.organisation_id if membership else None
    return Features(features=await flags.all_for(db, organisation_id))
