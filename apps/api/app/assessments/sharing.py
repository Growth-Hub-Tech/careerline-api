"""Sharing a finished result: its number, the public verification and its image.

Every scored result gets a number (SKL-YYYY-NNNNNN) when it is scored: a skill test (v1
signature) and an organisation assessment (v2). It stays private until its owner makes it
public; an organisation result only when its version allows public sharing. Turning a public
result private again revokes it for good, and an upheld disqualification revokes it too.

Verification answers valid, revoked or not_found. A number that was never public answers
not_found, so it never confirms a private result exists. The signature is an HMAC over what
was issued, with a key derived from SECRET_KEY: verification recomputes it, so a changed
record shows signature_valid false.
"""

import hashlib
import hmac
import io
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import Select, exists, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.assessments.adaptive_engine import assessed_level
from app.assessments.builder import settings_of, skill_name_map
from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError
from app.models.assessments import Assessment, AssessmentAttempt, AssessmentVersion, SharedResult
from app.models.history import SkillHistory
from app.models.models import Learner, LevelName, Skill
from app.schemas.results import (
    ResultIntegrity,
    ResultSharing,
    ResultSharingUpdate,
    ResultVerification,
    VerifiedResult,
)

PREFIX = "SKL"
ISSUER = "CareerLine"
ALGORITHM = "HMAC-SHA256"
SCHEME_SKILL_TEST = "v1"
SCHEME_ORG = "v2"
RevokedReason = Literal["owner_withdrew", "disqualified", "admin"]

FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"
IMAGE_SIZE = (1200, 630)  # what link previews use
BACKGROUND = "#0f172a"
AMBER = "#d99a1b"  # amber-500, the brand accent
WHITE = "#ffffff"
MUTED = "#cbd5e1"
FAINT = "#94a3b8"
VALID = "#16a34a"
REVOKED = "#dc2626"


class SharingNotAllowedError(ConflictError):
    code = "sharing_not_allowed"


class ResultRevokedError(ConflictError):
    code = "result_revoked"


def _key() -> bytes:
    return hashlib.sha256(b"careerline-result-signature:" + settings.SECRET_KEY.encode()).digest()


def _hmac(parts: list[str]) -> str:
    return hmac.new(_key(), "|".join(parts).encode(), hashlib.sha256).hexdigest()


def sign(number: str, history: SkillHistory) -> str:
    """v1: a skill test."""
    return _hmac(
        [
            number,
            str(history.learner_id),
            str(history.skill_id),
            history.level.value,
            str(history.score),
            history.recorded_at.astimezone(UTC).isoformat(),
        ]
    )


def sign_org(number: str, attempt: AssessmentAttempt, assessment_id: int) -> str:
    """v2: an organisation assessment."""
    assert attempt.score is not None and attempt.submitted_at is not None
    score = float(attempt.score)
    return _hmac(
        [
            number,
            str(attempt.learner_id),
            str(assessment_id),
            str(attempt.version_id),
            assessed_level(score) or "",
            f"{score:.2f}",
            attempt.submitted_at.astimezone(UTC).isoformat(),
        ]
    )


def verify_url(number: str) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/verify/{number}"


# ---------- issuing ----------


async def _issue(
    db: AsyncSession,
    *,
    column: Literal["attempt_id", "assessment_attempt_id"],
    attempt_id: int,
    learner_id: int,
    year: int,
    scheme: str,
    signer: Callable[[str], str],
) -> SharedResult:
    """The result's row, made once: two issues at once insert one, both read the same row."""
    match = getattr(SharedResult, column) == attempt_id
    found = await db.scalar(select(SharedResult).where(match))
    if found is not None:
        return found
    sequence = await db.scalar(text("SELECT nextval('result_number_seq')"))
    number = f"{PREFIX}-{year}-{sequence:06d}"
    await db.execute(
        insert(SharedResult)
        .values(
            result_number=number,
            learner_id=learner_id,
            signature=signer(number),
            signature_scheme=scheme,
            **{column: attempt_id},
        )
        .on_conflict_do_nothing(index_elements=[column])
    )
    row = await db.scalar(select(SharedResult).where(match))
    assert row is not None
    return row


