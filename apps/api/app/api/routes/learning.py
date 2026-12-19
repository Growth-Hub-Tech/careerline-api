from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_learner, get_db
from app.core.responses import EnvelopeRoute, errors
from app.learning import paths
from app.models.models import Learner
from app.schemas.learning import (
    LearningPath,
    LearningPathItemUpdate,
    LearningPathSummary,
    LearningPathUpdate,
    LearningProgress,
)

# A learner's learning paths: built from their test results, one weakness per item
router = APIRouter(prefix="/learning", tags=["Learning"], route_class=EnvelopeRoute)

DB = Depends(get_db, scope="function")
ME = Depends(get_current_learner)


@router.get(
    "/paths",
    response_model=list[LearningPathSummary],
    responses=errors(401, 403),
    description="My learning paths: active ones first, then the newest.",
)
async def my_learning_paths(db: AsyncSession = DB, me: Learner = ME):
    return await paths.list_paths(db, me.learner_id)


@router.get(
    "/paths/{path_id}",
    response_model=LearningPath,
    responses=errors(401, 403, 404),
    description="404: no learning path of yours with this id.",
)
async def my_learning_path(path_id: int, db: AsyncSession = DB, me: Learner = ME):
    return await paths.get_path(db, path_id, me.learner_id)


@router.patch(
    "/paths/{path_id}",
    response_model=LearningPath,
    responses=errors(401, 403, 404, 422),
    description="Change the level the path aims for.",
)
async def update_learning_path(
    path_id: int, data: LearningPathUpdate, db: AsyncSession = DB, me: Learner = ME
):
    return await paths.set_target(db, path_id, me.learner_id, data.target_level)


@router.patch(
    "/paths/{path_id}/items/{item_id}",
    response_model=LearningPath,
    responses=errors(401, 403, 404, 422),
    description="Mark an item done (or not done). Marking it done again keeps the first time.",
)
async def update_learning_path_item(
    path_id: int,
    item_id: int,
    data: LearningPathItemUpdate,
    db: AsyncSession = DB,
    me: Learner = ME,
):
    return await paths.set_item_done(db, path_id, item_id, me.learner_id, data.done)


@router.get(
    "/progress",
    response_model=LearningProgress,
    responses=errors(401, 403, 404, 422),
    description="A skill over time: every finished test (level and score) and every learning "
    "path, oldest first. 404: no skill with this id.",
)
async def my_learning_progress(
    skill_id: int = Query(..., ge=1), db: AsyncSession = DB, me: Learner = ME
):
    return await paths.progress(db, me.learner_id, skill_id)
