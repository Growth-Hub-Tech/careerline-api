"""What a call cost: its tokens times the model's price on record (ai_model_prices).

Prices are CareerLine's own records, kept by the admin; the result is an estimate, not the
provider's bill. A model with no price on record costs None (shown as "unpriced").
"""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai import AIModelPrice

MILLION = Decimal(1_000_000)


async def price_for(db: AsyncSession, model: str) -> AIModelPrice | None:
    """OpenAI's price for the model on record now."""
    return await db.scalar(
        select(AIModelPrice)
        .where(AIModelPrice.model == model, AIModelPrice.provider_id.is_(None))
        .where(AIModelPrice.effective_from <= func.now())
        .order_by(AIModelPrice.effective_from.desc())
        .limit(1)
    )


def calculate(price: AIModelPrice | None, input_tokens: int, output_tokens: int) -> Decimal | None:
    if price is None:
        return None
    cost = (
        Decimal(input_tokens) * price.input_per_mtok
        + Decimal(output_tokens) * price.output_per_mtok
    ) / MILLION
    return cost.quantize(Decimal("0.000001"))


async def estimate(
    db: AsyncSession, model: str, input_tokens: int, output_tokens: int
) -> Decimal | None:
    price = await price_for(db, model)
    return calculate(price, input_tokens, output_tokens)
