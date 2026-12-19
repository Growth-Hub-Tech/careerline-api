"""Taking a test for real: the adaptive engine behind the API.

- One question at a time, never with its answer; the next one is chosen after each answer.
- Starting a skill that already has a test in progress resumes it (same question).
- The person's level before the test (the level reached last time in that skill, else the level
  they say they have, else the one from their profile's years of experience, else JUNIOR) sets
  the first question's level, the number of questions and the time
  (adaptive_engine.LEVEL_PLANS). It only decides where the test starts: the level awarded comes
  from the answers alone, so claiming a higher level cannot raise it.
- The server's clock decides (app/assessments/engine/clock.py, with its short grace). A test
  runs out at expires_at; one nobody has open is ended by the sweeper. With at least
  ADAPTIVE_MIN_ANSWERS_FOR_RESULT answers it is scored on what was answered (ended_by
  "time_up"), otherwise it ends EXPIRED with no result.
- The score shown is the share of all the test's questions answered right (unanswered ones
  count as wrong); the level comes from the engine's ability estimate.
- When a test ends, the result (on test_attempt, with the per-level and per-subskill stats and
  the level for /recommendations/levels) and a skill-history entry are written in the same
  database transaction as the last answer: either all of it is saved or none of it.
- There is no pass or fail. The claimed level is kept (declared_level_id) to compare with the
  result.
- An answer sent again with the same Idempotency-Key gets the first answer back.
- A test with a price (test_prices) takes its credits when it starts (only a new test,
  never a resumed one; 402 without enough credits). A test that ends before any answer
  (cancelled, or out of time) gives them back.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments import adaptive_engine as engine
from app.assessments import integrity, sharing
from app.assessments.attempt_repo import (
    attempt_key,
    get_level_id_by_name,
    get_options_for_question,
)
from app.assessments.engine import ENGINE_VERSION, clock, idempotency
from app.assessments.scoring_repo import (
    assign_learner_level,
)
from app.assessments.scoring_service import generate_recommendations
from app.billing import catalogue, credits
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    ExpiredError,
    ForbiddenError,
    NotFoundError,
)
from app.core.logging import get_logger
from app.learning import paths as learning_paths
from app.learning.planning import Weakness
from app.models.history import SkillHistory
from app.models.models import (
    AttemptQuestion,
    AttemptStatus,
    LevelName,
    ProficiencyLevel,
    Question,
    Skill,
    Subskill,
    TestAttempt,
)
from app.models.profiles import PersonProfile
from app.organisations.invitation_completion import complete_invitations
from app.question_bank import option_ids, question_quality, question_repo, versions
from app.question_bank.question_picking import pick_next
from app.question_bank.question_repo import readiness
from app.schemas.attempts import (
    AttemptResult,
    AttemptState,
    ServedOption,
    ServedQuestion,
    SubskillOutcome,
    SubskillRef,
)
from app.services.explanations import queue_explanations

logger = get_logger(__name__)

KIND = "test"  # attempt_requests.attempt_kind

# A test whose time ran out is still scored when at least this many questions were answered
ADAPTIVE_MIN_ANSWERS_FOR_RESULT = 8

STATUS_WORDS = {
    AttemptStatus.IN_PROGRESS: "in_progress",
    AttemptStatus.COMPLETED: "completed",
    AttemptStatus.EXPIRED: "expired",
    AttemptStatus.CANCELLED: "cancelled",
    AttemptStatus.PASSED: "completed",  # the retired fixed test
    AttemptStatus.FAILED: "completed",
}


class SkillNotReady(ConflictError):
    """Some level of the skill has too few ACTIVE questions to test it fairly."""

    code = "skill_not_ready"


class AttemptFinished(ConflictError):
    code = "attempt_finished"


class NotCurrentQuestion(ConflictError):
    code = "not_current_question"


@dataclass(frozen=True)
class PoolQuestion:
    question_id: int
    subskill_id: int
    level: str


@dataclass
class Served:
    row: AttemptQuestion
    subskill_id: int


def _now() -> datetime:
    return clock.now()


def _config(attempt: TestAttempt, start_level: str | None = None) -> engine.EngineConfig:
    return engine.EngineConfig(
        length=attempt.question_count or engine.DEFAULT_PLAN.questions,
        start_level=start_level or engine.ADAPTIVE_START_LEVEL,
    )


async def _served(db: AsyncSession, attempt_id: int) -> list[Served]:
    rows = await db.execute(
        select(AttemptQuestion, Question.subskill_id)
        .join(Question, Question.question_id == AttemptQuestion.question_id)
        .where(AttemptQuestion.attempt_id == attempt_id)
        .order_by(AttemptQuestion.position)
    )
    return [Served(row, subskill_id) for row, subskill_id in rows.all()]


def _answers(served: list[Served]) -> list[engine.Answer]:
    return [
        engine.Answer(
            s.row.question_id,
            s.row.level.value if s.row.level else "JUNIOR",
            s.subskill_id,
            bool(s.row.is_correct),
        )
        for s in served
        if s.row.answered_at is not None
    ]


async def _pool(db: AsyncSession, skill_id: int) -> list[PoolQuestion]:
    return [PoolQuestion(*row) for row in await question_repo.adaptive_pool(db, skill_id)]


async def _seen(
    db: AsyncSession, learner_id: int, skill_id: int, attempt_id: int
) -> dict[int, int]:
    """How often this person got each question in earlier tests of this skill."""
    rows = await db.execute(
        select(AttemptQuestion.question_id, func.count())
        .join(TestAttempt, TestAttempt.attempt_id == AttemptQuestion.attempt_id)
        .where(
            TestAttempt.learner_id == learner_id,
            TestAttempt.skill_id == skill_id,
            TestAttempt.attempt_id != attempt_id,
        )
        .group_by(AttemptQuestion.question_id)
    )
    return {qid: count for qid, count in rows.all()}


async def _serve_next(
    db: AsyncSession, attempt: TestAttempt, served: list[Served], level: str
) -> Served | None:
    pool = await _pool(db, attempt.skill_id)
    seen = await _seen(db, attempt.learner_id, attempt.skill_id, attempt.attempt_id)
    already = [PoolQuestion(s.row.question_id, s.subskill_id, "") for s in served]
    rng = random.Random(f"{attempt.attempt_id}-{len(served) + 1}")
    question = pick_next(pool, level, already, seen, rng, level_of=lambda q: q.level)
    if question is None:
        return None
    row = AttemptQuestion(
        attempt_id=attempt.attempt_id,
        question_id=question.question_id,
        position=len(served) + 1,
        level=LevelName(question.level),
        served_at=_now(),
        question_version_id=await versions.latest_id(db, question.question_id),
    )
    db.add(row)
    await db.flush()
    item = Served(row, question.subskill_id)
    served.append(item)
    return item


async def _question_payload(db: AsyncSession, attempt_id: int, item: Served) -> ServedQuestion:
    question = await db.get(Question, item.row.question_id)
    assert question is not None
    options = await get_options_for_question(db, question.question_id, attempt_id)
    return ServedQuestion(
        position=item.row.position,
        question_id=question.question_id,
        question_text=question.question_text,
        subskill_id=question.subskill_id,
        options=[ServedOption(**o) for o in options],
    )


async def _subskill_names(db: AsyncSession, ids: list[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = await db.execute(
        select(Subskill.subskill_id, Subskill.subskill_name).where(Subskill.subskill_id.in_(ids))
    )
    return dict(rows.tuples().all())


async def _result_payload(
    db: AsyncSession, attempt: TestAttempt, served: list[Served], recorded_at: datetime
) -> AttemptResult:
    scored = engine.score_attempt(_answers(served), _config(attempt))
    names = await _subskill_names(db, [s.subskill_id for s in scored.subskills])

    def ref(subskill_id: int) -> SubskillRef:
        return SubskillRef(subskill_id=subskill_id, subskill_name=names.get(subskill_id, ""))

    # The score, level and confidence saved when the test ended (the engine's settings could
    # change later); the subskill details are worked out again from the answers
    score = (
        scored.percent_right
        if attempt.overall_percentage is None
        else round(float(attempt.overall_percentage))
    )
    level = (
        scored.level
        if attempt.ability is None
        else engine.level_for_ability(float(attempt.ability), _config(attempt))
    )
    return AttemptResult(
        score=score,
        level=LevelName(level),
        confidence=scored.confidence if attempt.confidence is None else float(attempt.confidence),
        confidence_label=scored.confidence_label,
        answered=scored.answered,
        correct=scored.correct,
        strengths=[ref(s) for s in scored.strengths],
        weaknesses=[ref(s) for s in scored.weaknesses],
        subskills=[
            SubskillOutcome(
                subskill_id=s.subskill_id,
                subskill_name=names.get(s.subskill_id, ""),
                answered=s.answered,
                correct=s.correct,
                percentage_score=s.percentage_score,
                band=s.band,
            )
            for s in scored.subskills
        ],
        ended_by="time_up" if attempt.ended_by == "time_up" else "finished",
        completed_at=recorded_at,
    )


async def save_skill_history(db: AsyncSession, attempt: TestAttempt, scored: engine.Result) -> None:
    """One skill-history entry for a finished test (same transaction as the result), with its
    result number."""
    history = SkillHistory(
        learner_id=attempt.learner_id,
        skill_id=attempt.skill_id,
        attempt_id=attempt.attempt_id,
        level=LevelName(scored.level),
        score=scored.percent_right,
        confidence=scored.confidence,
        strengths=scored.strengths,
        weaknesses=scored.weaknesses,
    )
    db.add(history)
    await db.flush()
    await db.refresh(history, ["recorded_at"])
    await sharing.issue_skill_test(db, history)


async def _finish(
    db: AsyncSession, attempt: TestAttempt, served: list[Served], ended_by: str
) -> dict | None:
    """Score the test and save the result, the stats, the level and the history entry."""
    answers = _answers(served)
    if ended_by == "finished":
        # every question served was answered (fewer only when the skill's questions ran out):
        # the % is out of those; out of time, it stays out of the planned number
        attempt.question_count = len(answers)
    scored = engine.score_attempt(answers, _config(attempt))
    level_id = await get_level_id_by_name(db, scored.level)
    ended = clock.ended_at(attempt.expires_at)
    attempt.attempt_status = AttemptStatus.COMPLETED
    attempt.end_time = _now().replace(tzinfo=None)  # type: ignore[assignment]
    attempt.submitted_at = ended
    attempt.duration_seconds = clock.duration_seconds(attempt.start_time, ended)  # type: ignore[arg-type]
    attempt.engine_version = attempt.engine_version or ENGINE_VERSION
    attempt.evaluation_status = "scored"
    attempt.overall_percentage = scored.percent_right
    attempt.assigned_level_id = level_id
    attempt.ability = scored.ability
    attempt.confidence = scored.confidence
    attempt.ended_by = ended_by

    if level_id:
        await assign_learner_level(
            db, attempt.learner_id, attempt.skill_id, attempt.attempt_id, level_id
        )
    await save_skill_history(db, attempt, scored)
    # a test started from an invitation completes it
    await complete_invitations(db, attempt.attempt_id)
    # the AI explanations of the answers are written in the background
    await queue_explanations(db, attempt.attempt_id)
    logger.info(
        "attempt_finished",
        attempt_id=attempt.attempt_id,
        score=scored.percent_right,
        level=scored.level,
        ended_by=ended_by,
    )
    recommendations = await generate_recommendations(
        db,
        attempt.attempt_id,
        attempt.learner_id,
        subskills=scored.subskills,
        weak_subskill_ids=scored.weaknesses,
    )
    await learning_paths.after_test(
        db,
        learner_id=attempt.learner_id,
        skill_id=attempt.skill_id,
        attempt_id=attempt.attempt_id,
        level=LevelName(scored.level),
        score=scored.percent_right,
        weaknesses=[
            Weakness(r["subskill_id"], r["subskill_name"], float(r["percentage_score"]))
            for r in (recommendations or {}).get("recommendations", [])
        ],
    )
    return recommendations


def _is_expired(attempt: TestAttempt) -> bool:
    return clock.is_over(attempt.expires_at)


async def _expire(db: AsyncSession, attempt: TestAttempt, served: list[Served]) -> None:
    if len(_answers(served)) >= ADAPTIVE_MIN_ANSWERS_FOR_RESULT:
        await _finish(db, attempt, served, "time_up")
    else:
        attempt.attempt_status = AttemptStatus.EXPIRED
        attempt.end_time = _now().replace(tzinfo=None)  # type: ignore[assignment]
        logger.info("attempt_expired", attempt_id=attempt.attempt_id)
        if not _answers(served):
            await credits.refund_test(db, attempt.learner_id, attempt.attempt_id)
    await db.flush()


async def cancel(db: AsyncSession, attempt: TestAttempt) -> None:
    """Cancel a test in progress; one with no answer yet gives its credits back."""
    attempt.attempt_status = AttemptStatus.CANCELLED
    attempt.end_time = _now().replace(tzinfo=None)  # type: ignore[assignment]
    if not _answers(await _served(db, attempt.attempt_id)):
        await credits.refund_test(db, attempt.learner_id, attempt.attempt_id)
    await db.flush()


def is_expired(attempt: TestAttempt) -> bool:
    return _is_expired(attempt)


async def expire(db: AsyncSession, attempt: TestAttempt) -> None:
    """End a test whose time ran out (scored if enough answers), e.g. when it is reviewed."""
    await _expire(db, attempt, await _served(db, attempt.attempt_id))


async def _state(
    db: AsyncSession,
    attempt: TestAttempt,
    served: list[Served],
    *,
    resumed: bool = False,
    recommendations: dict | None = None,
) -> AttemptState:
    question = None
    result = None
    if attempt.attempt_status == AttemptStatus.IN_PROGRESS:
        current = next((s for s in served if s.row.answered_at is None), None)
        if current is not None:
            question = await _question_payload(db, attempt.attempt_id, current)
    elif attempt.attempt_status == AttemptStatus.COMPLETED and attempt.test_format == "adaptive":
        history = await db.scalar(
            select(SkillHistory).where(SkillHistory.attempt_id == attempt.attempt_id)
        )
        recorded = history.recorded_at if history else _now()
        result = await _result_payload(db, attempt, served, recorded or _now())
    return AttemptState(
        attempt_id=attempt.attempt_id,
        skill_id=attempt.skill_id,
        status=STATUS_WORDS[attempt.attempt_status],
        resumed=resumed,
        total_questions=attempt.question_count or len(served),
        answered=len(_answers(served)),
        expires_at=attempt.expires_at,
        question=question,
        result=result,
        recommendations=recommendations,
        server_now=clock.now(),
        monitoring=integrity.policy_of(attempt),
    )


async def _latest_level(db: AsyncSession, learner_id: int, skill_id: int) -> str | None:
    level = await db.scalar(
        select(SkillHistory.level)
        .where(SkillHistory.learner_id == learner_id, SkillHistory.skill_id == skill_id)
        .order_by(SkillHistory.recorded_at.desc(), SkillHistory.id.desc())
        .limit(1)
    )
    return level.value if level else None


# Years of experience -> the level a first test starts at (the upper end of each range)
YEARS_TO_LEVEL = ((1, "BEGINNER"), (3, "JUNIOR"), (6, "MID"))


def level_from_years(years: int | None) -> str | None:
    """0-1 years BEGINNER, 2-3 JUNIOR, 4-6 MID, 7+ ADVANCED; None when not given."""
    if years is None:
        return None
    for most, level in YEARS_TO_LEVEL:
        if years <= most:
            return level
    return "ADVANCED"


def _level_name(level: str | None) -> str | None:
    """A level named in any case, as its LevelName value (None for no name or an unknown one)."""
    name = (level or "").strip().upper()
    return name if name in {lvl.value for lvl in LevelName} else None


async def _starting_level(
    db: AsyncSession, learner_id: int, skill_id: int, claimed_level: str | None = None
) -> str:
    """The level reached last time in the skill, else the claimed level, else from the
    profile's years, else JUNIOR."""
    latest = await _latest_level(db, learner_id, skill_id)
    if latest:
        return latest
    claimed = _level_name(claimed_level)
    if claimed in engine.LEVEL_PLANS:
        return claimed
    years = await db.scalar(
        select(PersonProfile.years_experience).where(PersonProfile.learner_id == learner_id)
    )
    return level_from_years(years) or engine.ADAPTIVE_START_LEVEL


