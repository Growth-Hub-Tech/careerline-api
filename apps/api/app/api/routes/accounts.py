from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts import account_service
from app.accounts.session_service import CurrentSession
from app.api.deps import current_membership, get_current_session, get_db
from app.core.rate_limit import client_ip
from app.core.responses import EnvelopeRoute, errors
from app.models.models import Learner
from app.organisations.access import Membership, permissions_for
from app.schemas.accounts import (
    Account,
    AccountUpdate,
    ChangePasswordRequest,
    PasswordResetConfirm,
)
from app.schemas.common import Acknowledgement

router = APIRouter(prefix="/accounts", tags=["Accounts"], route_class=EnvelopeRoute)


ACCOUNT_TYPES = {
    "owner": "organisation_admin",
    "admin": "organisation_admin",
    "recruiter": "recruiter",
    "viewer": "organisation_viewer",
}


def account_of(learner: Learner, membership: Membership | None) -> Account:
    role = membership.role if membership else None
    return Account(
        account_id=learner.learner_id,
        full_name=learner.full_name,
        email=learner.email,
        phone=learner.phone_number,
        account_type=ACCOUNT_TYPES.get(role or "", "learner"),
        organisation_id=membership.organisation_id if membership else None,
        organisation_role=role,
        account_kind=learner.account_kind,
        permissions=sorted(permissions_for(role)),
        created_at=learner.created_at,
    )


# MY ACCOUNT: login details and account type (learner, recruiter or organisation admin)
@router.get("/me", response_model=Account, responses=errors(401))
async def get_my_account(
    current: CurrentSession = Depends(get_current_session),
    membership: Membership | None = Depends(current_membership),
):
    return account_of(current.learner, membership)


@router.patch("/me", response_model=Account, responses=errors(401))
async def update_my_account(
    data: AccountUpdate,
    current: CurrentSession = Depends(get_current_session),
    membership: Membership | None = Depends(current_membership),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    learner = current.learner
    changes = data.model_dump(exclude_unset=True)
    if changes.get("full_name"):
        learner.full_name = changes["full_name"]
    if "phone" in changes:
        learner.phone_number = changes["phone"]
    await db.flush()
    return account_of(learner, membership)


@router.post(
    "/me/password",
    response_model=Acknowledgement,
    responses=errors(400, 401, 429),
    description="Needs the current password (400 wrong_password otherwise; 5 wrong tries in 15 "
    "minutes: 429). Signs out every other device; this session stays signed in.",
)
async def change_my_password(
    data: ChangePasswordRequest,
    current: CurrentSession = Depends(get_current_session),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    await account_service.change_password(
        db, current.learner, current.session.id, data.current_password, data.new_password
    )
    return Acknowledgement()


@router.post(
    "/password-reset/confirm",
    response_model=Acknowledgement,
    responses=errors(400, 429),
    description="Sets a new password with the account's email and the reset PIN (1234 for every "
    "account). A wrong PIN or an unknown email is "
    "`invalid_reset_pin` (400). 5 wrong tries for one email (or 20 from one IP address) in 15 "
    "minutes: 429 with Retry-After. Signs out every device.",
)
async def confirm_password_reset(
    data: PasswordResetConfirm,
    request: Request,
    db: AsyncSession = Depends(get_db, scope="function"),
):
    await account_service.reset_password(
        db, str(data.email), data.pin, data.new_password, client_ip(request)
    )
    return Acknowledgement()
