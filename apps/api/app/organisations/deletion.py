"""Deleting an organisation: anonymise and close, in one transaction.

Its people stop being members (their own accounts stay), invitations not yet accepted are
withdrawn and their credits returned, its assessments are closed and their public result links
withdrawn, its plan ends, and its name, profile, candidate list and staff roster are replaced
with placeholders. Candidates keep their attempts and results; payments, invoices and the credit
ledger are kept as financial records.
"""

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments import stats as assessment_stats
from app.billing import catalogue, entitlements, subscriptions
from app.core.exceptions import ConflictError
from app.core.logging import get_logger
from app.models.audits import TeamMember
from app.models.models import Learner
from app.models.organisations import OrganisationMember
from app.models.recruiting import Candidate, Invitation
from app.organisations import directory
from app.platform import notifications
from app.schemas.admin_management import OrganisationDeletion

logger = get_logger(__name__)

REMOVED_NAME = "Removed"
REMOVED_EMAIL_DOMAIN = "deleted.invalid"


def placeholder_email(kind: str, row_id: int) -> str:
    """Unique per row, so the per-organisation unique emails still hold."""
    return f"removed-{kind}-{row_id}@{REMOVED_EMAIL_DOMAIN}"


async def _end_memberships(db: AsyncSession, organisation_id: int) -> int:
    members = list(
        await db.scalars(
            select(OrganisationMember).where(OrganisationMember.organisation_id == organisation_id)
        )
    )
    learner_ids = [member.learner_id for member in members]
    if learner_ids:
        await db.execute(
            update(Learner)
            .where(Learner.learner_id.in_(learner_ids))
            .values(account_kind="individual")
        )
    for member in members:
        await db.delete(member)
    return len(members)


async def _withdraw_invitations(db: AsyncSession, organisation_id: int) -> tuple[int, int]:
    pending = list(
        await db.scalars(
            select(Invitation)
            .where(
                Invitation.organisation_id == organisation_id,
                Invitation.status == "sent",
                Invitation.accepted_at.is_(None),
            )
            .with_for_update()
        )
    )
    returned = 0
    now = datetime.now(UTC)
    for row in pending:
        row.status, row.revoked_at = "revoked", now
        returned += await entitlements.release(
            db, organisation_id, catalogue.ORG_INVITATION, entitlements.invitation_key(row.id)
        )
        await notifications.notify(
            db,
            email=row.email,
            kind="revoked",
            title="An invitation was withdrawn",
            body="The organisation that sent this invitation closed its account. Its link no "
            "longer works.",
            invitation_id=row.id,
        )
    return len(pending), returned


async def _anonymise(db: AsyncSession, organisation_id: int) -> None:
    organisation = await directory.get(db, organisation_id)
    now = datetime.now(UTC)
    organisation.name = f"Deleted organisation {organisation_id}"
    organisation.name_normalized = None
    organisation.description = organisation.industry = organisation.size = None
    organisation.website = organisation.contact_email = organisation.country = None
    organisation.suspended_at = organisation.suspended_at or now
    organisation.deleted_at = now
    for candidate in await db.scalars(
        select(Candidate).where(Candidate.organisation_id == organisation_id)
    ):
        candidate.full_name = REMOVED_NAME
        candidate.email = placeholder_email("candidate", candidate.id)
    for person in await db.scalars(
        select(TeamMember).where(TeamMember.organisation_id == organisation_id)
    ):
        person.full_name = REMOVED_NAME
        person.email = placeholder_email("staff", person.id)


async def delete_organisation(db: AsyncSession, organisation_id: int) -> OrganisationDeletion:
    organisation = await directory.get(db, organisation_id, lock=True)
    if organisation.deleted_at is not None:
        raise ConflictError("This organisation is already deleted")
    memberships = await _end_memberships(db, organisation_id)
    withdrawn, returned = await _withdraw_invitations(db, organisation_id)
    closed = await assessment_stats.close_organisation(db, organisation_id)
    plan_cancelled = await subscriptions.end_organisation_plan(db, organisation_id)
    await _anonymise(db, organisation_id)
    await db.flush()
    result = OrganisationDeletion(
        organisation_id=organisation_id,
        memberships_ended=memberships,
        invitations_revoked=withdrawn,
        invitation_credits_returned=returned,
        versions_retired=closed.versions_retired,
        result_links_revoked=closed.result_links_revoked,
        plan_cancelled=plan_cancelled,
    )
    logger.info("organisation_deleted", **result.model_dump())
    return result
