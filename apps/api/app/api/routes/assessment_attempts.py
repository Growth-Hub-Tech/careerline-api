"""Taking an organisation assessment (the attempt an accepted invitation started).
Only the candidate whose attempt it is: anyone else gets a 404. Access: app/core/permissions.py."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import IdempotencyKey, get_current_learner, get_db
from app.api.routes import integrity_routes
from app.assessments import fixed_form, sharing
from app.core.responses import EnvelopeRoute, errors
from app.models.models import Learner
from app.schemas.integrity import IntegrityDecision, IntegrityEventBatch
from app.schemas.org_assessments import AnswerSave, AssessmentAttemptState
from app.schemas.results import ResultSharing, ResultSharingUpdate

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


def _image_url(request: Request, attempt_id: int) -> str:
    return str(request.url_for("download_assessment_result_image", attempt_id=attempt_id))


@router.get(
    "/{attempt_id}/sharing",
    response_model=ResultSharing,
    responses=errors(401, 404, 409),
    description="The candidate's result number (issued when the result was scored). Private "
    "until is_public is on; can_be_public false: the organisation does not allow sharing. 409: "
    "no score yet.",
)
async def get_sharing(
    attempt_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await sharing.org_sharing(
        db, attempt_id, current_learner.learner_id, _image_url(request, attempt_id)
    )


@router.patch(
    "/{attempt_id}/sharing",
    response_model=ResultSharing,
    responses=errors(401, 404, 409, 422),
    description="is_public on: anyone with the number can verify it (409 sharing_not_allowed: "
    "the assessment does not allow it; 409 result_revoked: it was withdrawn). Turning a public "
    "result off withdraws it for good. show_score off: verification shows the level only.",
)
async def update_sharing(
    attempt_id: int,
    data: ResultSharingUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await sharing.update_org_sharing(
        db, attempt_id, current_learner.learner_id, data, _image_url(request, attempt_id)
    )


@router.get(
    "/{attempt_id}/image.png",
    response_class=Response,
    responses={
        200: {"content": {"image/png": {}}, "description": "The image"},
        **errors(401, 404, 409),
    },
    description="The result as a 1200x630 PNG, with its number and verification address.",
)
async def download_assessment_result_image(
    attempt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    png, filename = await sharing.org_image(db, attempt_id, current_learner.learner_id)
    return Response(
        content=png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )
