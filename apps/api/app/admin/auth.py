"""Signing admins in and changing their password.

Checking who someone is sits behind AdminAuthenticator, so the password check can be replaced
(single sign-on, say) without changing sessions, routes or the admin app.
"""

import asyncio
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin import sessions
from app.admin.passwords import password_problem
from app.core import rate_limit
from app.core.exceptions import BadRequestError, ForbiddenError, UnauthorizedError
from app.core.security import burn_password_check, hash_password, needs_rehash, verify_password
from app.models.admin import PlatformAdmin
from app.platform import audit_log
from app.schemas.admin import AdminAccount
from app.schemas.common import PASSWORD_MAX_LENGTH

# Fewer tries than learners get: 5 per email and 10 per IP address in 15 minutes, then 429
LOGIN_MAX_FAILURES_PER_EMAIL = 5
LOGIN_MAX_FAILURES_PER_IP = 10
LOGIN_WINDOW_MINUTES = 15
INVALID_LOGIN = "Invalid email or password"


class PasswordChangeRequiredError(ForbiddenError):
    code = "password_change_required"


class WeakAdminPasswordError(BadRequestError):
    code = "weak_password"


class WrongAdminPasswordError(BadRequestError):
    code = "wrong_password"


class AdminAuthenticator(Protocol):
    async def authenticate(
        self, db: AsyncSession, email: str, password: str
    ) -> PlatformAdmin | None:
        """The active admin these credentials prove, or None."""
        ...


def account_of(admin: PlatformAdmin) -> AdminAccount:
    return AdminAccount(
        email=admin.email,
        role="superadmin",
        must_change_password=admin.must_change_password,
        last_login_at=admin.last_login_at,
    )


async def find_by_email(db: AsyncSession, email: str) -> PlatformAdmin | None:
    return await db.scalar(
        select(PlatformAdmin).where(PlatformAdmin.email == email.strip().lower())
    )


class PasswordAuthenticator:
    async def authenticate(
        self, db: AsyncSession, email: str, password: str
    ) -> PlatformAdmin | None:
        admin = await find_by_email(db, email)
        if len(password) > PASSWORD_MAX_LENGTH:
            return None  # refused before hashing, so a huge password can't tie up the server
        if admin is None:
            # As long as a real check, so the answer time doesn't tell whether the admin exists
            await asyncio.to_thread(burn_password_check, password)
            return None
        if not await asyncio.to_thread(verify_password, password, admin.hashed_password):
            return None
        if admin.status != "active":
            return None
        if needs_rehash(admin.hashed_password):
            admin.hashed_password = await asyncio.to_thread(hash_password, password)
        return admin


authenticator: AdminAuthenticator = PasswordAuthenticator()


def _limits(email: str, ip: str | None) -> list[tuple[str, int]]:
    limits = [(rate_limit.bucket("admin_login:email", email), LOGIN_MAX_FAILURES_PER_EMAIL)]
    if ip:
        limits.append((rate_limit.bucket("admin_login:ip", ip), LOGIN_MAX_FAILURES_PER_IP))
    return limits


async def login(
    db: AsyncSession, email: str, password: str, ip: str | None, user_agent: str | None
) -> tuple[PlatformAdmin, str]:
    """Check the credentials and open a session; returns the admin and the cookie's token."""
    limits = _limits(email, ip)
    window = LOGIN_WINDOW_MINUTES * 60
    await rate_limit.refuse_if_limited(
        db, limits, window, "Too many sign-in attempts. Try again later."
    )
    admin = await authenticator.authenticate(db, email, password)
    if admin is None:
        await rate_limit.record_failures(db, [key for key, _ in limits])
        raise UnauthorizedError(INVALID_LOGIN)

    await rate_limit.clear(db, limits[0][0])
    admin.last_login_at = datetime.now(UTC)
    token = await sessions.start(db, admin, user_agent)
    await audit_log.record(
        db, action="admin.signed_in", actor_kind="admin", actor_id=admin.id, ip=ip
    )
    return admin, token


async def change_password(
    db: AsyncSession, current: sessions.CurrentAdmin, old: str, new: str, ip: str | None
) -> PlatformAdmin:
    """Set a new password; every other session of this admin ends."""
    admin = current.admin
    key = rate_limit.bucket("admin_password:admin", str(admin.id))
    window = LOGIN_WINDOW_MINUTES * 60
    await rate_limit.refuse_if_limited(
        db, [(key, LOGIN_MAX_FAILURES_PER_EMAIL)], window, "Too many wrong passwords."
    )
    if len(old) > PASSWORD_MAX_LENGTH or not await asyncio.to_thread(
        verify_password, old, admin.hashed_password
    ):
        await rate_limit.record_failures(db, [key])
        raise WrongAdminPasswordError("Your current password is not correct")
    await rate_limit.clear(db, key)

    problem = password_problem(new, admin.email)
    if problem:
        raise WeakAdminPasswordError(problem)
    if new == old:
        raise WeakAdminPasswordError("Choose a password you haven't used here")

    admin.hashed_password = await asyncio.to_thread(hash_password, new)
    admin.must_change_password = False
    await sessions.revoke_all(db, admin.id, "password_changed", keep=current.session.id)
    await audit_log.record(
        db, action="admin.password_changed", actor_kind="admin", actor_id=admin.id, ip=ip
    )
    return admin
