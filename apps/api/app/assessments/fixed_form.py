"""Taking an organisation assessment: one attempt per invitation, over one fixed version.

The fixed-form mode of the shared engine (app/assessments/engine/). The candidate gets every
question at once (never the answer key, rubric or explanation), saves answers as they go and
submits. The server's clock decides when time is up (with the engine's short grace); then the
attempt is submitted with the answers saved so far (ended_by time_up), by whoever reads it next
or by the sweeper. Saves and submits may carry an Idempotency-Key, so a retry is never applied
twice.

Scoring goes through app/question_bank/scoring.py. Choice formats count as right only when
exactly the correct options were chosen; a short answer that matches an accepted answer scores
at once. Written answers (and short answers that match none) are graded after the submit by the
evaluate_assessment_attempt job: the attempt is `pending_evaluation`, without a score, until
then. The AI only says which rubric criteria an answer meets; the points come from the rubric.
When the AI cannot grade an answer (its output is rejected, or it stays unavailable) the attempt
is `failed`: it keeps no score rather than a made-up one. Unanswered questions count as wrong.
"""

import time
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.context import AIContext
from app.ai.errors import AIBudgetExceededError, AIOutputRejectedError, AIUnavailableError
from app.assessments import integrity, sharing
from app.assessments.builder import settings_of
from app.assessments.engine import ENGINE_VERSION, clock, idempotency
from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.jobs.queue import enqueue
from app.jobs.registry import job
from app.models.assessments import (
    Assessment,
    AssessmentAttempt,
    AssessmentAttemptAnswer,
    AssessmentQuestion,
    AssessmentVersion,
)
from app.question_bank import formats, scoring
from app.question_bank.formats import ChoiceResponse
from app.schemas.integrity import AccommodationOverrides
from app.schemas.org_assessments import (
    CHOICE_FORMATS,
    AssessmentAttemptState,
    AssessmentPreview,
    AttemptQuestion,
)

logger = get_logger(__name__)

KIND = "org"  # attempt_requests.attempt_kind
EVALUATION_JOB = "evaluate_assessment_attempt"
EVALUATION_TRIES = 6  # runs of the job that made no progress before an answer counts as failed
EVALUATION_BUDGET_SECONDS = 200  # under the job runner's handler timeout


class NotAvailableError(ConflictError):
    code = "not_available"


class VersionNotPublishedError(ConflictError):
    code = "version_not_published"


class InvalidAnswerError(ConflictError):
    """409, as a wrong option count always was."""

    code = "invalid_answer"


@dataclass(frozen=True)
class Outcome:
    """One question's result: the share of its points, whether it counts as right, and
    whether it is still with the AI (pending) or could not be graded (failed)."""

    share: float
    correct: bool
    pending: bool = False
    failed: bool = False


WRONG = Outcome(0.0, False)


async def _questions(db: AsyncSession, version_id: int) -> list[AssessmentQuestion]:
    return list(
        await db.scalars(
            select(AssessmentQuestion)
            .where(AssessmentQuestion.version_id == version_id)
            .order_by(AssessmentQuestion.position)
        )
    )


async def _answer_rows(db: AsyncSession, attempt_id: int) -> dict[int, AssessmentAttemptAnswer]:
    rows = await db.scalars(
        select(AssessmentAttemptAnswer).where(AssessmentAttemptAnswer.attempt_id == attempt_id)
    )
    return {r.assessment_question_id: r for r in rows}


