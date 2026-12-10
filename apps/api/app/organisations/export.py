"""What the privacy export and erasure (app/services/privacy.py) need from organisations."""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organisations import Organisation, OrganisationMember


async def memberships(db: AsyncSession, learner_id: int) -> list[tuple[OrganisationMember, str]]:
    """The person's organisation roles, each with the organisation's name."""
    rows = await db.execute(
        select(OrganisationMember, Organisation.name)
        .join(Organisation, Organisation.id == OrganisationMember.organisation_id)
        .where(OrganisationMember.learner_id == learner_id)
    )
    return [(member, name) for member, name in rows.all()]


async def erase_memberships(db: AsyncSession, learner_id: int) -> None:
    """The person leaves every organisation (their account is being deleted)."""
    await db.execute(delete(OrganisationMember).where(OrganisationMember.learner_id == learner_id))
