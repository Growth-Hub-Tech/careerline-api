"""Who is calling: the session from the token, the learner, and their organisation role.

The person always comes from the session, never from the request. Every route also passes
app/core/permissions.authorize (a global dependency) before it runs.
"""

from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.session_service import CurrentSession, find_active_session
from app.admin import sessions as admin_sessions
from app.api import API_PREFIX
from app.core.config import settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import SESSION_COOKIE, decode_token
from app.db.session import get_db
from app.models.models import Learner
from app.organisations.access import Membership, membership_of

__all__ = [
    "get_db",
    "optional_current_session",
    "get_current_session",
    "get_current_learner",
    "current_membership",
    "require_same_learner",
    "optional_current_admin",
    "get_current_admin",
    "IdempotencyKey",
]

IdempotencyKey = Annotated[
    str | None,
    Header(
        alias="Idempotency-Key",
        description="Optional. A fresh key (8-100 letters, digits or - _ : .) for each new "
        "request, and the same key when retrying one: a retry gets the first answer back and is "
        "not applied twice. The same key with a different request is a 422.",
    ),
]

# OAuth2PasswordBearer tells FastAPI (and /docs) where to look for the token. auto_error=False:
# the website sends the session cookie instead of the header
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{API_PREFIX}/auth/login", auto_error=False)

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def credentials_error() -> UnauthorizedError:
    return UnauthorizedError(
        "Invalid or expired token. Please log in again.", headers={"WWW-Authenticate": "Bearer"}
    )


def _cookie_counts(request: Request) -> bool:
    """Another site can make a browser send a cookie but cannot set the Origin header, so on a
    request that changes something a cookie counts only from one of CORS_ORIGINS (CSRF)."""
    return request.method in SAFE_METHODS or request.headers.get("origin") in set(
        settings.CORS_ORIGINS
    )


def _session_token(request: Request) -> str | None:
    """The bearer token, or else the website's session cookie (see _cookie_counts)."""
    scheme, _, token = (request.headers.get("Authorization") or "").partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        return token.strip()
    cookie = request.cookies.get(SESSION_COOKIE)
    if not cookie or not _cookie_counts(request):
        return None
    return cookie


# The signed-in session, or None (no token, or a token that no longer works). The token must
# name a session that is still open (not signed out, not ended by a password reset, not
# expired) and belongs to the token's learner.
async def optional_current_session(
    request: Request, db: AsyncSession = Depends(get_db, scope="function")
) -> CurrentSession | None:
    token = _session_token(request)
    if token is None:
        return None
    decoded = decode_token(token)
    if decoded is None or decoded[1] is None:
        return None
    return await find_active_session(db, decoded[0], decoded[1])


async def get_current_session(
    token: str | None = Depends(oauth2_scheme),
    current: CurrentSession | None = Depends(optional_current_session),
) -> CurrentSession:
    if current is None:
        raise credentials_error()
    return current


async def get_current_learner(current: CurrentSession = Depends(get_current_session)) -> Learner:
    return current.learner


# The caller's organisation role (None: anonymous, or not part of an organisation)
async def current_membership(
    current: CurrentSession | None = Depends(optional_current_session),
    db: AsyncSession = Depends(get_db, scope="function"),
) -> Membership | None:
    if current is None:
        return None
    return await membership_of(db, current.learner.learner_id)


# Stops a logged-in learner from reading or changing another learner's data
def require_same_learner(learner_id: int, current_learner: Learner):
    if learner_id != current_learner.learner_id:
        raise ForbiddenError("You can only access your own data")


# The signed-in admin (the admin cookie only: no bearer token, and never a learner's session)
async def optional_current_admin(
    request: Request, db: AsyncSession = Depends(get_db, scope="function")
) -> admin_sessions.CurrentAdmin | None:
    token = request.cookies.get(admin_sessions.ADMIN_SESSION_COOKIE)
    if not token or not _cookie_counts(request):
        return None
    return await admin_sessions.find_active(db, token)


async def get_current_admin(
    current: admin_sessions.CurrentAdmin | None = Depends(optional_current_admin),
) -> admin_sessions.CurrentAdmin:
    if current is None:
        raise UnauthorizedError("Sign in to the admin area")
    return current
