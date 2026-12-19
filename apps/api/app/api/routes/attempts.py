from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import IdempotencyKey, get_current_learner, get_db, require_same_learner
from app.api.routes import integrity_routes
from app.assessments import integrity
from app.assessments.test_taking_service import (
    answer_question,
    attempt_result,
    current_state,
)
from app.assessments.test_taking_service import cancel as cancel_test
from app.assessments.test_taking_service import start_or_resume as start_attempt
from app.core.exceptions import BadRequestError, ForbiddenError, GoneError, NotFoundError
from app.core.responses import EnvelopeRoute, errors, ok
from app.models.models import AttemptStatus, Learner, TestAttempt
from app.schemas.attempts import (
    AnswerRequest,
    AttemptReview,
    AttemptState,
    StartAttemptRequest,
    SubmitRequest,
)
from app.schemas.integrity import IntegrityDecision, IntegrityEventBatch, MonitoringNotice
from app.services.explanations import attempt_review

# Create a router for attempt endpoints
router = APIRouter(prefix="/attempts", tags=["Attempts"], route_class=EnvelopeRoute)


# Percentage for scored attempts only, so a real 0% shows as 0.
# (The column defaults to 0 while an attempt is in progress, so those stay null.)
SCORED_STATUSES = (AttemptStatus.PASSED, AttemptStatus.FAILED, AttemptStatus.COMPLETED)


def score_or_none(attempt):
    if attempt.attempt_status in SCORED_STATUSES and attempt.overall_percentage is not None:
        return float(attempt.overall_percentage)
    return None


