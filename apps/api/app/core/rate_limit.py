"""One rate limiter, stored in Postgres (rate_limit_events), so limits hold across restarts and
across server processes.

    result = await rate_limit.hit(db, rate_limit.bucket("contact:ip", ip), limit=5, window_seconds=3600)
    if not result.allowed:
        raise RateLimitedError(..., headers={"Retry-After": str(result.retry_after)})

A bucket is "<kind>:<keyed hash>": the email or IP address itself is never stored.
"""

import hashlib
import hmac
import math
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.config import settings
from app.core.exceptions import RateLimitedError

# Events older than this are deleted as new ones come in (no limit looks back further)
KEEP_SECONDS = 24 * 3600


def client_ip(request: Request) -> str | None:
    """The caller's IP address for per-IP limits.

    Render's proxy appends the address it saw as the LAST X-Forwarded-For hop; everything before
    it came from the client and can be anything. uvicorn (--forwarded-allow-ips "*") puts the
    FIRST hop in request.client, so request.client.host is only used when there is no header.
    """
    hops = ",".join(request.headers.getlist("x-forwarded-for")).split(",")
    last = hops[-1].strip()
    if last:
        return last
    return request.client.host if request.client else None


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    retry_after: int = 0  # seconds until the next action would be allowed


def bucket(kind: str, value: str) -> str:
    digest = hmac.new(
        settings.SECRET_KEY.encode(), value.strip().lower().encode(), hashlib.sha256
    ).hexdigest()
    return f"{kind}:{digest[:40]}"


async def count(db: AsyncSession, bucket_key: str, window_seconds: float) -> tuple[int, float]:
    """How many events are in the window, and how many seconds until the oldest leaves it."""
    row = (
        await db.execute(
            text(
                "SELECT count(*) AS n,"
                " COALESCE(EXTRACT(EPOCH FROM (min(created_at) + make_interval(secs => :window)"
                " - now())), 0) AS wait "
                "FROM rate_limit_events "
                "WHERE bucket = :bucket AND created_at > now() - make_interval(secs => :window)"
            ),
            {"bucket": bucket_key, "window": float(window_seconds)},
        )
    ).one()
    return int(row.n), float(row.wait)


async def record(db: AsyncSession, bucket_key: str) -> None:
    await db.execute(
        text("INSERT INTO rate_limit_events (bucket) VALUES (:bucket)"), {"bucket": bucket_key}
    )
    # Housekeeping: drop a few expired events each time (keeps the table small)
    await db.execute(
        text(
            "DELETE FROM rate_limit_events WHERE id IN (SELECT id FROM rate_limit_events "
            "WHERE created_at < now() - make_interval(secs => :keep) LIMIT 100)"
        ),
        {"keep": float(KEEP_SECONDS)},
    )


async def clear(db: AsyncSession, bucket_key: str) -> None:
    await db.execute(text("DELETE FROM rate_limit_events WHERE bucket = :b"), {"b": bucket_key})


async def hit(
    db: AsyncSession, bucket_key: str, *, limit: int, window_seconds: float
) -> RateLimitResult:
    """Count one action if the bucket is under its limit; refuse it otherwise."""
    # One request at a time per bucket, so two parallel requests can't both take the last slot
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:b))"), {"b": bucket_key})
    used, wait = await count(db, bucket_key, window_seconds)
    if used >= limit:
        return RateLimitResult(allowed=False, retry_after=max(1, math.ceil(wait)))
    await record(db, bucket_key)
    return RateLimitResult(allowed=True)


def limited_error(result: RateLimitResult, message: str) -> RateLimitedError:
    return RateLimitedError(message, headers={"Retry-After": str(result.retry_after)})


async def refuse_if_limited(
    db: AsyncSession, limits: list[tuple[str, int]], window: int, message: str
) -> None:
    """For password checks: refuse when any bucket already holds its limit of failures.

    The first bucket is locked until this request's transaction ends, so parallel guesses for
    one account are counted one after another and can't slip past the limit together.
    """
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:b))"), {"b": limits[0][0]})
    for key, limit in limits:
        used, wait = await count(db, key, window)
        if used >= limit:
            raise limited_error(
                RateLimitResult(allowed=False, retry_after=max(1, int(wait) + 1)), message
            )


async def record_failures(db: AsyncSession, buckets: list[str]) -> None:
    """Count a failed attempt and commit at once, before the error is answered.

    The error would roll the request's transaction back. Committing here, on the same
    connection, also releases the lock taken in refuse_if_limited: a second connection would
    deadlock when parallel attempts already hold every connection in the pool.
    """
    for key in buckets:
        await record(db, key)
    await db.commit()
