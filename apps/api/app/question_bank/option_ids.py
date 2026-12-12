"""Opaque, per-attempt option ids.

The options table's own ids leak the answer: in most seed questions the correct option was
written first, so it has the lowest id. Candidates therefore never see those ids. Each option
is served with an id derived from the attempt, the question and a server secret (HMAC), in an
order derived the same way, so neither the ids nor the order say anything about which option is
correct, and the same attempt always gets the same ids and order back.

Served ids are 9-digit numbers (100000000-999999999); raw option ids are far smaller. An answer
carrying a raw id (a screen loaded before this change) is still accepted, so a deploy never
breaks a test someone is taking; serving never shows raw ids again.
"""

import hashlib
import hmac
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.models import Option

LOW, SPAN = 100_000_000, 900_000_000


def _mac(*parts: object) -> int:
    message = ":".join(str(p) for p in ("option", *parts)).encode()
    digest = hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).digest()
    return int.from_bytes(digest[:8], "big")


def public_id(attempt_key: str, question_id: int, option_id: int) -> int:
    """The id a candidate sees for one option in one attempt. attempt_key names the attempt
    and its kind (for example "test:41" or "org:7"), so the two attempt tables never share
    ids."""
    return LOW + _mac(attempt_key, question_id, option_id) % SPAN


def order(attempt_key: str, question_id: int, option_ids: Sequence[int]) -> list[int]:
    """The raw option ids in the order this attempt shows them."""
    return sorted(option_ids, key=lambda oid: _mac("order", attempt_key, question_id, oid))


@dataclass(frozen=True)
class Served:
    public_id: int
    option_id: int
    text: str
    is_correct: bool


async def served_options(db: AsyncSession, attempt_key: str, question_id: int) -> list[Served]:
    """A question's options as this attempt shows them, with their opaque ids. The caller must
    not send is_correct or option_id to a candidate."""
    rows = (await db.scalars(select(Option).where(Option.question_id == question_id))).all()
    by_id = {o.option_id: o for o in rows}
    served = [
        Served(
            public_id(attempt_key, question_id, oid),
            oid,
            by_id[oid].option_text,
            bool(by_id[oid].is_correct),
        )
        for oid in order(attempt_key, question_id, list(by_id))
    ]
    if len({s.public_id for s in served}) != len(served):  # ~1 in 10^8 per question
        raise RuntimeError(f"option ids of question {question_id} collide")
    return served


async def resolve(
    db: AsyncSession, attempt_key: str, question_id: int, submitted: int
) -> Option | None:
    """The option an answer names: by its opaque id, or by its raw id (screens loaded before
    opaque ids). None when it is not an option of this question."""
    rows = (await db.scalars(select(Option).where(Option.question_id == question_id))).all()
    for option in rows:
        if public_id(attempt_key, question_id, option.option_id) == submitted:
            return option
    if submitted < LOW:
        return next((o for o in rows if o.option_id == submitted), None)
    return None