async def issue_skill_test(db: AsyncSession, history: SkillHistory) -> SharedResult:
    assert history.attempt_id is not None
    return await _issue(
        db,
        column="attempt_id",
        attempt_id=history.attempt_id,
        learner_id=history.learner_id,
        year=history.recorded_at.year,
        scheme=SCHEME_SKILL_TEST,
        signer=lambda number: sign(number, history),
    )


async def issue_org(db: AsyncSession, attempt: AssessmentAttempt) -> SharedResult | None:
    """A scored organisation result's number (None while it has no score)."""
    if attempt.evaluation_status != "scored" or attempt.score is None:
        return None
    assert attempt.submitted_at is not None
    assessment_id = await db.scalar(
        select(AssessmentVersion.assessment_id).where(AssessmentVersion.id == attempt.version_id)
    )
    assert assessment_id is not None
    return await _issue(
        db,
        column="assessment_attempt_id",
        attempt_id=attempt.id,
        learner_id=attempt.learner_id,
        year=attempt.submitted_at.year,
        scheme=SCHEME_ORG,
        signer=lambda number: sign_org(number, attempt, assessment_id),
    )


def _unnumbered_skill_tests() -> Select[tuple[SkillHistory]]:
    return select(SkillHistory).where(
        SkillHistory.attempt_id.is_not(None),
        ~exists().where(SharedResult.attempt_id == SkillHistory.attempt_id),
    )


def _unnumbered_org() -> Select[tuple[AssessmentAttempt]]:
    return select(AssessmentAttempt).where(
        AssessmentAttempt.evaluation_status == "scored",
        AssessmentAttempt.score.is_not(None),
        ~exists().where(SharedResult.assessment_attempt_id == AssessmentAttempt.id),
    )


async def count_unnumbered(db: AsyncSession) -> tuple[int, int]:
    """(skill tests, organisation results) scored without a number: scored before numbers
    were issued at scoring."""
    skill_tests = await db.scalar(
        select(func.count()).select_from(_unnumbered_skill_tests().subquery())
    )
    org = await db.scalar(select(func.count()).select_from(_unnumbered_org().subquery()))
    return skill_tests or 0, org or 0


async def issue_unnumbered(db: AsyncSession, limit: int) -> int:
    """Numbers up to `limit` results that have none (oldest first); how many it numbered."""
    histories = list(
        await db.scalars(_unnumbered_skill_tests().order_by(SkillHistory.recorded_at).limit(limit))
    )
    for history in histories:
        await issue_skill_test(db, history)
    attempts = list(
        await db.scalars(
            _unnumbered_org().order_by(AssessmentAttempt.submitted_at).limit(limit - len(histories))
        )
    )
    for attempt in attempts:
        await issue_org(db, attempt)
    return len(histories) + len(attempts)


# ---------- the owner's controls ----------


def _out(row: SharedResult, result_id: int, image_url: str, can_be_public: bool) -> ResultSharing:
    return ResultSharing(
        result_id=result_id,
        result_number=row.result_number,
        is_public=row.is_public,
        show_score=row.show_score,
        verify_url=verify_url(row.result_number),
        image_url=image_url,
        can_be_public=can_be_public,
        revoked_at=row.revoked_at,
        revoked_reason=row.revoked_reason,
    )


def _revoke(row: SharedResult, reason: RevokedReason) -> None:
    row.is_public = False
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        row.revoked_reason = reason


