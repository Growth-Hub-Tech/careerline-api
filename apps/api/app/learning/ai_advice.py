"""The AI advice for an attempt's weak subskills, as a background job.

submit saves plain advice and a learning path at once and queues "ai_recommendations" for the
attempt; this job runs the learning_path AI task once per weak subskill and replaces the plain
content of the path's item (and the advice text, from its topics). Running it twice only asks
the AI again and rewrites the same rows, so a retry is safe. When the AI fails for a subskill,
its plain content stays.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import gateway
from app.ai.context import AIContext
from app.ai.errors import AIBudgetExceededError, AIUnavailableError
from app.core.logging import get_logger
from app.jobs.queue import enqueue
from app.jobs.registry import job
from app.learning import paths, planning
from app.learning.recommendation_repo import (
    get_level_name_for_attempt,
    get_skill_name_for_attempt,
)
from app.models.models import LevelName, Subskill, SubskillRecommendation

logger = get_logger(__name__)

JOB_KIND = "ai_recommendations"
TASK = "learning_path"


def fallback_recommendation(subskill_name: str, score: float) -> str:
    """Plain advice, used until (or instead of) the AI advice."""
    return (
        f"Dedicate focused time to {subskill_name}. "
        f"Significant improvement needed (score: {score}%)"
    )


async def ai_enabled() -> bool:
    return await gateway.is_available(TASK)


async def queue_ai_recommendations(db: AsyncSession, attempt_id: int) -> int:
    """Queue the AI job for an attempt (once: the dedupe key is per attempt)."""
    return await enqueue(
        db,
        JOB_KIND,
        {"attempt_id": attempt_id},
        dedupe_key=f"ai-recommendations:attempt:{attempt_id}",
    )


@job(JOB_KIND)
async def add_ai_advice(session: AsyncSession, payload: dict[str, Any]) -> None:
    attempt_id = int(payload["attempt_id"])
    rows = (
        await session.execute(
            select(SubskillRecommendation, Subskill.subskill_name)
            .join(Subskill, SubskillRecommendation.subskill_id == Subskill.subskill_id)
            .where(SubskillRecommendation.attempt_id == attempt_id)
            .order_by(SubskillRecommendation.priority)
        )
    ).all()
    if not rows:
        return
    skill_name = await get_skill_name_for_attempt(session, attempt_id)
    level_name = await get_level_name_for_attempt(session, attempt_id)
    found = await paths.path_for_ai(session, attempt_id)
    path, items = found if found is not None else (None, {})
    target = (
        path.target_level.value
        if path is not None
        else planning.next_level(LevelName(level_name)).value
    )
    saved = 0
    for recommendation, subskill_name in rows:
        score = float(recommendation.percentage_score)
        ctx = AIContext(
            feature="learning_recommendations",
            learner_id=recommendation.learner_id,
            attempt_id=attempt_id,
        )
        try:
            result = await gateway.run_task(
                TASK,
                {
                    "skill_name": skill_name or "",
                    "subskill_name": subskill_name,
                    "level_name": level_name or "",
                    "target_level_name": target,
                    "score": score,
                    "foundation": planning.item_kind(score) == "foundation",
                },
                ctx,
            )
        except (AIUnavailableError, AIBudgetExceededError) as error:
            logger.warning("ai_advice_kept_plain", attempt_id=attempt_id, error=error.code)
            continue  # the plain advice stays
        plan = result.output
        topics = "\n".join(f"{i}. {t}" for i, t in enumerate(plan.topics, start=1))
        recommendation.recommendation_text = (
            f"Score: {score}% — Key concepts to master in {subskill_name}:\n{topics}"
        )
        item = items.get(recommendation.subskill_id)
        if item is not None:
            item.objectives = list(plan.objectives)
            item.topics = list(plan.topics)
            item.exercises = list(plan.exercises)
            item.project = plan.project
            item.checkpoint = plan.checkpoint
            item.source = "ai"
        saved += 1
    logger.info("ai_recommendations_saved", attempt_id=attempt_id, count=saved)
