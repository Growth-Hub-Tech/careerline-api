"""What an invitee agrees to before an organisation's assessment, and the record of it.

Each consent has a version: change its wording, change its version, and invitees agree to the
new one. A record keeps the version, the time, a keyed hash of the IP address (never the address
itself) and the browser's user agent.
"""

import hashlib
import hmac
from collections.abc import Iterable

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppError
from app.models.recruiting import InvitationConsent
from app.schemas.org_assessments import ConsentGiven, ConsentRequirement

CONSENT_VERSION = "2026-12-15"


def requirements(organisation: str) -> list[ConsentRequirement]:
    return [
        ConsentRequirement(
            kind="on_behalf",
            version=CONSENT_VERSION,
            text=f"I am taking this assessment at the request of {organisation}, and my result "
            f"for it will be shared with {organisation}.",
        ),
        ConsentRequirement(
            kind="terms",
            version=CONSENT_VERSION,
            text="I accept the CareerLine terms and privacy policy, and I will answer on my own, "
            "without help from other people or tools.",
        ),
        ConsentRequirement(
            kind="monitoring",
            version=CONSENT_VERSION,
            text="I understand that CareerLine records when I start and submit, each answer I "
            "save, my browser and a protected form of my IP address, and shares my answers, "
            f"score and timings with {organisation}. While I take it, CareerLine also records, "
            "as the assessment's settings say: when I leave its tab or window, leave "
            "fullscreen, or copy, cut or paste, with my browser's name and version, operating "
            "system and screen size. If a camera check is required, my browser only checks "
            "that a camera is available: nothing is captured, recorded or sent, and nothing is "
            f"recorded from my microphone. These records are evidence for {organisation} to "
            "review, not proof of anything. Browser monitoring cannot see other devices, "
            "screenshots or other programs, so it is not proctoring. If I cannot meet a "
            "requirement, I can ask for an accommodation before I start.",
        ),
    ]


class ConsentRequiredError(AppError):
    status_code = 422
    code = "consent_required"


def missing(given: Iterable[ConsentGiven]) -> list[str]:
    """The consents not given at their current version."""
    have = {(c.kind, c.version) for c in given}
    return [
        kind for kind in ("on_behalf", "terms", "monitoring") if (kind, CONSENT_VERSION) not in have
    ]


def require_all(given: list[ConsentGiven]) -> None:
    gaps = missing(given)
    if gaps:
        raise ConsentRequiredError(
            "Agree to every statement before you start",
            details={"missing": gaps, "version": CONSENT_VERSION},
        )


def ip_hash(ip: str | None) -> str | None:
    if not ip:
        return None
    key = hashlib.sha256(b"careerline-consent-ip:" + settings.SECRET_KEY.encode()).digest()
    return hmac.new(key, ip.encode(), hashlib.sha256).hexdigest()


async def record(
    db: AsyncSession,
    invitation_id: int,
    learner_id: int,
    given: list[ConsentGiven],
    ip: str | None,
    user_agent: str | None,
) -> None:
    """Keeps each consent given at its current version (once: repeating is fine)."""
    rows = [
        {
            "invitation_id": invitation_id,
            "learner_id": learner_id,
            "kind": c.kind,
            "version": c.version,
            "ip_hash": ip_hash(ip),
            "user_agent": (user_agent or "")[:300] or None,
        }
        for c in {(c.kind, c.version): c for c in given}.values()
        if c.version == CONSENT_VERSION
    ]
    if rows:
        await db.execute(insert(InvitationConsent).values(rows).on_conflict_do_nothing())
