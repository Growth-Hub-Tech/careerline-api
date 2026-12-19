"""Idempotency-Key for answers and submits.

A client sends a fresh key with each new request and the same key when it retries one (after a
timeout, a lost connection, a double tap). The first answer is kept; a retry with the same key
and the same request gets it back without doing anything again. The same key with a different
request is refused (422), so a client bug cannot silently drop an answer.
"""

import hashlib
import json
import re
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.assessments import AttemptRequest

KEY_PATTERN = re.compile(r"^[A-Za-z0-9_\-:.]{8,100}$")


class IdempotencyKeyError(AppError):
    status_code = 422
    code = "idempotency_key_reused"


def check_key(key: str | None) -> str | None:
    if key is None:
        return None
    if not KEY_PATTERN.match(key):
        raise IdempotencyKeyError(
            "Idempotency-Key must be 8-100 letters, digits or - _ : .", details={"key": key[:20]}
        )
    return key


def digest(operation: str, body: Any) -> str:
    canonical = json.dumps([operation, body], sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


async def replay(
    db: AsyncSession, kind: str, attempt_id: int, key: str | None, operation: str, body: Any
) -> dict[str, Any] | None:
    """The kept answer to this request, or None when it is new (or sent without a key)."""
    if key is None:
        return None
    row = await db.scalar(
        select(AttemptRequest).where(
            AttemptRequest.attempt_kind == kind,
            AttemptRequest.attempt_id == attempt_id,
            AttemptRequest.idempotency_key == key,
        )
    )
    if row is None:
        return None
    if row.operation != operation or row.request_digest != digest(operation, body):
        raise IdempotencyKeyError(
            "This Idempotency-Key was already used for a different request: send a new key"
        )
    return row.response


async def remember(
    db: AsyncSession,
    kind: str,
    attempt_id: int,
    key: str | None,
    operation: str,
    body: Any,
    response: BaseModel,
) -> None:
    """Keep the answer, in the same transaction as the change it describes."""
    if key is None:
        return
    await db.execute(
        insert(AttemptRequest)
        .values(
            attempt_kind=kind,
            attempt_id=attempt_id,
            idempotency_key=key,
            operation=operation,
            request_digest=digest(operation, body),
            response=response.model_dump(mode="json"),
        )
        .on_conflict_do_nothing(constraint="uq_attempt_requests_key")
    )