def _apply(row: SharedResult, data: ResultSharingUpdate, can_be_public: bool) -> None:
    """Making it public needs permission and no revocation; turning a public result private
    revokes it for good (anyone who checks the number sees it was withdrawn)."""
    if data.is_public and not row.is_public:
        if row.revoked_at is not None:
            raise ResultRevokedError("This result was withdrawn and cannot be made public again")
        if not can_be_public:
            raise SharingNotAllowedError("The organisation does not allow sharing this result")
        row.is_public = True
        row.first_public_at = row.first_public_at or datetime.now(UTC)
    elif data.is_public is False and row.is_public:
        _revoke(row, "owner_withdrew")
    if data.show_score is not None:
        row.show_score = data.show_score
    row.updated_at = datetime.now(UTC)


async def _history(db: AsyncSession, attempt_id: int, learner_id: int) -> SkillHistory:
    row = await db.scalar(
        select(SkillHistory).where(
            SkillHistory.attempt_id == attempt_id, SkillHistory.learner_id == learner_id
        )
    )
    if row is None:
        raise NotFoundError(f"Result {attempt_id} not found")
    return row


async def sharing(
    db: AsyncSession, attempt_id: int, learner_id: int, image_url: str
) -> ResultSharing:
    row = await issue_skill_test(db, await _history(db, attempt_id, learner_id))
    return _out(row, attempt_id, image_url, True)


async def update_sharing(
    db: AsyncSession, attempt_id: int, learner_id: int, data: ResultSharingUpdate, image_url: str
) -> ResultSharing:
    row = await issue_skill_test(db, await _history(db, attempt_id, learner_id))
    _apply(row, data, True)
    await db.flush()
    return _out(row, attempt_id, image_url, True)


async def _org_result(
    db: AsyncSession, attempt_id: int, learner_id: int
) -> tuple[SharedResult, bool]:
    """The candidate's own scored result and whether its version allows sharing."""
    found = (
        await db.execute(
            select(AssessmentAttempt, AssessmentVersion)
            .join(AssessmentVersion, AssessmentVersion.id == AssessmentAttempt.version_id)
            .where(AssessmentAttempt.id == attempt_id, AssessmentAttempt.learner_id == learner_id)
        )
    ).first()
    if found is None:
        raise NotFoundError(f"Result {attempt_id} not found")
    attempt, version = found
    row = await issue_org(db, attempt)
    if row is None:
        raise ConflictError("This result has no score yet, so it has no number")
    return row, settings_of(version).allow_public_sharing


async def org_sharing(
    db: AsyncSession, attempt_id: int, learner_id: int, image_url: str
) -> ResultSharing:
    row, allowed = await _org_result(db, attempt_id, learner_id)
    return _out(row, attempt_id, image_url, allowed)


async def update_org_sharing(
    db: AsyncSession, attempt_id: int, learner_id: int, data: ResultSharingUpdate, image_url: str
) -> ResultSharing:
    row, allowed = await _org_result(db, attempt_id, learner_id)
    _apply(row, data, allowed)
    await db.flush()
    return _out(row, attempt_id, image_url, allowed)


async def after_integrity_review(db: AsyncSession, attempt: AssessmentAttempt) -> None:
    """An upheld disqualification revokes the result; a later decision that clears it lifts
    only that revocation (one the candidate made stays)."""
    row = await db.scalar(
        select(SharedResult).where(SharedResult.assessment_attempt_id == attempt.id)
    )
    if row is None:
        return
    if attempt.integrity_status == "disqualified":
        _revoke(row, "disqualified")
    elif row.revoked_reason == "disqualified":
        # a result that was public before the disqualification is public again
        row.revoked_at = row.revoked_reason = None
        row.is_public = row.first_public_at is not None
    await db.flush()


# ---------- public verification ----------


