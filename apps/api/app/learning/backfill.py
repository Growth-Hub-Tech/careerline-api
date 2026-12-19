"""Learning paths for results saved before paths existed (scripts/backfill_learning_paths.py).

Only a person's latest result in a skill gets a path, only when it has advice rows and the
person has no path in that skill yet; so running it again builds nothing twice.
"""

import re

from sqlalchemy import Select, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.learning import paths
from app.learning.planning import Weakness
from app.models.history import SkillHistory
from app.models.learning import LearningPath
from app.models.models import LevelName, Subskill, SubskillRecommendation

# "1. concept" lines of advice the AI wrote before paths existed
NUMBERED_LINE = re.compile(r"^\s*\d+\.\s+(.+)$")


def _missing() -> Select[tuple[SkillHistory]]:
    latest = (
        select(SkillHistory.id)
        .distinct(SkillHistory.learner_id, SkillHistory.skill_id)
        .order_by(
            SkillHistory.learner_id,
            SkillHistory.skill_id,
            SkillHistory.recorded_at.desc(),
            SkillHistory.id.desc(),
        )
        .subquery()
    )
    return select(SkillHistory).where(
        SkillHistory.id.in_(select(latest.c.id)),
        exists().where(SubskillRecommendation.attempt_id == SkillHistory.attempt_id),
        ~exists().where(
            LearningPath.learner_id == SkillHistory.learner_id,
            LearningPath.skill_id == SkillHistory.skill_id,
        ),
    )


async def count_missing(db: AsyncSession) -> int:
    return int(await db.scalar(select(func.count()).select_from(_missing().subquery())) or 0)


def topics_from_advice(text: str) -> list[str]:
    return [m.group(1).strip() for line in text.splitlines() if (m := NUMBERED_LINE.match(line))]


async def build_missing(db: AsyncSession, limit: int) -> int:
    """Build up to limit paths; how many were built."""
    histories = (await db.scalars(_missing().order_by(SkillHistory.id).limit(limit))).all()
    for history in histories:
        advice = (
            (
                await db.execute(
                    select(SubskillRecommendation, Subskill.subskill_name)
                    .join(Subskill, Subskill.subskill_id == SubskillRecommendation.subskill_id)
                    .where(SubskillRecommendation.attempt_id == history.attempt_id)
                )
            )
            .tuples()
            .all()
        )
        path_id = await paths.after_test(
            db,
            learner_id=history.learner_id,
            skill_id=history.skill_id,
            attempt_id=history.attempt_id,
            level=LevelName(history.level.value),
            score=history.score,
            weaknesses=[
                Weakness(r.subskill_id, name, float(r.percentage_score)) for r, name in advice
            ],
        )
        found = await paths.path_for_ai(db, history.attempt_id) if path_id else None
        if found is None:
            continue
        _, items = found
        for recommendation, _ in advice:
            topics = topics_from_advice(recommendation.recommendation_text)
            item = items.get(recommendation.subskill_id)
            if topics and item is not None:
                item.topics = topics
    await db.flush()
    return len(histories)