async def start_for_invitation(
    db: AsyncSession,
    version_id: int,
    learner_id: int,
    invitation_id: int,
    *,
    monitoring_consent: str | None = None,
    overrides: AccommodationOverrides | None = None,
    claimed_levels: dict[int, str] | None = None,
) -> AssessmentAttempt:
    """The invitation's attempt: started now, or the one already started (never a second).

    A version that was never published is refused. A retired one is not: publishing a newer
    version retires the old, and invitations already sent keep their own version.
    monitoring_consent: the monitoring consent's version (the version's policy applies, with a
    granted accommodation's overrides; extra minutes lengthen the time limit)."""
    existing = await db.scalar(
        select(AssessmentAttempt).where(AssessmentAttempt.invitation_id == invitation_id)
    )
    if existing is not None:
        return existing
    version = await db.get(AssessmentVersion, version_id)
    if version is None:
        raise NotFoundError("This assessment no longer exists")
    if version.status not in ("published", "retired"):
        raise VersionNotPublishedError("This assessment version is not published")
    settings = settings_of(version)
    now = clock.now()
    if settings.available_from and now < settings.available_from:
        raise NotAvailableError(
            f"This assessment opens on {settings.available_from:%d %b %Y %H:%M} UTC"
        )
    if settings.available_until and now >= settings.available_until:
        raise NotAvailableError("This assessment has closed")
    extra = overrides.extra_minutes if overrides else 0
    expires = now + timedelta(minutes=settings.time_limit_minutes + extra)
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
        engine_version=ENGINE_VERSION,
        claimed_levels={
            str(skill): level
            for skill, level in (claimed_levels or {}).items()
            if skill in settings.skill_ids
        }
        or None,
    )
    integrity.consent_at_start(
        row, integrity.effective_policy(settings.monitoring, overrides), monitoring_consent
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
    """A choice question: exactly its correct options were chosen."""
    return bool(chosen) and sorted(chosen or []) == sorted(question.correct)


def _gradable(q: AssessmentQuestion) -> scoring.Gradable:
    """A question of the version, for scoring: its options are named by their index."""
    return scoring.Gradable(
        format=q.format,
        prompt=q.prompt,
        correct_option_ids=frozenset(q.correct),
        option_ids=frozenset(range(len(q.options))),
        answer_key=q.answer_key,
        rubric=q.rubric,
        response_schema=q.response_schema,
    )


def _response_of(
    q: AssessmentQuestion, answers: dict[str, list[int]], row: AssessmentAttemptAnswer | None
) -> BaseModel | None:
    """The candidate's answer to q, or None when unanswered. Choice answers come from the
    attempt's answers JSON (which the previous release also writes)."""
    if q.format in CHOICE_FORMATS:
        chosen = answers.get(str(q.id))
        return ChoiceResponse(option_ids=list(chosen)) if chosen else None
    if row is None:
        return None
    return formats.parse_response(q.format, row.response)


def _stored_outcome(row: AssessmentAttemptAnswer) -> Outcome:
    evaluation = row.evaluation or {}
    if evaluation.get("status") == "failed":
        return Outcome(0.0, False, failed=True)
    return Outcome(float(row.score or 0), bool(evaluation.get("correct")))


def outcomes(
    questions: list[AssessmentQuestion],
    answers: dict[str, list[int]],
    rows: dict[int, AssessmentAttemptAnswer],
) -> dict[int, Outcome]:
    """Every question's outcome: scored now where no AI is needed, else as the evaluation job
    left it (pending until it has)."""
    result: dict[int, Outcome] = {}
    for q in questions:
        row = rows.get(q.id)
        if row is not None and row.evaluated_at is not None and q.format not in CHOICE_FORMATS:
            result[q.id] = _stored_outcome(row)
            continue
        response = _response_of(q, answers, row)
        if response is None:
            result[q.id] = WRONG
            continue
        evaluation = scoring.evaluate(_gradable(q), response)
        result[q.id] = (
            Outcome(0.0, False, pending=True)
            if evaluation.pending
            else Outcome(evaluation.score, bool(evaluation.correct))
        )
    return result


async def answer_outcomes(
    db: AsyncSession, attempt: AssessmentAttempt, questions: list[AssessmentQuestion]
) -> tuple[dict[int, Outcome], dict[int, AssessmentAttemptAnswer]]:
    """For results: every question's outcome and the stored answers."""
    rows = await _answer_rows(db, attempt.id)
    return outcomes(questions, attempt.answers or {}, rows), rows


def _pct(share: float, total: int) -> float:
    return round(100 * share / total, 2) if total else 0.0


def score(
    questions: list[AssessmentQuestion], results: dict[int, Outcome], skill_ids: list[int]
) -> tuple[float, list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """(overall %, per-skill scores in the version's skill order, per-difficulty scores).
    Percentages add up the share of each question's points (partial rubric credit counts);
    `correct` counts the questions that count as right."""
    by_skill: dict[int, list[float]] = {i: [0, 0, 0] for i in skill_ids}
    by_difficulty: dict[str, list[float]] = {}
    earned = 0.0
    for q in questions:
        outcome = results.get(q.id, WRONG)
        earned += outcome.share
        for tally in (
            by_skill.setdefault(q.skill_id, [0, 0, 0]),
            by_difficulty.setdefault(q.difficulty, [0, 0, 0]),
        ):
            tally[0] += outcome.correct
            tally[1] += 1
            tally[2] += outcome.share
    skills = [
        {"skill_id": i, "correct": int(c), "total": int(t), "percentage": _pct(s, int(t))}
        for i, (c, t, s) in by_skill.items()
    ]
    difficulties = {
        k: {"correct": int(c), "total": int(t), "percentage": _pct(s, int(t))}
        for k, (c, t, s) in by_difficulty.items()
    }
    return _pct(earned, len(questions)), skills, difficulties


def _finalise(
    attempt: AssessmentAttempt,
    version: AssessmentVersion,
    questions: list[AssessmentQuestion],
    results: dict[int, Outcome],
) -> None:
    """Sets the score once nothing is pending; a failed answer leaves the attempt unscored."""
    if any(o.pending for o in results.values()):
        attempt.evaluation_status = "pending_evaluation"
        return
    if any(o.failed for o in results.values()):
        attempt.evaluation_status = "failed"
        attempt.score = attempt.passed = attempt.skill_scores = attempt.difficulty_scores = None
        return
    settings = settings_of(version)
    overall, skills, difficulties = score(questions, results, settings.skill_ids)
    attempt.score = overall
    attempt.passed = overall >= settings.passing_score
    attempt.skill_scores = skills
    attempt.difficulty_scores = difficulties
    attempt.evaluation_status = "scored"


async def _submit(
    db: AsyncSession, attempt: AssessmentAttempt, ended_by: str, key: str | None = None
) -> None:
    from app.organisations.invitation_completion import complete_assessment_invitation

    version = await db.get(AssessmentVersion, attempt.version_id)
    assert version is not None
    questions = await _questions(db, version.id)
    rows = await _answer_rows(db, attempt.id)
    results = outcomes(questions, attempt.answers or {}, rows)
    ended = clock.ended_at(attempt.expires_at)
    attempt.status = "submitted"
    attempt.submitted_at = ended
    attempt.ended_by = ended_by
    attempt.duration_seconds = clock.duration_seconds(attempt.started_at, ended)
    attempt.engine_version = attempt.engine_version or ENGINE_VERSION
    if key is not None:
        # scoped to the attempt: the same key on two attempts must not collide
        attempt.submission_key = idempotency.digest("submit", [attempt.id, key])
    for q in questions:
        row, outcome = rows.get(q.id), results[q.id]
        if row is not None and not outcome.pending:
            row.score = outcome.share
            row.evaluation = {"method": "auto", "correct": outcome.correct}
            row.evaluated_at = clock.now()
    _finalise(attempt, version, questions, results)
    await db.flush()
    await after_scoring(db, attempt)
    if attempt.evaluation_status == "pending_evaluation":
        await enqueue(db, EVALUATION_JOB, {"attempt_id": attempt.id}, dedupe_key=_job_key(attempt))
    if attempt.invitation_id is not None:
        await complete_assessment_invitation(db, attempt.invitation_id)
    logger.info(
        "assessment_attempt_submitted",
        attempt_id=attempt.id,
        ended_by=ended_by,
        evaluation_status=attempt.evaluation_status,
    )


REPORT_JOB = "candidate_report"


async def after_scoring(db: AsyncSession, attempt: AssessmentAttempt) -> None:
    """A scored attempt gets its result number now and its candidate report written once,
    in the background."""
    if attempt.evaluation_status == "scored":
        await sharing.issue_org(db, attempt)
        await enqueue(
            db, REPORT_JOB, {"attempt_id": attempt.id}, dedupe_key=f"{REPORT_JOB}:{attempt.id}"
        )


def _job_key(attempt: AssessmentAttempt, tries: int = 0, left: int | None = None) -> str:
    return f"{EVALUATION_JOB}:{attempt.id}:{tries}:{'' if left is None else left}"


async def submit_locked(db: AsyncSession, row: AssessmentAttempt, ended_by: str) -> None:
    """For the sweeper, which already holds the row's lock."""
    if row.status == "in_progress":
        await _submit(db, row, ended_by)


async def _own(db: AsyncSession, attempt_id: int, learner_id: int) -> AssessmentAttempt:
    """The learner's attempt, locked for this transaction; submitted first if its time ran out."""
    row = await db.scalar(
        select(AssessmentAttempt).where(AssessmentAttempt.id == attempt_id).with_for_update()
    )
    if row is None or row.learner_id != learner_id:
        raise NotFoundError(f"Assessment attempt {attempt_id} not found")
    if row.status == "in_progress" and clock.is_over(row.expires_at):
        await _submit(db, row, "time_up")
    return row


def _view(q: AssessmentQuestion) -> AttemptQuestion:
    public = formats.public_view(q.format, q.prompt, [], q.response_schema)
    return AttemptQuestion(
        question_id=q.id,
        position=q.position,
        skill_id=q.skill_id,
        format=q.format,
        prompt=q.prompt,
        options=list(q.options),
        choose=public.get("choose"),
        fields=public.get("fields"),
        language=public.get("language"),
        max_length=public.get("max_length"),
    )


async def _state(db: AsyncSession, attempt: AssessmentAttempt) -> AssessmentAttemptState:
    version = await db.get(AssessmentVersion, attempt.version_id)
    assert version is not None
    assessment = await db.get(Assessment, version.assessment_id)
    assert assessment is not None
    from app.organisations.profile import organisation_names

    organisation = (await organisation_names(db, {assessment.organisation_id})).get(
        assessment.organisation_id
    )
    questions = await _questions(db, attempt.version_id)
    written = {q.id for q in questions if q.format not in CHOICE_FORMATS}
    rows = await _answer_rows(db, attempt.id)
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
        questions=[_view(q) for q in questions],
        answers=dict(attempt.answers or {}),
        responses={str(i): dict(r.response) for i, r in rows.items() if i in written},
        score=float(attempt.score) if done and attempt.score is not None else None,
        passed=attempt.passed if done else None,
        evaluation_status=attempt.evaluation_status if done else None,
        server_now=clock.now(),
        monitoring=integrity.policy_of(attempt),
    )


def _replayed(kept: dict[str, Any]) -> AssessmentAttemptState:
    state = AssessmentAttemptState.model_validate(kept)
    state.server_now = clock.now()
    return state


async def attempt_state(
    db: AsyncSession, attempt_id: int, learner_id: int
) -> AssessmentAttemptState:
    return await _state(db, await _own(db, attempt_id, learner_id))


def _blank(response: dict[str, Any] | None) -> bool:
    if not response:
        return True
    values = response.get("fields", response) if isinstance(response, dict) else response
    if isinstance(values, dict):
        return all(not str(v).strip() for v in values.values())
    return False


def _checked(
    q: AssessmentQuestion, selected: list[int], response: dict[str, Any] | None
) -> dict[str, Any] | None:
    """The answer to store ({"selected"} or the written response), or None to clear it."""
    if q.format in CHOICE_FORMATS:
        if response is not None:
            raise InvalidAnswerError("Answer this question by choosing options")
        chosen = sorted(set(selected))
        if any(i < 0 or i >= len(q.options) for i in chosen):
            raise InvalidAnswerError("Choose options by their index in this question")
        if q.format != "multiple_choice" and len(chosen) > 1:
            raise InvalidAnswerError("Choose one option for this question")
        return {"selected": chosen} if chosen else None
    if selected:
        raise InvalidAnswerError("This question takes a written answer, not options")
    if _blank(response):
        return None
    try:
        parsed = formats.parse_response(q.format, response)
    except ValueError as exc:
        raise InvalidAnswerError(f"This answer does not fit the question: {exc}") from exc
    if q.format == "structured":
        names = {f["name"] for f in (q.response_schema or {}).get("fields") or []}
        unknown = set(parsed.model_dump()["fields"]) - names
        if unknown:
            raise InvalidAnswerError(f"This question has no field {sorted(unknown)[0]!r}")
    return parsed.model_dump()


async def save_answer(
    db: AsyncSession,
    attempt_id: int,
    learner_id: int,
    question_id: int,
    selected: list[int],
    response: dict[str, Any] | None = None,
    key: str | None = None,
) -> AssessmentAttemptState:
    key = idempotency.check_key(key)
    attempt = await _own(db, attempt_id, learner_id)
    body = {"question_id": question_id, "selected": selected, "response": response}
    kept = await idempotency.replay(db, KIND, attempt.id, key, "answer", body)
    if kept is not None:
        return _replayed(kept)
    if attempt.status != "in_progress":
        raise ConflictError("This assessment is already submitted")
    question = await db.get(AssessmentQuestion, question_id)
    if question is None or question.version_id != attempt.version_id:
        raise NotFoundError(f"Question {question_id} is not part of this assessment")
    stored = _checked(question, selected, response)
    if question.format in CHOICE_FORMATS:
        answers = dict(attempt.answers or {})
        if stored:
            answers[str(question_id)] = stored["selected"]
        else:
            answers.pop(str(question_id), None)
        attempt.answers = answers  # a new dict, so the JSON column is saved
    if stored is None:
        await db.execute(
            delete(AssessmentAttemptAnswer).where(
                AssessmentAttemptAnswer.attempt_id == attempt.id,
                AssessmentAttemptAnswer.assessment_question_id == question_id,
            )
        )
    else:
        now = clock.now()
        statement = insert(AssessmentAttemptAnswer).values(
            attempt_id=attempt.id,
            assessment_question_id=question_id,
            question_version_id=question.question_version_id,
            response=stored,
            revision=1,
            saved_at=now,
        )
        await db.execute(
            statement.on_conflict_do_update(
                constraint="uq_attempt_answers_question",
                set_={
                    "response": statement.excluded.response,
                    "revision": AssessmentAttemptAnswer.revision + 1,
                    "saved_at": now,
                },
            )
        )
    await db.flush()
    state = await _state(db, attempt)
    await idempotency.remember(db, KIND, attempt.id, key, "answer", body, state)
    return state


async def submit(
    db: AsyncSession, attempt_id: int, learner_id: int, key: str | None = None
) -> AssessmentAttemptState:
    """Submits once: a second submit, at the same time or later, gets the same result."""
    key = idempotency.check_key(key)
    attempt = await _own(db, attempt_id, learner_id)
    kept = await idempotency.replay(db, KIND, attempt.id, key, "submit", {})
    if kept is not None:
        return _replayed(kept)
    if attempt.status == "in_progress":
        await _submit(db, attempt, "finished", key)
    state = await _state(db, attempt)
    await idempotency.remember(db, KIND, attempt.id, key, "submit", {}, state)
    return state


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
                AssessmentAttempt.expires_at < clock.now() - clock.GRACE,
            )
            .order_by(AssessmentAttempt.id)
            .with_for_update(skip_locked=True)
        )
    )
    for row in rows:
        await _submit(db, row, "time_up")
    return len(rows)


