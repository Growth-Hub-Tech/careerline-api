"""Taking an organisation assessment: one attempt per invitation, over one fixed version.

The candidate gets every question at once (never the answer key), saves answers as they go and
submits. When the time is up the attempt is submitted with the answers saved so far (ended_by
time_up). A question counts as right only when exactly its correct options were chosen.
Unanswered questions count as wrong.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments.builder import settings_of
from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.models.assessments import (
    Assessment,
    AssessmentAttempt,
    AssessmentQuestion,
    AssessmentVersion,
)
from app.schemas.org_assessments import AssessmentAttemptState, AttemptQuestion

logger = get_logger(__name__)


class NotAvailableError(ConflictError):
    code = "not_available"


def _now() -> datetime:
    return datetime.now(UTC)


async def _questions(db: AsyncSession, version_id: int) -> list[AssessmentQuestion]:
    return list(
        await db.scalars(
            select(AssessmentQuestion)
            .where(AssessmentQuestion.version_id == version_id)
            .order_by(AssessmentQuestion.position)
        )
    )


async def start_for_invitation(
    db: AsyncSession, version_id: int, learner_id: int, invitation_id: int
) -> AssessmentAttempt:
    """The invitation's attempt: started now, or the one already started (never a second)."""
    existing = await db.scalar(
        select(AssessmentAttempt).where(AssessmentAttempt.invitation_id == invitation_id)
    )
    if existing is not None:
        return existing
    version = await db.get(AssessmentVersion, version_id)
    if version is None:
        raise NotFoundError("This assessment no longer exists")
    settings = settings_of(version)
    now = _now()
    if settings.available_from and now < settings.available_from:
        raise NotAvailableError(
            f"This assessment opens on {settings.available_from:%d %b %Y %H:%M} UTC"
        )
    if settings.available_until and now >= settings.available_until:
        raise NotAvailableError("This assessment has closed")
    expires = now + timedelta(minutes=settings.time_limit_minutes)
    if settings.available_until and settings.available_until < expires:
        expires = settings.available_until
    row = AssessmentAttempt(
        version_id=version_id,
        learner_id=learner_id,
        invitation_id=invitation_id,
        status="in_progress",
        started_at=now,
        expires_at=expires,
        answers={},
    )
    db.add(row)
    await db.flush()
    logger.info("assessment_attempt_started", attempt_id=row.id, invitation_id=invitation_id)
    return row


async def attempt_ids_for_invitations(db: AsyncSession, invitation_ids: set[int]) -> dict[int, int]:
    if not invitation_ids:
        return {}
    rows = await db.execute(
        select(AssessmentAttempt.invitation_id, AssessmentAttempt.id).where(
            AssessmentAttempt.invitation_id.in_(invitation_ids)
        )
    )
    return {invitation_id: attempt_id for invitation_id, attempt_id in rows.all()}


def is_right(question: AssessmentQuestion, chosen: list[int] | None) -> bool:
    return bool(chosen) and sorted(chosen or []) == sorted(question.correct)


def _pct(correct: int, total: int) -> float:
    return round(100 * correct / total, 2) if total else 0.0


