"""Choosing questions from the bank for an assessment.

The pool for a skill is every ACTIVE question of that skill that is platform-wide or belongs to
the organisation asking. For each (format, difficulty) cell, a pool with at least
POOL_FACTOR times the questions needed is drawn from at random, preferring the questions served
least (question_stats.exposures); a thinner pool is left alone and the generator writes that
cell instead, so the same few questions are not handed to everyone.

The organisation builder's difficulties map onto the bank's levels: easy = BEGINNER or JUNIOR,
medium = MID, hard = ADVANCED.
"""

import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import LevelName, Option, Question, QuestionStatus, Subskill
from app.models.question_bank import QuestionStats, QuestionVersion
from app.question_bank import versions

POOL_FACTOR = 3
DIFFICULTY_LEVELS: dict[str, tuple[str, ...]] = {
    "easy": ("BEGINNER", "JUNIOR"),
    "medium": ("MID",),
    "hard": ("ADVANCED",),
}
LEVEL_DIFFICULTY = {level: d for d, levels in DIFFICULTY_LEVELS.items() for level in levels}


@dataclass(frozen=True)
class Picked:
    question_id: int
    question_version_id: int | None
    format: str
    difficulty: str  # easy | medium | hard
    prompt: str
    options: list[str]  # shuffled for this assessment
    correct: list[int]  # indexes into options
    explanation: str | None
    source: str
    answer_key: dict | None = None
    rubric: dict | None = None
    response_schema: dict | None = None


async def _pool(
    db: AsyncSession, skill_id: int, fmt: str, levels: Sequence[str], organisation_id: int | None
) -> list[tuple[int, int]]:
    """(question_id, exposures) of the cell's pool."""
    exposures = (
        select(QuestionVersion.question_id, func.sum(QuestionStats.exposures).label("n"))
        .join(QuestionStats, QuestionStats.question_version_id == QuestionVersion.id)
        .group_by(QuestionVersion.question_id)
        .subquery()
    )
    scope: ColumnElement[bool] = Question.organisation_id.is_(None)
    if organisation_id is not None:
        scope = or_(scope, Question.organisation_id == organisation_id)
    rows = await db.execute(
        select(Question.question_id, func.coalesce(exposures.c.n, 0))
        .join(Subskill, Subskill.subskill_id == Question.subskill_id)
        .outerjoin(exposures, exposures.c.question_id == Question.question_id)
        .where(
            Subskill.skill_id == skill_id,
            Question.status == QuestionStatus.ACTIVE,
            Question.format == fmt,
            Question.difficulty_level.in_([LevelName(level) for level in levels]),
            scope,
        )
    )
    return [(qid, int(n)) for qid, n in rows.all()]


async def assemble(
    db: AsyncSession,
    *,
    skill_id: int,
    wanted: Sequence[tuple[str, str]],
    organisation_id: int | None,
    rng: random.Random,
) -> tuple[list[Picked], list[tuple[str, str]]]:
    """(questions picked from the pool, the (format, difficulty) cells still to write)."""
    needed = Counter(wanted)
    picked_ids: list[tuple[int, str]] = []
    missing: list[tuple[str, str]] = []
    for (fmt, difficulty), count in needed.items():
        pool = await _pool(db, skill_id, fmt, DIFFICULTY_LEVELS[difficulty], organisation_id)
        if len(pool) < POOL_FACTOR * count:
            missing += [(fmt, difficulty)] * count
            continue
        pool.sort(key=lambda q: (q[1], rng.random()))
        picked_ids += [(qid, difficulty) for qid, _ in pool[:count]]
    return await load(db, picked_ids, rng), missing


async def load(
    db: AsyncSession, ids: Sequence[tuple[int, str]], rng: random.Random
) -> list[Picked]:
    """Bank questions as assessment questions: options shuffled (so the stored order says
    nothing about the answer), correct indexes worked out after the shuffle."""
    if not ids:
        return []
    question_ids = [qid for qid, _ in ids]
    questions = {
        q.question_id: q
        for q in await db.scalars(select(Question).where(Question.question_id.in_(question_ids)))
    }
    options: dict[int, list[Option]] = {}
    for option in await db.scalars(
        select(Option).where(Option.question_id.in_(question_ids)).order_by(Option.option_id)
    ):
        options.setdefault(option.question_id, []).append(option)
    latest = await versions.latest(db, question_ids)
    picked = []
    for qid, difficulty in ids:
        question = questions[qid]
        shuffled = list(options.get(qid, []))
        if question.format != "true_false":  # True stays first
            rng.shuffle(shuffled)
        picked.append(
            Picked(
                question_id=qid,
                question_version_id=latest[qid].id if qid in latest else None,
                format=question.format,
                difficulty=difficulty,
                prompt=question.question_text,
                options=[o.option_text for o in shuffled],
                correct=[i for i, o in enumerate(shuffled) if o.is_correct],
                explanation=question.explanation,
                source=question.source,
                answer_key=question.answer_key,
                rubric=question.rubric,
                response_schema=question.response_schema,
            )
        )
    return picked
