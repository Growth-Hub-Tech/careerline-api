"""Create the first admin: python -m app.admin.seed (make admin-seed).

Reads ADMIN_SEED_EMAIL and ADMIN_SEED_PASSWORD, or asks for them. Running it again changes
nothing: an admin that already exists is left as it is. The password is temporary: the admin
must change it at the first sign-in. In production a short or well-known password is refused.
"""

import asyncio
import getpass
import os
import sys

from email_validator import EmailNotValidError, validate_email

from app.admin.auth import find_by_email
from app.admin.passwords import password_problem
from app.core.config import settings
from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.models.admin import PlatformAdmin
from app.platform import audit_log


class SeedError(Exception):
    pass


async def seed_admin(email: str, password: str) -> bool:
    """Create the admin; False when one with this email already exists."""
    try:
        email = validate_email(email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as error:
        raise SeedError(f"Not a valid email address: {error}") from error
    if settings.is_production:
        problem = password_problem(password, email)
        if problem:
            raise SeedError(f"Refused in production: {problem}")
    elif not password:
        raise SeedError("The password is empty")

    async with AsyncSessionLocal() as db:
        if await find_by_email(db, email) is not None:
            return False
        admin = PlatformAdmin(
            email=email, hashed_password=hash_password(password), must_change_password=True
        )
        db.add(admin)
        await db.flush()
        await audit_log.record(
            db,
            action="admin.created",
            actor_kind="system",
            target_type="platform_admin",
            target_id=admin.id,
            details={"by": "seed"},
        )
        await db.commit()
        return True


def main() -> int:
    email = os.environ.get("ADMIN_SEED_EMAIL") or input("Admin email: ")
    password = os.environ.get("ADMIN_SEED_PASSWORD") or getpass.getpass("Temporary password: ")
    try:
        created = asyncio.run(seed_admin(email, password))
    except SeedError as error:
        print(error, file=sys.stderr)
        return 1
    print(
        "Admin created. Change the password at the first sign-in."
        if created
        else "An admin with this email already exists; nothing changed."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
