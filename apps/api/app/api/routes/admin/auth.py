from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin import auth, sessions
from app.api import API_PREFIX
from app.api.deps import get_current_admin, get_db
from app.core.config import settings
from app.core.exceptions import ForbiddenError
from app.core.rate_limit import client_ip
from app.core.responses import EnvelopeRoute, errors
from app.schemas.admin import AdminAccount, AdminLogin, AdminPasswordChange
from app.schemas.common import Acknowledgement

router = APIRouter(prefix="/admin", tags=["Admin"], route_class=EnvelopeRoute)


# Host-only (no Domain), only sent to the admin API, never to other sites (SameSite strict).
# Deleting it needs the same attributes, or the browser keeps it.
def _cookie_attributes() -> dict:
    return {"path": f"{API_PREFIX}/admin", "secure": True, "httponly": True, "samesite": "strict"}


@router.post(
    "/auth/login",
    response_model=AdminAccount,
    responses=errors(401, 403, 422, 429),
    description="Signs an admin in and sets the "
    f"{sessions.ADMIN_SESSION_COOKIE} cookie ({sessions.ADMIN_SESSION_HOURS} hours). A wrong "
    "password and an unknown email get the same 401; after 5 failures for one email (or 10 from "
    "one IP address) in 15 minutes, 429 whatever the password. There is no admin sign-up: admins "
    "are created with `python -m app.admin.seed`.",
)
async def login(
    data: AdminLogin,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db, scope="function"),
):
    # A sign-in from another site could sign the browser in to an admin of the attacker's choosing
    if request.headers.get("origin") not in set(settings.CORS_ORIGINS):
        raise ForbiddenError("Sign in from the CareerLine admin site")
    ip = client_ip(request)
    admin, token = await auth.login(
        db, data.email, data.password, ip, request.headers.get("user-agent")
    )
    response.set_cookie(
        sessions.ADMIN_SESSION_COOKIE,
        token,
        max_age=sessions.ADMIN_SESSION_HOURS * 3600,
        **_cookie_attributes(),
    )
    return auth.account_of(admin)


@router.post("/auth/logout", response_model=Acknowledgement, responses=errors(401))
async def logout(
    response: Response,
    current: sessions.CurrentAdmin = Depends(get_current_admin),
):
    sessions.revoke(current.session, "logout")
    response.delete_cookie(sessions.ADMIN_SESSION_COOKIE, **_cookie_attributes())
    return Acknowledgement()


@router.get("/me", response_model=AdminAccount, responses=errors(401))
async def me(current: sessions.CurrentAdmin = Depends(get_current_admin)):
    return auth.account_of(current.admin)


@router.post(
    "/me/password",
    response_model=AdminAccount,
    responses=errors(400, 401, 429),
    description="Replaces the password (also the temporary one: this route works before it is "
    "changed). 400 wrong_password, 400 weak_password. Every other session of this admin ends.",
)
async def change_password(
    data: AdminPasswordChange,
    request: Request,
    current: sessions.CurrentAdmin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    admin = await auth.change_password(
        db, current, data.current_password, data.new_password, client_ip(request)
    )
    return auth.account_of(admin)
