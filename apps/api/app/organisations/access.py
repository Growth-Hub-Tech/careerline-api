"""Who an organisation's accounts are and what each role may do: the one place for both.

Role, Permission and ROLE_PERMISSIONS decide what each organisation role may do;
app/core/permissions.py maps every route to one of these permissions. membership_of() is the
only lookup of an account's organisation role.
"""

from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organisations import Organisation, OrganisationMember

# An account's place in its organisation (organisation_id, role), as routes receive it from
# app.api.deps.current_membership. Routes use this name, never the table's model.
Membership = OrganisationMember


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    RECRUITER = "recruiter"
    VIEWER = "viewer"  # sees everything the organisation reads; changes nothing


class Permission(StrEnum):
    ORGANISATION_READ = "organisation.read"
    ORGANISATION_MANAGE = "organisation.manage"  # the organisation's profile
    USERS_READ = "organisation.users.read"
    USERS_MANAGE = "organisation.users.manage"  # add, change and remove admins and recruiters
    OWNERS_MANAGE = "organisation.owners.manage"  # make, demote and remove owners
    TEAM_READ = "organisation.team.read"  # the audit roster (people being tested)
    TEAM_MANAGE = "organisation.team.manage"
    AUDITS_READ = "organisation.audits.read"  # audits, benchmarks, heatmap, targets
    AUDITS_MANAGE = "organisation.audits.manage"
    CANDIDATES_READ = "recruiter.candidates.read"
    CANDIDATES_MANAGE = "recruiter.candidates.manage"
    INVITATIONS_READ = "invitations.read"
    INVITATIONS_MANAGE = "invitations.manage"
    ASSESSMENTS_READ = "organisation.assessments.read"  # assessments, their invitations, results
    ASSESSMENTS_MANAGE = "organisation.assessments.manage"  # build, publish, invite
    BILLING_READ = "organisation.billing.read"  # credits, plan, payments, invoices
    BILLING_MANAGE = "organisation.billing.manage"  # buy credits and plans


ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.OWNER: set(Permission),
    Role.ADMIN: set(Permission) - {Permission.OWNERS_MANAGE},
    Role.RECRUITER: {
        Permission.ORGANISATION_READ,
        Permission.CANDIDATES_READ,
        Permission.CANDIDATES_MANAGE,
        Permission.INVITATIONS_READ,
        Permission.INVITATIONS_MANAGE,
        Permission.ASSESSMENTS_READ,
        Permission.ASSESSMENTS_MANAGE,
    },
    Role.VIEWER: {permission for permission in Permission if permission.endswith(".read")},
}


def role_can(role: str | None, permission: Permission) -> bool:
    try:
        return role is not None and permission in ROLE_PERMISSIONS[Role(role)]
    except ValueError:
        return False


def permissions_for(role: str | None) -> set[Permission]:
    try:
        return set() if role is None else set(ROLE_PERMISSIONS[Role(role)])
    except ValueError:
        return set()


async def membership_of(db: AsyncSession, learner_id: int) -> OrganisationMember | None:
    """The account's organisation role (None: not part of an organisation). One per account."""
    return await db.scalar(
        select(OrganisationMember).where(OrganisationMember.learner_id == learner_id)
    )


async def is_suspended(db: AsyncSession, organisation_id: int) -> bool:
    suspended = await db.scalar(
        select(Organisation.suspended_at).where(Organisation.id == organisation_id)
    )
    return suspended is not None
