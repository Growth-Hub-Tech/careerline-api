"""Sharing a finished skill test: its result number, the public verification and its image.

A result gets a number (SKL-YYYY-NNNNNN) the first time its owner opens sharing. It stays
private until the owner makes it public; only then does the verification page show it (anyone
else, and a private result, gets 404 not_found, so a number never confirms a private result
exists). The signature is an HMAC over what was issued, with a key derived from SECRET_KEY:
verification recomputes it, so a changed record shows signature_valid false.
"""

import hashlib
import hmac
import io
from datetime import UTC, datetime

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.models.assessments import SharedResult
from app.models.history import SkillHistory
from app.models.models import Learner, LevelName, Skill
from app.schemas.results import ResultSharing, ResultSharingUpdate, VerifiedResult

PREFIX = "SKL"


def _key() -> bytes:
    return hashlib.sha256(b"careerline-result-signature:" + settings.SECRET_KEY.encode()).digest()


def sign(number: str, history: SkillHistory) -> str:
    message = "|".join(
        [
            number,
            str(history.learner_id),
            str(history.skill_id),
            history.level.value,
            str(history.score),
            history.recorded_at.astimezone(UTC).isoformat(),
        ]
    )
    return hmac.new(_key(), message.encode(), hashlib.sha256).hexdigest()


def verify_url(number: str) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/verify/{number}"


async def _history(db: AsyncSession, attempt_id: int, learner_id: int) -> SkillHistory:
    row = await db.scalar(
        select(SkillHistory).where(
            SkillHistory.attempt_id == attempt_id, SkillHistory.learner_id == learner_id
        )
    )
    if row is None:
        raise NotFoundError(f"Result {attempt_id} not found")
    return row


async def _shared(db: AsyncSession, history: SkillHistory) -> SharedResult:
    found = await db.scalar(
        select(SharedResult).where(SharedResult.attempt_id == history.attempt_id)
    )
    if found is not None:
        return found
    sequence = await db.scalar(text("SELECT nextval('result_number_seq')"))
    number = f"{PREFIX}-{history.recorded_at.year}-{sequence:06d}"
    # two first opens at once: one insert wins, both read the same row
    await db.execute(
        insert(SharedResult)
        .values(
            result_number=number,
            attempt_id=history.attempt_id,
            learner_id=history.learner_id,
            signature=sign(number, history),
        )
        .on_conflict_do_nothing(index_elements=["attempt_id"])
    )
    row = await db.scalar(select(SharedResult).where(SharedResult.attempt_id == history.attempt_id))
    assert row is not None
    return row


def _out(row: SharedResult, image_url: str) -> ResultSharing:
    return ResultSharing(
        result_id=row.attempt_id,
        result_number=row.result_number,
        is_public=row.is_public,
        show_score=row.show_score,
        verify_url=verify_url(row.result_number),
        image_url=image_url,
    )


async def sharing(
    db: AsyncSession, attempt_id: int, learner_id: int, image_url: str
) -> ResultSharing:
    row = await _shared(db, await _history(db, attempt_id, learner_id))
    return _out(row, image_url)


async def update_sharing(
    db: AsyncSession, attempt_id: int, learner_id: int, data: ResultSharingUpdate, image_url: str
) -> ResultSharing:
    row = await _shared(db, await _history(db, attempt_id, learner_id))
    if data.is_public is not None:
        row.is_public = data.is_public
    if data.show_score is not None:
        row.show_score = data.show_score
    row.updated_at = datetime.now(UTC)
    await db.flush()
    return _out(row, image_url)


async def verify(db: AsyncSession, number: str) -> VerifiedResult:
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


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size=size)


async def image(db: AsyncSession, attempt_id: int, learner_id: int) -> tuple[bytes, str]:
    """A 1200x630 PNG (the size link previews use) of the result, with its number."""
    history = await _history(db, attempt_id, learner_id)
    row = await _shared(db, history)
    name = await db.scalar(select(Learner.full_name).where(Learner.learner_id == learner_id))
    skill = await db.scalar(select(Skill.skill_name).where(Skill.skill_id == history.skill_id))

    canvas = Image.new("RGB", (1200, 630), "#0f172a")
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, 1200, 14), fill="#f59e0b")
    draw.text((80, 70), "CareerLine verified skill result", font=_font(34), fill="#f59e0b")
    draw.text((80, 150), name or "", font=_font(60), fill="#ffffff")
    draw.text((80, 245), skill or "", font=_font(46), fill="#cbd5e1")
    draw.text((80, 335), f"Level: {history.level.value.title()}", font=_font(56), fill="#ffffff")
    if row.show_score:
        draw.text((80, 415), f"Score: {history.score}%", font=_font(40), fill="#cbd5e1")
    draw.text(
        (80, 520),
        f"{row.result_number}  -  {history.recorded_at:%d %b %Y}",
        font=_font(30),
        fill="#94a3b8",
    )
    draw.text((80, 565), verify_url(row.result_number), font=_font(26), fill="#94a3b8")
    out = io.BytesIO()
    canvas.save(out, format="PNG", optimize=True)
    return out.getvalue(), f"careerline-{row.result_number.lower()}.png"
