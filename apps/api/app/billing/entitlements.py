"""What an organisation may do before it does it: the one place paid actions are checked.

- consume: a paid action (an invitation, an AI task) takes its catalogue price from the
  organisation's wallet, once per idempotency key; 402 insufficient_credits otherwise. An action
  the catalogue does not price is free.
- release: the action did not happen (an invitation revoked or expired unstarted, an AI call
  that failed): its credits go back, once.
- require_feature: a feature some plan on sale unlocks is for organisations whose live plan
  unlocks it; 402 plan_required otherwise.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.billing import catalogue, credits
from app.billing.credits import InsufficientCreditsError, Owner
from app.core.exceptions import PaymentRequiredError
from app.models.subscriptions import SubscriptionPlan

INVITATION_KEY_PREFIX = "invitation:"
REASONS = {catalogue.ORG_INVITATION: ("invitation_sent", "invitation_refund")}
AI_REASONS = ("ai_used", "ai_refund")


class PlanRequiredError(PaymentRequiredError):
    code = "plan_required"


def invitation_key(invitation_id: int) -> str:
    """The ledger key of an invitation's charge (and, with :refund, of its refund)."""
    return f"{INVITATION_KEY_PREFIX}{invitation_id}"


def _reasons(usage_key: str) -> tuple[str, str]:
    return REASONS.get(usage_key, AI_REASONS)


async def organisation_entitlements(db: AsyncSession, organisation_id: int) -> set[str]:
    from app.billing import subscriptions  # subscriptions reads the catalogue too

    live = await subscriptions.live_organisation_plan(db, organisation_id)
    if live is None:
        return set()
    plan = await db.get(SubscriptionPlan, live.plan_id)
    return set(plan.entitlements or []) if plan else set()


async def require_feature(db: AsyncSession, organisation_id: int, key: str) -> None:
    if key not in await catalogue.sold_entitlements(db):
        return  # no plan sells it: everyone has it
    if key not in await organisation_entitlements(db, organisation_id):
        raise PlanRequiredError("This feature comes with an organisation plan: see Plans")


async def require_credits(
    db: AsyncSession, organisation_id: int, usage_key: str, count: int
) -> None:
    """402 when the wallet cannot pay for count actions now (checked before queueing work)."""
    price = await catalogue.usage_price(db, usage_key)
    if price is None or price.credits == 0 or count <= 0:
        return
    balances = await credits.organisation_credits(db, organisation_id)
    have = balances.assessment if price.kind == "assessment" else balances.ai
    if have < price.credits * count:
        raise InsufficientCreditsError(
            f"This needs {price.credits * count} {price.kind} credits and there are {have}: "
            "buy more credits on the billing page"
        )


async def consume(
    db: AsyncSession, organisation_id: int, usage_key: str, idempotency_key: str
) -> bool:
    """Pay for one action; False when it is free (or already paid under this key)."""
    price = await catalogue.usage_price(db, usage_key)
    if price is None or price.credits == 0:
        return False
    entry = await credits.change(
        db,
        Owner.organisation(organisation_id),
        price.kind,
        -price.credits,
        _reasons(usage_key)[0],
        idempotency_key=idempotency_key,
        usage_key=usage_key,
    )
    return entry is not None


async def release(
    db: AsyncSession, organisation_id: int, usage_key: str, idempotency_key: str
) -> bool:
    """Give back what consume took under this key, once."""
    return await credits.reverse(
        db,
        Owner.organisation(organisation_id),
        idempotency_key,
        _reasons(usage_key)[1],
        refund_key=f"{idempotency_key}:refund",
    )