async def verify(db: AsyncSession, number: str) -> VerifiedResult:
    """The first verification (skill tests only); kept for one release."""
    found = (
        await db.execute(
            select(SharedResult, SkillHistory, Learner.full_name, Skill.skill_name)
            .join(SkillHistory, SkillHistory.attempt_id == SharedResult.attempt_id)
            .join(Learner, Learner.learner_id == SharedResult.learner_id)
            .join(Skill, Skill.skill_id == SkillHistory.skill_id)
            .where(SharedResult.result_number == number.strip().upper())
        )
    ).first()
    if found is None or not found[0].is_public:
        raise NotFoundError("No public result has this number")
    row, history, name, skill = found
    return VerifiedResult(
        result_number=row.result_number,
        holder_name=name,
        skill_name=skill,
        level=LevelName(history.level.value),
        percentage_score=float(history.score) if row.show_score else None,
        completed_at=history.recorded_at,
        signature_valid=hmac.compare_digest(row.signature, sign(row.result_number, history)),
    )


def _integrity(row: SharedResult, expected: str) -> ResultIntegrity:
    return ResultIntegrity(
        signature_valid=hmac.compare_digest(row.signature, expected),
        algorithm=ALGORITHM,
        scheme=row.signature_scheme,
        issued_at=row.created_at,
    )


async def _verified_skill_test(db: AsyncSession, row: SharedResult) -> ResultVerification:
    found = (
        await db.execute(
            select(SkillHistory, Learner.full_name, Skill.skill_name)
            .join(Learner, Learner.learner_id == SkillHistory.learner_id)
            .join(Skill, Skill.skill_id == SkillHistory.skill_id)
            .where(SkillHistory.attempt_id == row.attempt_id)
        )
    ).first()
    assert found is not None
    history, name, skill = found
    return ResultVerification(
        status="valid",
        result_number=row.result_number,
        holder_name=name,
        assessment_title=f"{skill} skill test",
        skills=[skill],
        assessed_level=LevelName(history.level.value),
        percentage_score=float(history.score) if row.show_score else None,
        completed_at=history.recorded_at,
        integrity=_integrity(row, sign(row.result_number, history)),
    )


async def _verified_org(db: AsyncSession, row: SharedResult) -> ResultVerification:
    found = (
        await db.execute(
            select(AssessmentAttempt, AssessmentVersion, Assessment, Learner.full_name)
            .join(AssessmentVersion, AssessmentVersion.id == AssessmentAttempt.version_id)
            .join(Assessment, Assessment.id == AssessmentVersion.assessment_id)
            .join(Learner, Learner.learner_id == AssessmentAttempt.learner_id)
            .where(AssessmentAttempt.id == row.assessment_attempt_id)
        )
    ).first()
    assert found is not None
    attempt, version, assessment, name = found
    skill_ids = settings_of(version).skill_ids
    names = await skill_name_map(db, set(skill_ids))
    score = float(attempt.score) if attempt.score is not None else None
    level = assessed_level(score)
    return ResultVerification(
        status="valid",
        result_number=row.result_number,
        holder_name=name,
        assessment_title=assessment.name,
        version_no=version.version_no,
        skills=[names.get(i, "") for i in skill_ids],
        assessed_level=LevelName(level) if level else None,
        percentage_score=score if row.show_score else None,
        completed_at=attempt.submitted_at,
        integrity=_integrity(row, sign_org(row.result_number, attempt, assessment.id)),
    )


async def verify_number(db: AsyncSession, number: str) -> ResultVerification:
    """valid: public now; revoked: withdrawn (no details); not_found: no such number, or one
    that was never public."""
    cleaned = number.strip().upper()
    row = await db.scalar(select(SharedResult).where(SharedResult.result_number == cleaned))
    if row is None or row.first_public_at is None:
        return ResultVerification(status="not_found", result_number=cleaned)
    if row.revoked_at is not None or not row.is_public:
        return ResultVerification(
            status="revoked", result_number=row.result_number, revoked_at=row.revoked_at
        )
    if row.attempt_id is not None:
        return await _verified_skill_test(db, row)
    return await _verified_org(db, row)


# ---------- the image ----------


@dataclass(frozen=True)
class Card:
    holder: str
    title: str
    level: str | None
    score: float | None
    number: str
    completed_at: datetime
    revoked: bool