async def _level_id(db: AsyncSession, level: str | None) -> int | None:
    """The id of a level named in any case (None for no name or an unknown one)."""
    name = _level_name(level)
    if name is None:
        return None
    return await db.scalar(
        select(ProficiencyLevel.level_id).where(ProficiencyLevel.level_name == LevelName(name))
    )


async def start_or_resume(
    db: AsyncSession,
    learner_id: int,
    skill_id: int,
    *,
    charge: bool = False,
    claimed_level: str | None = None,
    monitoring_consent: str | None = None,
) -> AttemptState:
    """charge: take the test's price in credits when a new test starts (the API does; the demo
    data loader does not). claimed_level: the level the person says they have; kept to compare
    with the result, and where a first test in the skill starts (never used to score).
    monitoring_consent: the version of the monitoring notice the person agreed to (none: the
    attempt is not monitored)."""
    if await db.get(Skill, skill_id) is None:
        raise NotFoundError(f"Skill {skill_id} not found")
    # One start at a time per person and skill (two taps on "Start" give one test)
    await db.execute(
        text("SELECT pg_advisory_xact_lock(:learner, :skill)"),
        {"learner": learner_id, "skill": skill_id},
    )
    in_progress = await db.scalar(
        select(TestAttempt)
        .where(
            TestAttempt.learner_id == learner_id,
            TestAttempt.skill_id == skill_id,
            TestAttempt.attempt_status == AttemptStatus.IN_PROGRESS,
            TestAttempt.test_format == "adaptive",
        )
        .order_by(TestAttempt.attempt_id.desc())
        .limit(1)
        .with_for_update()
    )
    if in_progress is not None:
        served = await _served(db, in_progress.attempt_id)
        if not _is_expired(in_progress):
            integrity.consent_individual(in_progress, monitoring_consent)
            return await _state(db, in_progress, served, resumed=True)
        await _expire(db, in_progress, served)

    ready, short_by = await readiness(db, skill_id)
    if not ready:
        raise SkillNotReady(
            f"Skill {skill_id} cannot be tested yet: some levels have too few reviewed questions",
            details={
                "minimum_per_level": question_quality.MIN_ACTIVE_QUESTIONS_PER_LEVEL,
                "short_by": short_by,
            },
        )

    start_level = await _starting_level(db, learner_id, skill_id, claimed_level)
    plan = engine.LEVEL_PLANS[start_level]
    started = _now()
    attempt = TestAttempt(
        learner_id=learner_id,
        skill_id=skill_id,
        test_format="adaptive",
        question_count=plan.questions,
        start_time=started.replace(tzinfo=None),
        expires_at=started + timedelta(seconds=plan.seconds),
        attempt_status=AttemptStatus.IN_PROGRESS,
        declared_level_id=await _level_id(db, claimed_level),
        engine_version=ENGINE_VERSION,
    )
    integrity.consent_individual(attempt, monitoring_consent)
    db.add(attempt)
    await db.flush()
    if charge:
        price = await catalogue.test_price(db, skill_id)
        await credits.charge_for_test(db, learner_id, attempt.attempt_id, price)
    first: list[Served] = []
    await _serve_next(db, attempt, first, start_level)
    logger.info(
        "attempt_started",
        attempt_id=attempt.attempt_id,
        skill_id=skill_id,
        start_level=start_level,
        question_count=plan.questions,
    )
    return await _state(db, attempt, first)


