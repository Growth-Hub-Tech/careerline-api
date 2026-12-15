"""Taking an organisation assessment (the attempt an accepted invitation started).
Only the candidate whose attempt it is: anyone else gets a 404. Access: app/core/permissions.py."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import IdempotencyKey, get_current_learner, get_db
from app.api.routes import integrity_routes
from app.assessments import fixed_form
from app.core.responses import EnvelopeRoute, errors
from app.models.models import Learner
from app.schemas.integrity import IntegrityDecision, IntegrityEventBatch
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
    description="Saves (or, with selected [] or an empty response, clears) one answer: option "
    "indexes for a choice question, a response for a written one. 409: already submitted; 409 "
    "invalid_answer: the answer does not fit the question (more than one option for a question "
    "that takes one, a written answer to a choice question, too long).",
)
async def save_answer(
    attempt_id: int,
    data: AnswerSave,
    idempotency_key: IdempotencyKey = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await fixed_form.save_answer(
        db,
        attempt_id,
        current_learner.learner_id,
        data.question_id,
        data.selected,
        data.response,
        idempotency_key,
    )


@router.post(
    "/{attempt_id}/submit",
    response_model=AssessmentAttemptState,
    responses=errors(401, 404, 422),
    description="Submits and scores it (submitting twice is fine: the second gets the first "
    "result). With written answers, evaluation_status is pending_evaluation and the score "
    "follows once they are graded.",
)
async def submit_attempt(
    attempt_id: int,
    idempotency_key: IdempotencyKey = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await fixed_form.submit(db, attempt_id, current_learner.learner_id, idempotency_key)


@router.post(
    "/{attempt_id}/integrity-events",
    response_model=IntegrityDecision,
    responses=errors(401, 404, 409, 422, 429),
    description=integrity_routes.EVENTS_DESCRIPTION,
)
async def record_integrity_events(
    attempt_id: int,
    data: IntegrityEventBatch,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await integrity_routes.record(db, "org", attempt_id, current_learner, data)