def _font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(
        str(FONTS / ("Inter-Bold.ttf" if bold else "Inter-Regular.ttf")), size
    )


def render(card: Card) -> bytes:
    """A 1200x630 PNG in the brand's colours and font (Inter, OFL), with the number, the
    verification address and a mark that says whether the result stands."""
    canvas = Image.new("RGB", IMAGE_SIZE, BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, IMAGE_SIZE[0], 14), fill=AMBER)
    draw.text((80, 64), f"{ISSUER} verified result", font=_font(32, bold=True), fill=AMBER)
    mark, colour = ("Withdrawn", REVOKED) if card.revoked else ("Verified", VALID)
    draw.rounded_rectangle((930, 56, 1120, 108), radius=26, fill=colour)
    draw.text((1025, 82), mark, font=_font(26, bold=True), fill=WHITE, anchor="mm")
    draw.text((80, 150), card.holder, font=_font(60, bold=True), fill=WHITE)
    draw.text((80, 245), card.title[:60], font=_font(40), fill=MUTED)
    if card.level:
        draw.text((80, 330), f"Level: {card.level.title()}", font=_font(52, bold=True), fill=WHITE)
    if card.score is not None:
        draw.text((80, 410), f"Score: {card.score:g}%", font=_font(36), fill=MUTED)
    draw.text(
        (80, 515),
        f"{card.number}  ·  {card.completed_at:%d %b %Y}",
        font=_font(28, bold=True),
        fill=FAINT,
    )
    draw.text((80, 560), verify_url(card.number), font=_font(24), fill=FAINT)
    out = io.BytesIO()
    canvas.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _filename(row: SharedResult) -> str:
    return f"careerline-{row.result_number.lower()}.png"


async def image(db: AsyncSession, attempt_id: int, learner_id: int) -> tuple[bytes, str]:
    history = await _history(db, attempt_id, learner_id)
    row = await issue_skill_test(db, history)
    name = await db.scalar(select(Learner.full_name).where(Learner.learner_id == learner_id))
    skill = await db.scalar(select(Skill.skill_name).where(Skill.skill_id == history.skill_id))
    card = Card(
        holder=name or "",
        title=f"{skill or ''} skill test",
        level=history.level.value,
        score=float(history.score) if row.show_score else None,
        number=row.result_number,
        completed_at=history.recorded_at,
        revoked=row.revoked_at is not None,
    )
    return render(card), _filename(row)


async def org_image(db: AsyncSession, attempt_id: int, learner_id: int) -> tuple[bytes, str]:
    row, _ = await _org_result(db, attempt_id, learner_id)
    verified = await _verified_org(db, row)
    assert verified.completed_at is not None
    card = Card(
        holder=verified.holder_name or "",
        title=verified.assessment_title or "",
        level=verified.assessed_level.value if verified.assessed_level else None,
        score=verified.percentage_score,
        number=row.result_number,
        completed_at=verified.completed_at,
        revoked=row.revoked_at is not None,
    )
    return render(card), _filename(row)


async def revoke_organisation_results(db: AsyncSession, organisation_id: int) -> int:
    """Withdraw every verifiable link to this organisation's assessment results (its account is
    being deleted). Anyone who checks a number sees it was withdrawn by CareerLine."""
    rows = await db.scalars(
        select(SharedResult)
        .join(AssessmentAttempt, AssessmentAttempt.id == SharedResult.assessment_attempt_id)
        .join(AssessmentVersion, AssessmentVersion.id == AssessmentAttempt.version_id)
        .join(Assessment, Assessment.id == AssessmentVersion.assessment_id)
        .where(Assessment.organisation_id == organisation_id, SharedResult.revoked_at.is_(None))
        .with_for_update(of=SharedResult)
    )
    revoked = 0
    for row in rows:
        _revoke(row, "admin")
        revoked += 1
    await db.flush()
    return revoked