# START (OR RESUME) A TEST: the adaptive test, one question at a time
@router.post(
    "/start",
    response_model=AttemptState,
    responses=errors(401, 402, 404, 409),
    description="Starts the adaptive test of a skill and returns its first question, or resumes "
    "the test already in progress for that skill (resumed: true, the same question). The person's level "
    "(last result in the skill, else declared_level, else years of experience, else JUNIOR) sets "
    "the first "
    "question's level, total_questions and expires_at: BEGINNER 12 questions at 60s each, "
    "JUNIOR 14 at 53s, MID 16 at 47s, ADVANCED 18 at 40s. Harder after a right answer and "
    "easier after a wrong one. "
    "declared_level: the level the person claims (BEGINNER, JUNIOR, MID or ADVANCED); it is kept "
    "and shown next to the assessed level, and starts a first test in the skill at that level, "
    "but never scores: the level awarded comes from the answers alone (an unknown value is "
    "ignored). 409 skill_not_ready: the skill cannot be tested yet. "
    "A paid test (price_credits in GET /tests) takes its credits when a new test starts; 402 "
    "payment_required without enough credits (see GET /tests/{test_id}/access).",
)
async def start_test_attempt(
    data: StartAttemptRequest,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await start_attempt(
        db,
        current_learner.learner_id,
        data.skill_id,
        charge=True,
        claimed_level=data.declared_level,
        monitoring_consent=data.monitoring_consent_version,
    )


@router.get(
    "/monitoring",
    response_model=MonitoringNotice,
    description="What a skill test records while it runs, to show before it starts. Send "
    "consent_version back as monitoring_consent_version on POST /attempts/start.",
)
async def monitoring_notice():
    return integrity.individual_notice()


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
    return await integrity_routes.record(db, "test", attempt_id, current_learner, data)


# THE QUESTION TO ANSWER NOW (resume after a reload)
@router.get(
    "/{attempt_id}/question",
    response_model=AttemptState,
    responses=errors(401, 403, 404),
    description="Where the test stands: the question to answer now (status in_progress), the "
    "result (completed), or expired (the time ran out before enough answers for a result).",
)
async def get_current_question(
    attempt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await current_state(db, attempt_id, current_learner.learner_id)


# ANSWER THE CURRENT QUESTION: the answer to it is never sent back
@router.post(
    "/{attempt_id}/answer",
    response_model=AttemptState,
    responses=errors(400, 401, 403, 404, 409, 410, 422),
    description="Answers the question to answer now and returns the next one, or, after the "
    "last question, the result (status completed, with result and recommendations). 409 "
    "not_current_question: that question is not the one to answer now (already answered, or "
    "never served); 409 attempt_finished: the test is over; 410 expired: the time ran out "
    "(details.status says whether it was scored: completed, or expired).",
)
async def answer_current_question(
    attempt_id: int,
    data: AnswerRequest,
    idempotency_key: IdempotencyKey = None,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await answer_question(
        db,
        attempt_id,
        current_learner.learner_id,
        data.question_id,
        data.selected_option_id,
        idempotency_key,
    )


# REVIEW A FINISHED TEST: right answers and explanations, only once the test is over
@router.get(
    "/{attempt_id}/review",
    response_model=AttemptReview,
    responses=errors(401, 403, 404, 409),
    description="A finished test question by question: the options in the order they were "
    "shown, the person's choice, the right answer and an explanation. 409 "
    "attempt_not_finished while the test is running (nothing about the answers is shown "
    "before the end). explanation_source ai: written by the AI (once per question, then kept); "
    "standard: the plain explanation. ai_explanations generating: ask again in a few seconds.",
)
async def review_attempt(
    attempt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await attempt_review(db, attempt_id, current_learner.learner_id)


# THE OLD FIXED PASS/FAIL TEST: retired
@router.post("/submit", responses=errors(410), deprecated=True)
async def submit_answers(data: SubmitRequest):
    raise GoneError(
        "The fixed pass/fail test is retired: answer one question at a time with "
        "POST /attempts/{attempt_id}/answer"
    )


# MY ATTEMPT HISTORY: the learner comes from the session
@router.get("/me", responses=errors(401))
async def get_my_attempts(
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    return await get_learner_attempts(
        current_learner.learner_id, limit, offset, db, current_learner
    )


@router.get("/{attempt_id}", responses=errors(401, 403, 404))
async def get_attempt(
    attempt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    result = await db.execute(select(TestAttempt).where(TestAttempt.attempt_id == attempt_id))
    attempt = result.scalar_one_or_none()
    if not attempt:
        raise NotFoundError(f"Attempt {attempt_id} not found")
    require_same_learner(attempt.learner_id, current_learner)
    attempt_outcome = await attempt_result(db, attempt)

    return {
        "attempt": {
            "attempt_id": attempt.attempt_id,
            "learner_id": attempt.learner_id,
            "skill_id": attempt.skill_id,
            "attempt_status": attempt.attempt_status.value.lower(),
            "overall_percentage": score_or_none(attempt),
            "start_time": attempt.start_time,
            "end_time": attempt.end_time,
            # the result of a finished adaptive test (null otherwise)
            "result": attempt_outcome.model_dump(mode="json") if attempt_outcome else None,
        }
    }


# GET ATTEMPT HISTORY FOR A LEARNER
# (deprecated: use /attempts/me)
@router.get("/learner/{learner_id}", responses=errors(401, 403), deprecated=True)
async def get_learner_attempts(
    learner_id: int,
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    require_same_learner(learner_id, current_learner)
    result = await db.execute(
        select(TestAttempt)
        .where(TestAttempt.learner_id == learner_id)
        .order_by(TestAttempt.start_time.desc())
        .offset(offset)
        .limit(limit)
    )
    attempts = result.scalars().all()
    # total is every attempt this person has, not just the page they asked for
    total = await db.scalar(
        select(func.count()).select_from(TestAttempt).where(TestAttempt.learner_id == learner_id)
    )

    return {
        "learner_id": learner_id,
        "total": total or 0,
        "attempts": [
            {
                "attempt_id": a.attempt_id,
                "skill_id": a.skill_id,
                "attempt_status": a.attempt_status.value.lower(),
                "overall_percentage": score_or_none(a),
                "start_time": a.start_time,
                "end_time": a.end_time,
            }
            for a in attempts
        ],
    }


# CANCEL AN IN-PROGRESS ATTEMPT
@router.patch("/{attempt_id}/cancel", responses=errors(400, 401, 403, 404))
async def cancel_attempt(
    attempt_id: int,
    db: AsyncSession = Depends(get_db, scope="function"),
    current_learner: Learner = Depends(get_current_learner),
):
    result = await db.execute(select(TestAttempt).where(TestAttempt.attempt_id == attempt_id))
    attempt = result.scalar_one_or_none()
    if not attempt:
        raise NotFoundError(f"Attempt {attempt_id} not found")

    # Only the learner who owns the attempt can cancel it
    if attempt.learner_id != current_learner.learner_id:
        raise ForbiddenError(f"Attempt {attempt_id} does not belong to you")

    # Check if already completed
    if attempt.attempt_status != AttemptStatus.IN_PROGRESS:
        raise BadRequestError(
            f"Cannot cancel attempt that is already {attempt.attempt_status.value.lower()}"
        )

    # Cancel the attempt (a paid test with no answer yet gives its credits back)
    await cancel_test(db, attempt)
    return ok(message=f"Attempt {attempt_id} cancelled successfully")
