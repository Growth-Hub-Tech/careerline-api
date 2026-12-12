from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.models import ProficiencyLevel
from app.question_bank import option_ids

logger = get_logger(__name__)


# Fetch declared level ID from level name
async def get_level_id_by_name(db: AsyncSession, level_name: str):
    result = await db.execute(
        select(ProficiencyLevel).where(ProficiencyLevel.level_name == level_name)
    )
    level = result.scalar_one_or_none()
    return level.level_id if level else None


def attempt_key(attempt_id: int) -> str:
    """Names an adaptive test attempt for its opaque option ids (app/question_bank/option_ids)."""
    return f"test:{attempt_id}"


# A question's options without the answer: opaque per-attempt ids, in a per-attempt order
async def get_options_for_question(db: AsyncSession, question_id: int, attempt_id: int):
    served = await option_ids.served_options(db, attempt_key(attempt_id), question_id)
    return [{"option_id": o.public_id, "option_text": o.text} for o in served]