async def preview(db: AsyncSession, version: AssessmentVersion) -> AssessmentPreview:
    """The version as a candidate will see it (the caller checked the organisation)."""
    assessment = await db.get(Assessment, version.assessment_id)
    assert assessment is not None
    settings = settings_of(version)
    return AssessmentPreview(
        assessment_name=assessment.name,
        version_id=version.id,
        version_no=version.version_no,
        time_limit_minutes=settings.time_limit_minutes,
        questions=[_view(q) for q in await _questions(db, version.id)],
    )


# ---------- grading written answers after the submit ----------


def _evaluation_of(evaluation: scoring.Evaluation) -> dict[str, Any]:
    return {
        "method": evaluation.method,
        "correct": evaluation.correct,
        "feedback": evaluation.feedback,
        "criteria": evaluation.criteria,
    }


@job(EVALUATION_JOB)
async def evaluate_attempt(session: AsyncSession, payload: dict[str, Any]) -> None:
    """Grades a submitted attempt's pending answers with the AI, then scores the attempt.

    The AI calls run without the attempt's lock (the candidate can still read their attempt);
    the results are written under it, only to answers nobody graded meanwhile. Every answer
    graded is kept even when a later one cannot be: the job then queues its next run (later,
    under a new dedupe key) instead of failing, so nothing is graded twice. An answer whose AI
    output is rejected fails at once; one the AI stays unavailable for fails after
    EVALUATION_TRIES runs without progress."""
    tries = int(payload.get("tries", 0))
    attempt_id = int(payload["attempt_id"])
    attempt = await session.get(AssessmentAttempt, attempt_id)
    if attempt is None or attempt.evaluation_status != "pending_evaluation":
        return
    version = await session.get(AssessmentVersion, attempt.version_id)
    assert version is not None
    assessment = await session.get(Assessment, version.assessment_id)
    assert assessment is not None
    questions = await _questions(session, version.id)
    rows = await _answer_rows(session, attempt.id)
    pending = [
        q for q in questions if outcomes(questions, attempt.answers or {}, rows)[q.id].pending
    ]
    ctx = AIContext(
        feature="answer_evaluation",
        organisation_id=assessment.organisation_id,
        assessment_id=assessment.id,
        attempt_id=attempt.id,
        learner_id=attempt.learner_id,
    )
    deadline = time.monotonic() + EVALUATION_BUDGET_SECONDS
    graded: dict[int, tuple[float | None, dict[str, Any]]] = {}
    unavailable = False
    for q in pending:
        if time.monotonic() >= deadline - 30:
            break
        response = formats.parse_response(q.format, rows[q.id].response)
        try:
            evaluation = await scoring.evaluate_with_ai(
                _gradable(q), response, ctx, deadline=deadline
            )
        except (AIUnavailableError, AIBudgetExceededError) as exc:
            if tries + 1 < EVALUATION_TRIES:
                unavailable = True
                logger.warning("answer_evaluation_deferred", attempt_id=attempt_id, error=exc.code)
                break
            graded[q.id] = (None, {"status": "failed", "error": exc.code})
        except (AIOutputRejectedError, ValueError) as exc:
            graded[q.id] = (None, {"status": "failed", "error": getattr(exc, "code", "invalid")})
        else:
            graded[q.id] = (evaluation.score, _evaluation_of(evaluation))

    attempt = await session.scalar(
        select(AssessmentAttempt)
        .where(AssessmentAttempt.id == attempt_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if attempt is None or attempt.evaluation_status != "pending_evaluation":
        return
    rows = {
        r.assessment_question_id: r
        for r in await session.scalars(
            select(AssessmentAttemptAnswer)
            .where(AssessmentAttemptAnswer.attempt_id == attempt_id)
            .execution_options(populate_existing=True)
        )
    }
    now = clock.now()
    for question_id, (share, evaluation_json) in graded.items():
        row = rows.get(question_id)
        if row is not None and row.evaluated_at is None:
            row.score, row.evaluation, row.evaluated_at = share, evaluation_json, now
    results = outcomes(questions, attempt.answers or {}, rows)
    _finalise(attempt, version, questions, results)
    await after_scoring(session, attempt)
    if attempt.evaluation_status == "pending_evaluation":
        left = sum(o.pending for o in results.values())
        next_tries = tries + 1 if unavailable and not graded else 0
        await enqueue(
            session,
            EVALUATION_JOB,
            {"attempt_id": attempt_id, "tries": next_tries},
            dedupe_key=_job_key(attempt, next_tries, left),
            run_after=now + timedelta(minutes=2**next_tries) if unavailable else None,
        )
    await session.flush()
    logger.info(
        "assessment_attempt_evaluated",
        attempt_id=attempt_id,
        graded=len(graded),
        evaluation_status=attempt.evaluation_status,
    )
