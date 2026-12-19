"""An organisation's profile: creating it with its owner, changing it, and its unique name.

The only module that writes the `organisations` table. Two organisations never share a name:
normalise_organisation_name() is compared under a UNIQUE constraint, so even two sign-ups at the
same moment cannot both take a name; the loser gets 409 organisation_name_taken.
"""

import re
import unicodedata
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing import credits
from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.models.models import Learner
from app.models.organisations import Organisation, OrganisationMember

logger = get_logger(__name__)

NAME_CONSTRAINT = "organisations_name_normalized_key"


class OrganisationNameTakenError(ConflictError):
    code = "organisation_name_taken"


def normalise_organisation_name(name: str) -> str:
    """Unicode NFKC, spaces collapsed and trimmed, case folded: 'ＡＣＭＥ  Ltd' == 'acme ltd'."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", name)).strip().casefold()


def _taken(name: str) -> OrganisationNameTakenError:
    return OrganisationNameTakenError(f"An organisation called {name.strip()!r} already exists")


async def _name_in_use(db: AsyncSession, normalized: str, except_id: int | None = None) -> bool:
    query = select(Organisation.id).where(Organisation.name_normalized == normalized)
    if except_id is not None:
        query = query.where(Organisation.id != except_id)
    return await db.scalar(query) is not None


async def _flush_or_taken(db: AsyncSession, name: str) -> None:
    """Flush in a savepoint: a name taken a moment ago is a 409, never a 500."""
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError as exc:
        if NAME_CONSTRAINT in str(exc.orig):
            raise _taken(name) from exc
        raise


async def create_with_owner(
    db: AsyncSession, owner: Learner, fields: dict[str, Any]
) -> Organisation:
    """A new organisation, with `owner` as its first owner. Runs in the caller's transaction:
    if anything after this fails (the sign-up itself), the organisation is not kept either."""
    name = str(fields["name"]).strip()
    normalized = normalise_organisation_name(name)
    if await _name_in_use(db, normalized):
        raise _taken(name)
    organisation = Organisation(**{**fields, "name": name}, name_normalized=normalized)
    db.add(organisation)
    await _flush_or_taken(db, name)
    db.add(
        OrganisationMember(
            organisation_id=organisation.id, learner_id=owner.learner_id, role="owner"
        )
    )
    owner.account_kind = "organisation"
    await db.flush()
    await credits.starter_grant(db, organisation.id)
    logger.info("organisation_created", organisation_id=organisation.id, owner_id=owner.learner_id)
    return organisation


async def update_profile(db: AsyncSession, organisation_id: int, changes: dict[str, Any]) -> None:
    """Changes only the fields given. A new name must still be unique."""
    organisation = await db.get(Organisation, organisation_id, with_for_update=True)
    if organisation is None:
        raise NotFoundError(f"Organisation {organisation_id} not found")
    if "name" in changes:
        name = str(changes["name"]).strip()
        normalized = normalise_organisation_name(name)
        if await _name_in_use(db, normalized, except_id=organisation_id):
            raise _taken(name)
        changes = {**changes, "name": name}
        organisation.name_normalized = normalized
    for field, value in changes.items():
        setattr(organisation, field, value)
    await _flush_or_taken(db, organisation.name)


async def organisation_names(db: AsyncSession, organisation_ids: set[int]) -> dict[int, str]:
    if not organisation_ids:
        return {}
    rows = await db.execute(
        select(Organisation.id, Organisation.name).where(Organisation.id.in_(organisation_ids))
    )
    return {organisation_id: name for organisation_id, name in rows.all()}


async def get_organisation(db: AsyncSession, organisation_id: int) -> Organisation | None:
    return await db.get(Organisation, organisation_id)