def score(
    questions: list[AssessmentQuestion], answers: dict[str, list[int]], skill_ids: list[int]
) -> tuple[float, list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """(overall %, per-skill scores in the version's skill order, per-difficulty scores)."""
    by_skill = {i: [0, 0] for i in skill_ids}
    by_difficulty: dict[str, list[int]] = {}
    right = 0
    for q in questions:
        ok = is_right(q, answers.get(str(q.id)))
        right += ok
        tally = by_skill.setdefault(q.skill_id, [0, 0])
        tally[0] += ok
        tally[1] += 1
        d = by_difficulty.setdefault(q.difficulty, [0, 0])
        d[0] += ok
        d[1] += 1
    skills = [
        {"skill_id": i, "correct": c, "total": t, "percentage": _pct(c, t)}
        for i, (c, t) in by_skill.items()
    ]
    difficulties = {
        k: {"correct": c, "total": t, "percentage": _pct(c, t)}
        for k, (c, t) in by_difficulty.items()
    }
    return _pct(right, len(questions)), skills, difficulties


async def _submit(db: AsyncSession, attempt: AssessmentAttempt, ended_by: str) -> None:
    from app.organisations.invitation_completion import complete_assessment_invitation

    version = await db.get(AssessmentVersion, attempt.version_id)
    assert version is not None
    settings = settings_of(version)
    overall, skills, difficulties = score(
        await _questions(db, version.id), attempt.answers or {}, settings.skill_ids
    )
    attempt.status = "submitted"
    attempt.submitted_at = min(_now(), attempt.expires_at) if ended_by == "time_up" else _now()
    attempt.ended_by = ended_by
    attempt.score = overall
    attempt.passed = overall >= settings.passing_score
    attempt.skill_scores = skills
    attempt.difficulty_scores = difficulties
    await db.flush()
    if attempt.invitation_id is not None:
        await complete_assessment_invitation(db, attempt.invitation_id)
    logger.info("assessment_attempt_submitted", attempt_id=attempt.id, ended_by=ended_by)


async def _own(db: AsyncSession, attempt_id: int, learner_id: int) -> AssessmentAttempt:
    row = await db.scalar(
        select(AssessmentAttempt).where(AssessmentAttempt.id == attempt_id).with_for_update()
    )
    if row is None or row.learner_id != learner_id:
        raise NotFoundError(f"Assessment attempt {attempt_id} not found")
    if row.status == "in_progress" and _now() >= row.expires_at:
        await _submit(db, row, "time_up")
    return row


async def _state(db: AsyncSession, attempt: AssessmentAttempt) -> AssessmentAttemptState:
    version = await db.get(AssessmentVersion, attempt.version_id)
    assert version is not None
    assessment = await db.get(Assessment, version.assessment_id)
    assert assessment is not None
    from app.organisations.profile import organisation_names

    organisation = (await organisation_names(db, {assessment.organisation_id})).get(
        assessment.organisation_id
    )
    done = attempt.status == "submitted"
    return AssessmentAttemptState(
        attempt_id=attempt.id,
        assessment_name=assessment.name,
        organisation_name=organisation or "",
        status=attempt.status,
        started_at=attempt.started_at,
        expires_at=attempt.expires_at,
        submitted_at=attempt.submitted_at,
        ended_by=attempt.ended_by,
        questions=[
            AttemptQuestion(
                question_id=q.id,
                position=q.position,
                skill_id=q.skill_id,
                format=q.format,
                prompt=q.prompt,
                options=list(q.options),
            )
            for q in await _questions(db, attempt.version_id)
        ],
        answers=dict(attempt.answers or {}),
        score=float(attempt.score) if done and attempt.score is not None else None,
        passed=attempt.passed if done else None,
    )


async def attempt_state(
    db: AsyncSession, attempt_id: int, learner_id: int
) -> AssessmentAttemptState:
    return await _state(db, await _own(db, attempt_id, learner_id))


async def save_answer(
    db: AsyncSession, attempt_id: int, learner_id: int, question_id: int, selected: list[int]
) -> AssessmentAttemptState:
    attempt = await _own(db, attempt_id, learner_id)
    if attempt.status != "in_progress":
        raise ConflictError("This assessment is already submitted")
    question = await db.get(AssessmentQuestion, question_id)
    if question is None or question.version_id != attempt.version_id:
        raise NotFoundError(f"Question {question_id} is not part of this assessment")
    chosen = sorted(set(selected))
    if any(i < 0 or i >= len(question.options) for i in chosen):
        raise ConflictError("Choose options by their index in this question")
    if question.format != "multiple_choice" and len(chosen) > 1:
        raise ConflictError("Choose one option for this question")
    answers = dict(attempt.answers or {})
    if chosen:
        answers[str(question_id)] = chosen
    else:
        answers.pop(str(question_id), None)
    attempt.answers = answers  # a new dict, so the JSON column is saved
    await db.flush()
    return await _state(db, attempt)


async def submit(db: AsyncSession, attempt_id: int, learner_id: int) -> AssessmentAttemptState:
    attempt = await _own(db, attempt_id, learner_id)
    if attempt.status == "in_progress":
        await _submit(db, attempt, "finished")
    return await _state(db, attempt)


async def submit_overdue(db: AsyncSession, version_ids: list[int]) -> int:
    """Submits these versions' attempts whose time ran out while nobody had them open."""
    if not version_ids:
        return 0
    rows = list(
        await db.scalars(
            select(AssessmentAttempt)
            .where(
                AssessmentAttempt.version_id.in_(version_ids),
                AssessmentAttempt.status == "in_progress",
                AssessmentAttempt.expires_at <= _now(),
            )
            .order_by(AssessmentAttempt.id)
            .with_for_update(skip_locked=True)
        )
    )
    for row in rows:
        await _submit(db, row, "time_up")
    return len(rows)
