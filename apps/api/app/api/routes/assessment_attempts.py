"""Taking an organisation assessment (the attempt an accepted invitation started).
Only the candidate whose attempt it is: anyone else gets a 404. Access: app/core/permissions.py."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_learner, get_db
from app.assessments import fixed_form
from app.core.responses import EnvelopeRoute, errors
from app.models.models import Learner
from app.schemas.org_assessments import AnswerSave, AssessmentAttemptState

router = APIRouter(
    prefix="/assessment-attempts", tags=["Organisation assessments"], route_class=EnvelopeRoute
)


@router.get(
    "/{attempt_id}",
    response_model=AssessmentAttemptState,
    responses=errors(401, 404),
    description="The questions (never the answers), the answers saved so far and the time left. "
    "Once the time is up the attempt is submitted with the answers saved.",
)
async def get_attempt(
    attempt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await fixed_form.attempt_state(db, attempt_id, current_learner.learner_id)


@router.put(
    "/{attempt_id}/answers",
    response_model=AssessmentAttemptState,
    responses=errors(401, 404, 409, 422),
    description="Saves (or with selected [] clears) one answer. 409: already submitted, or more "
    "than one option for a question that takes one.",
)
async def save_answer(
    attempt_id: int,
    data: AnswerSave,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await fixed_form.save_answer(
        db, attempt_id, current_learner.learner_id, data.question_id, data.selected
    )


@router.post(
    "/{attempt_id}/submit",
    response_model=AssessmentAttemptState,
    responses=errors(401, 404),
    description="Submits and scores it (submitting twice is fine).",
)
async def submit_attempt(
    attempt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await fixed_form.submit(db, attempt_id, current_learner.learner_id)
