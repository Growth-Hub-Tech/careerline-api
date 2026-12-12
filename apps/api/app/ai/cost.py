"""What a call cost: its tokens times the model's price on record (ai_model_prices).

Prices are CareerLine's own records, kept by the admin; the result is an estimate, not the
provider's bill. A model with no price on record costs None (shown as "unpriced").
"""

from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai import AIModelPrice

MILLION = Decimal(1_000_000)


async def price_for(
    db: AsyncSession, provider_id: int | None, provider_kind: str, model: str
) -> AIModelPrice | None:
    """The provider's own price for the model, else (for OpenAI) OpenAI's list price."""
    conditions = [AIModelPrice.provider_id == provider_id] if provider_id is not None else []
    if provider_kind == "openai":
        conditions.append(AIModelPrice.provider_id.is_(None))
    if not conditions:
        return None
    return await db.scalar(
        select(AIModelPrice)
        .where(AIModelPrice.model == model, or_(*conditions))
        .where(AIModelPrice.effective_from <= func.now())
        .order_by(AIModelPrice.provider_id.is_(None), AIModelPrice.effective_from.desc())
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
    db: AsyncSession,
    provider_id: int | None,
    provider_kind: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> Decimal | None:
    price = await price_for(db, provider_id, provider_kind, model)
    return calculate(price, input_tokens, output_tokens)
