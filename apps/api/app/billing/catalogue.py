"""CareerLine's prices: the only source checkout, credits and the website use.

Credit packs, plans and test prices come from the seed files; usage prices say what an
organisation's paid actions cost (seeds/usage_prices.json). Nothing the browser sends ever sets
a price: checkout reads the pack or plan here by id.
"""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.payments import CreditPack, TestPrice, UsagePrice
from app.models.subscriptions import SubscriptionPlan
from app.schemas.billing import Catalogue
from app.schemas.common import Money
from app.schemas.payments import CreditPack as CreditPackOut
from app.schemas.payments import UsagePrice as UsagePriceOut
from app.schemas.subscriptions import Plan

ORG_INVITATION = "org_invitation"
AI_USAGE_PREFIX = "ai:"


def ai_usage_key(task_key: str) -> str:
    return f"{AI_USAGE_PREFIX}{task_key}"


def pack_out(pack: CreditPack) -> CreditPackOut:
    return CreditPackOut(
        pack_id=pack.pack_id,
        name=pack.name,
        credits=pack.credits,
        price=Money(amount=pack.price_amount, currency=pack.currency),
        kind=pack.kind,
    )


def plan_out(plan: SubscriptionPlan) -> Plan:
    return Plan(
        plan_id=plan.plan_id,
        name=plan.name,
        audience=plan.audience,
        interval=plan.interval,
        price=Money(amount=plan.price_amount, currency=plan.currency),
        credits_per_interval=plan.credits_per_interval,
        seats=plan.seats,
        features=list(plan.features or []),
        ai_credits_per_interval=plan.ai_credits_per_interval,
        entitlements=list(plan.entitlements or []),
    )


async def list_credit_packs(
    db: AsyncSession, kinds: Sequence[str] = ("assessment",)
) -> list[CreditPackOut]:
    packs = await db.scalars(
        select(CreditPack)
        .where(CreditPack.is_active.is_(True), CreditPack.kind.in_(kinds))
        .order_by(CreditPack.pack_id)
    )
    return [pack_out(p) for p in packs]


async def pack_for_sale(db: AsyncSession, pack_id: int, kinds: Sequence[str]) -> CreditPack:
    """A pack on sale of one of these kinds (404 otherwise)."""
    pack = await db.get(CreditPack, pack_id)
    if pack is None or not pack.is_active or pack.kind not in kinds:
        raise NotFoundError(f"No credit pack with id {pack_id}")
    return pack


async def list_plans(db: AsyncSession) -> list[Plan]:
    rows = await db.scalars(
        select(SubscriptionPlan)
        .where(SubscriptionPlan.is_active.is_(True))
        .order_by(SubscriptionPlan.plan_id)
    )
    return [plan_out(row) for row in rows]


async def test_price(db: AsyncSession, skill_id: int) -> int:
    """What a skill test costs in credits (0: free)."""
    price = await db.scalar(select(TestPrice.price_credits).where(TestPrice.skill_id == skill_id))
    return price or 0


async def test_prices(db: AsyncSession, skill_ids: Sequence[int]) -> dict[int, int]:
    """Prices of these skills' tests; a skill missing from the result is free."""
    rows = await db.execute(
        select(TestPrice.skill_id, TestPrice.price_credits).where(TestPrice.skill_id.in_(skill_ids))
    )
    return dict(rows.tuples().all())


async def usage_price(db: AsyncSession, usage_key: str) -> UsagePrice | None:
    """What a paid action costs; None (or 0 credits): free."""
    return await db.get(UsagePrice, usage_key)


async def sold_entitlements(db: AsyncSession) -> set[str]:
    """Features some plan on sale unlocks: those are for subscribers only."""
    rows = await db.scalars(
        select(SubscriptionPlan.entitlements).where(SubscriptionPlan.is_active.is_(True))
    )
    return {key for row in rows for key in (row or [])}


async def catalogue(db: AsyncSession) -> Catalogue:
    prices = await db.scalars(select(UsagePrice).order_by(UsagePrice.usage_key))
    return Catalogue(
        credit_packs=await list_credit_packs(db, ("assessment", "ai")),
        plans=await list_plans(db),
        usage_prices=[
            UsagePriceOut(
                usage_key=p.usage_key,
                kind=p.kind,
                credits=p.credits,
                description=p.description,
            )
            for p in prices
        ],
    )
