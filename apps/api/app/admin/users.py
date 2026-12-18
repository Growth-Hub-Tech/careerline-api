"""One person's account as the admin sees it, composed from each domain's owner."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts import directory
from app.billing import credits, payments
from app.learning import paths
from app.models.models import Learner, LearnerStatus
from app.organisations.access import membership_of
from app.organisations.profile import organisation_names
from app.schemas.admin_management import (
    AccountState,
    AdminUser,
    AdminUserDetail,
    AdminUserOrganisation,
)
from app.services import reports

RECENT = 20


def state_of(learner: Learner) -> AccountState:
    if learner.learner_status == LearnerStatus.INACTIVE:
        return "deleted"
    return "suspended" if learner.suspended_at is not None else "active"


def user_out(learner: Learner) -> AdminUser:
    return AdminUser(
        learner_id=learner.learner_id,
        full_name=learner.full_name,
        email=learner.email,
        account_kind=learner.account_kind,
        state=state_of(learner),
        created_at=learner.created_at,
        suspended_at=learner.suspended_at,
    )


async def detail(db: AsyncSession, learner_id: int) -> AdminUserDetail:
    learner = await directory.get(db, learner_id)
    member = await membership_of(db, learner_id)
    organisation = None
    if member is not None:
        names = await organisation_names(db, {member.organisation_id})
        organisation = AdminUserOrganisation(
            organisation_id=member.organisation_id,
            name=names.get(member.organisation_id, ""),
            role=member.role,
        )
    learning = await paths.list_paths(db, learner_id)
    return AdminUserDetail(
        **user_out(learner).model_dump(),
        phone_number=learner.phone_number,
        organisation=organisation,
        results=(await reports.list_results(db, learner_id, RECENT, 0)).items,
        learning_paths=len(learning),
        learning_paths_completed=sum(1 for path in learning if path.status == "completed"),
        credits=await credits.credit_balance(db, learner_id),
        payments=(await payments.list_payments(db, learner_id, RECENT, 0)).items,
    )
