"""The AI advice for an attempt's weak subskills, as a background job.

submit saves plain advice at once and queues "ai_recommendations" for the attempt; this job
runs the learning_path AI task once per weak subskill and replaces the advice. Running it twice
only asks the AI again and rewrites the same rows, so a retry is safe. When the AI fails for a
subskill, its plain advice stays.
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
from app.models.models import Subskill, SubskillRecommendation
from app.repositories.recommendation_repo import (
    get_level_name_for_attempt,
    get_skill_name_for_attempt,
)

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
                    "score": score,
                },
                ctx,
            )
        except (AIUnavailableError, AIBudgetExceededError) as error:
            logger.warning("ai_advice_kept_plain", attempt_id=attempt_id, error=error.code)
            continue  # the plain advice stays
        concepts = "\n".join(f"{i}. {c}" for i, c in enumerate(result.output.concepts, start=1))
        recommendation.recommendation_text = (
            f"Score: {score}% — Key concepts to master in {subskill_name}:\n{concepts}"
        )
        saved += 1
    logger.info("ai_recommendations_saved", attempt_id=attempt_id, count=saved)
