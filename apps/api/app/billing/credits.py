"""The credit ledger: every change to a person's or an organisation's credits.

A person has assessment credits (credit_balances); an organisation has a wallet per kind
(organisation_credit_balances: assessment, ai). Every change locks the balance row, moves it and
appends one credit_transactions entry with the balance after it, in the caller's transaction,
so the balance and the ledger always agree and a balance never goes below zero. A change that
may be retried names an idempotency_key: the second time it changes nothing.

Rules:
- Credits never expire. Cancelling a plan stops the next grants; the balance stays.
- A refunded payment takes back its credits, up to what is left (refunds.py).
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import PaymentRequiredError
from app.core.logging import get_logger
from app.models.payments import CreditBalance, CreditTransaction, OrganisationCreditBalance
from app.schemas.payments import Credits, OrganisationCredits
from app.schemas.payments import CreditTransaction as CreditTransactionOut

logger = get_logger(__name__)

HISTORY_LIMIT = 50
# What every organisation starts with, so none is stuck when organisations start paying
ORG_STARTER_ASSESSMENT_CREDITS = 5
ORG_STARTER_AI_CREDITS = 10
STARTER_GRANTS = {"assessment": ORG_STARTER_ASSESSMENT_CREDITS, "ai": ORG_STARTER_AI_CREDITS}


class InsufficientCreditsError(PaymentRequiredError):
    code = "insufficient_credits"


@dataclass(frozen=True)
class Owner:
    """Whose credits: a person's or an organisation's (exactly one)."""

    learner_id: int | None = None
    organisation_id: int | None = None

    @classmethod
    def learner(cls, learner_id: int) -> "Owner":
        return cls(learner_id=learner_id)

    @classmethod
    def organisation(cls, organisation_id: int) -> "Owner":
        return cls(organisation_id=organisation_id)


async def _locked(
    db: AsyncSession, owner: Owner, kind: str
) -> CreditBalance | OrganisationCreditBalance:
    if owner.organisation_id is not None:
        await db.execute(
            insert(OrganisationCreditBalance)
            .values(organisation_id=owner.organisation_id, kind=kind, balance=0)
            .on_conflict_do_nothing()
        )
        org_row = await db.scalar(
            select(OrganisationCreditBalance)
            .where(
                OrganisationCreditBalance.organisation_id == owner.organisation_id,
                OrganisationCreditBalance.kind == kind,
            )
            .with_for_update()
        )
        assert org_row is not None
        return org_row
    if kind != "assessment" or owner.learner_id is None:
        raise ValueError("a person only has assessment credits")
    await db.execute(
        insert(CreditBalance)
        .values(learner_id=owner.learner_id, balance=0)
        .on_conflict_do_nothing(index_elements=[CreditBalance.learner_id])
    )
    row = await db.scalar(
        select(CreditBalance).where(CreditBalance.learner_id == owner.learner_id).with_for_update()
    )
    assert row is not None
    return row


async def _seen(db: AsyncSession, idempotency_key: str) -> CreditTransaction | None:
    return await db.scalar(
        select(CreditTransaction).where(CreditTransaction.idempotency_key == idempotency_key)
    )


async def change(
    db: AsyncSession,
    owner: Owner,
    kind: str,
    amount: int,
    reason: str,
    *,
    payment_id: int | None = None,
    attempt_id: int | None = None,
    idempotency_key: str | None = None,
    usage_key: str | None = None,
) -> CreditTransaction | None:
    """Add (amount > 0) or take (amount < 0) credits. None when idempotency_key was already
    applied. Taking more than the balance is 402 insufficient_credits, and nothing changes."""
    balance = await _locked(db, owner, kind)  # one change at a time per wallet
    if idempotency_key is not None and await _seen(db, idempotency_key) is not None:
        return None
    if balance.balance + amount < 0:
        raise InsufficientCreditsError(
            f"This needs {-amount} {kind} credits and there are {balance.balance}: buy more "
            "credits on the billing page"
        )
    balance.balance += amount
    entry = CreditTransaction(
        learner_id=owner.learner_id,
        organisation_id=owner.organisation_id,
        kind=kind,
        change=amount,
        reason=reason,
        balance_after=balance.balance,
        payment_id=payment_id,
        attempt_id=attempt_id,
        idempotency_key=idempotency_key,
        usage_key=usage_key,
    )
    db.add(entry)
    await db.flush()
    return entry


async def reverse(
    db: AsyncSession, owner: Owner, charge_key: str, reason: str, *, refund_key: str
) -> bool:
    """Give back the charge recorded under charge_key, once. False when there was no charge
    or it was already given back."""
    charged = await _seen(db, charge_key)
    if charged is None or charged.change >= 0:
        return False
    entry = await change(
        db,
        owner,
        charged.kind,
        -charged.change,
        reason,
        idempotency_key=refund_key,
        usage_key=charged.usage_key,
    )
    return entry is not None


async def take_back(
    db: AsyncSession, owner: Owner, kind: str, credits: int, reason: str, idempotency_key: str
) -> tuple[int, int]:
    """Remove up to credits (a refunded payment's): (removed, shortfall). The shortfall is
    what was already spent; the balance never goes below zero."""
    balance = await _locked(db, owner, kind)
    if await _seen(db, idempotency_key) is not None:
        return 0, 0
    removed = min(credits, balance.balance)
    if removed > 0:
        await change(db, owner, kind, -removed, reason, idempotency_key=idempotency_key)
    return removed, credits - removed


async def starter_grant(db: AsyncSession, organisation_id: int) -> None:
    """The credits every organisation starts with (once each)."""
    for kind, credits in STARTER_GRANTS.items():
        if credits > 0:
            await change(
                db,
                Owner.organisation(organisation_id),
                kind,
                credits,
                "starter_grant",
                idempotency_key=f"starter:org:{organisation_id}:{kind}",
            )


# ---------- tests paid with a person's credits ----------


async def charge_for_test(db: AsyncSession, learner_id: int, attempt_id: int, price: int) -> None:
    """Take a new test's credits (402 when there are not enough). Runs in the transaction that
    creates the attempt, so a 402 leaves no attempt behind."""
    if price <= 0:
        return
    balance = await _locked(db, Owner.learner(learner_id), "assessment")
    if balance.balance < price:
        raise PaymentRequiredError(
            f"This test costs {price} credits and you have {balance.balance}: buy a credit pack"
        )
    await change(
        db, Owner.learner(learner_id), "assessment", -price, "test_started", attempt_id=attempt_id
    )


async def refund_test(db: AsyncSession, learner_id: int, attempt_id: int) -> bool:
    """Give back what a test cost, once (a test that ended before any answer). False when it
    cost nothing or was already given back."""
    charged = await db.scalar(
        select(CreditTransaction).where(
            CreditTransaction.attempt_id == attempt_id,
            CreditTransaction.reason == "test_started",
        )
    )
    if charged is None:
        return False
    await _locked(db, Owner.learner(learner_id), "assessment")  # one change at a time
    refunded = await db.scalar(
        select(CreditTransaction.id).where(
            CreditTransaction.attempt_id == attempt_id, CreditTransaction.reason == "refund"
        )
    )
    if refunded is not None:
        return False
    await change(
        db,
        Owner.learner(learner_id),
        "assessment",
        -charged.change,
        "refund",
        attempt_id=attempt_id,
    )
    logger.info("test_refunded", attempt_id=attempt_id, credits=-charged.change)
    return True


# ---------- reading ----------


async def credit_balance(db: AsyncSession, learner_id: int) -> int:
    balance = await db.scalar(
        select(CreditBalance.balance).where(CreditBalance.learner_id == learner_id)
    )
    return balance or 0


async def organisation_credits(db: AsyncSession, organisation_id: int) -> OrganisationCredits:
    rows = await db.execute(
        select(OrganisationCreditBalance.kind, OrganisationCreditBalance.balance).where(
            OrganisationCreditBalance.organisation_id == organisation_id
        )
    )
    balances = dict(rows.tuples().all())
    return OrganisationCredits(assessment=balances.get("assessment", 0), ai=balances.get("ai", 0))


def entry_out(entry: CreditTransaction) -> CreditTransactionOut:
    return CreditTransactionOut(
        transaction_id=entry.id,
        change=entry.change,
        reason=entry.reason,
        balance_after=entry.balance_after,
        created_at=entry.created_at,
        kind=entry.kind,
        usage_key=entry.usage_key,
    )


async def history(db: AsyncSession, owner: Owner) -> list[CreditTransactionOut]:
    column = (
        CreditTransaction.organisation_id
        if owner.organisation_id is not None
        else CreditTransaction.learner_id
    )
    entries = await db.scalars(
        select(CreditTransaction)
        .where(column == (owner.organisation_id or owner.learner_id))
        .order_by(CreditTransaction.created_at.desc(), CreditTransaction.id.desc())
        .limit(HISTORY_LIMIT)
    )
    return [entry_out(e) for e in entries]


async def my_credits(db: AsyncSession, learner_id: int) -> Credits:
    return Credits(
        credits_balance=await credit_balance(db, learner_id),
        transactions=await history(db, Owner.learner(learner_id)),
    )