async def _owned_attempt(db: AsyncSession, attempt_id: int, learner_id: int) -> TestAttempt:
    attempt = await db.scalar(
        select(TestAttempt).where(TestAttempt.attempt_id == attempt_id).with_for_update()
    )
    if attempt is None:
        raise NotFoundError(f"Attempt {attempt_id} not found")
    if attempt.learner_id != learner_id:
        raise ForbiddenError(f"Attempt {attempt_id} does not belong to you")
    return attempt


async def current_state(db: AsyncSession, attempt_id: int, learner_id: int) -> AttemptState:
    attempt = await _owned_attempt(db, attempt_id, learner_id)
    served = await _served(db, attempt_id)
    if attempt.attempt_status == AttemptStatus.IN_PROGRESS and _is_expired(attempt):
        await _expire(db, attempt, served)
    return await _state(db, attempt, served)


async def answer_question(
    db: AsyncSession,
    attempt_id: int,
    learner_id: int,
    question_id: int,
    option_id: int,
    key: str | None = None,
) -> AttemptState:
    key = idempotency.check_key(key)
    attempt = await _owned_attempt(db, attempt_id, learner_id)
    body = {"question_id": question_id, "option_id": option_id}
    kept = await idempotency.replay(db, KIND, attempt_id, key, "answer", body)
    if kept is not None:
        state = AttemptState.model_validate(kept)
        state.server_now = clock.now()
        return state
    served = await _served(db, attempt_id)
    if attempt.attempt_status == AttemptStatus.IN_PROGRESS and _is_expired(attempt):
        await _expire(db, attempt, served)
        status = STATUS_WORDS[attempt.attempt_status]
        await db.commit()  # keep the ending even though this answer is refused
        raise ExpiredError(f"The time for attempt {attempt_id} ran out", details={"status": status})
    if attempt.attempt_status != AttemptStatus.IN_PROGRESS or attempt.test_format != "adaptive":
        raise AttemptFinished(
            f"Attempt {attempt_id} is {STATUS_WORDS[attempt.attempt_status]}; start a new test"
        )
    current = next((s for s in served if s.row.answered_at is None), None)
    if current is None or current.row.question_id != question_id:
        raise NotCurrentQuestion(
            f"Question {question_id} is not the question to answer now in attempt {attempt_id}"
        )
    option = await option_ids.resolve(db, attempt_key(attempt_id), question_id, option_id)
    if option is None:
        raise BadRequestError(f"Option {option_id} does not belong to question {question_id}")

    current.row.selected_option_id = option.option_id
    current.row.is_correct = bool(option.is_correct)
    current.row.answered_at = _now()

    await db.flush()

    answers = _answers(served)
    config = _config(attempt)
    recommendations = None
    if engine.is_finished(answers, config):
        recommendations = await _finish(db, attempt, served, "finished")
    elif await _serve_next(db, attempt, served, engine.next_level(answers, config)) is None:
        recommendations = await _finish(db, attempt, served, "finished")  # the pool ran out
    state = await _state(db, attempt, served, recommendations=recommendations)
    await idempotency.remember(db, KIND, attempt_id, key, "answer", body, state)
    return state


async def attempt_result(db: AsyncSession, attempt: TestAttempt) -> AttemptResult | None:
    """The result of a finished adaptive test (None for anything else)."""
    if attempt.attempt_status != AttemptStatus.COMPLETED or attempt.test_format != "adaptive":
        return None
    state = await _state(db, attempt, await _served(db, attempt.attempt_id))
    return state.result
