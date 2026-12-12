"""Organisation assessments: building, approving and publishing their versions.

Every function takes the caller's organisation_id and only ever finds that organisation's
assessments: another organisation's id is a 404, never a 403.

A version is draft -> approved -> published -> retired. Only a draft changes (settings and
questions). Editing anything else is clone_version(), which copies it into a new draft, so the
questions a candidate answered, and the results they got, never change afterwards. An assessment
has at most one draft and one published version; publishing retires the one before (invitations
already sent keep their own version).

Generating questions runs as a background job (assessment_generation): the draft shows
generation_status "generating" until it is done, then "idle" (or "failed", with the reason).
Generating replaces the draft's questions.
"""

import random
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.context import AIContext
from app.ai.errors import AIBudgetExceededError, AIUnavailableError
from app.ai.tasks.question_generation import DIFFICULTY_LEVEL
from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.jobs.queue import enqueue
from app.jobs.registry import job
from app.models.assessments import (
    Assessment,
    AssessmentAttempt,
    AssessmentQuestion,
    AssessmentVersion,
)
from app.models.models import Skill
from app.question_bank import generator, selector
from app.schemas.org_assessments import (
    AssessmentCreate,
    AssessmentSettings,
    AssessmentUpdate,
    QuestionIn,
    QuestionOut,
    SkillRef,
    VersionDetail,
    VersionSummary,
)

logger = get_logger(__name__)

GENERATION_JOB = "assessment_generation"
# A generation still "generating" after this long has died with its job: it may start again
GENERATION_STALE_AFTER = timedelta(minutes=15)
# All of one generation's AI calls end within this, under the job runner's handler timeout
GENERATION_AI_SECONDS = 220.0


class VersionLockedError(ConflictError):
    code = "version_locked"


class DraftExistsError(ConflictError):
    code = "draft_exists"


class NotPublishedError(ConflictError):
    code = "not_published"


class IncompleteVersionError(ConflictError):
    code = "incomplete_version"


def _now() -> datetime:
    return datetime.now(UTC)


def _pairs(rows: Any) -> dict[Any, Any]:
    return {key: value for key, value in rows}


async def skill_refs(db: AsyncSession, skill_ids: list[int]) -> list[SkillRef]:
    """The skills in the order given (404 when one does not exist)."""
    rows = _pairs(
        (
            await db.execute(
                select(Skill.skill_id, Skill.skill_name).where(Skill.skill_id.in_(skill_ids))
            )
        ).all()
    )
    missing = [i for i in skill_ids if i not in rows]
    if missing:
        raise NotFoundError(f"Skill {missing[0]} not found")
    return [SkillRef(skill_id=i, skill_name=rows[i]) for i in skill_ids]


async def skill_name_map(db: AsyncSession, skill_ids: set[int]) -> dict[int, str]:
    if not skill_ids:
        return {}
    return _pairs(
        (
            await db.execute(
                select(Skill.skill_id, Skill.skill_name).where(Skill.skill_id.in_(skill_ids))
            )
        ).all()
    )


def settings_of(version: AssessmentVersion) -> AssessmentSettings:
    return AssessmentSettings.model_validate(version.settings)


# ---------- loading, always within the organisation ----------


async def own_assessment(
    db: AsyncSession, organisation_id: int, assessment_id: int, *, lock: bool = False
) -> Assessment:
    query = select(Assessment).where(Assessment.id == assessment_id)
    if lock:
        query = query.with_for_update()
    row = await db.scalar(query)
    if row is None or row.organisation_id != organisation_id:
        raise NotFoundError(f"Assessment {assessment_id} not found")
    return row


async def own_version(
    db: AsyncSession,
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    *,
    lock: bool = False,
) -> AssessmentVersion:
    await own_assessment(db, organisation_id, assessment_id)
    query = select(AssessmentVersion).where(AssessmentVersion.id == version_id)
    if lock:
        query = query.with_for_update()
    row = await db.scalar(query)
    if row is None or row.assessment_id != assessment_id:
        raise NotFoundError(f"VersionDetail {version_id} not found")
    return row


async def _attempt_counts(db: AsyncSession, version_ids: list[int]) -> dict[int, int]:
    if not version_ids:
        return {}
    return _pairs(
        (
            await db.execute(
                select(AssessmentAttempt.version_id, func.count())
                .where(AssessmentAttempt.version_id.in_(version_ids))
                .group_by(AssessmentAttempt.version_id)
            )
        ).all()
    )


async def _question_counts(db: AsyncSession, version_ids: list[int]) -> dict[int, int]:
    if not version_ids:
        return {}
    return _pairs(
        (
            await db.execute(
                select(AssessmentQuestion.version_id, func.count())
                .where(AssessmentQuestion.version_id.in_(version_ids))
                .group_by(AssessmentQuestion.version_id)
            )
        ).all()
    )


async def version_summaries(
    db: AsyncSession, versions: list[AssessmentVersion]
) -> list[VersionSummary]:
    ids = [v.id for v in versions]
    attempts = await _attempt_counts(db, ids)
    questions = await _question_counts(db, ids)
    return [
        VersionSummary(
            version_id=v.id,
            version_no=v.version_no,
            status=v.status,
            question_count=questions.get(v.id, 0),
            attempts=attempts.get(v.id, 0),
            created_at=v.created_at,
            approved_at=v.approved_at,
            published_at=v.published_at,
        )
        for v in versions
    ]


async def versions_of(db: AsyncSession, assessment_ids: list[int]) -> list[AssessmentVersion]:
    if not assessment_ids:
        return []
    return list(
        await db.scalars(
            select(AssessmentVersion)
            .where(AssessmentVersion.assessment_id.in_(assessment_ids))
            .order_by(AssessmentVersion.version_no.desc())
        )
    )


async def list_assessments(
    db: AsyncSession, organisation_id: int, archived: bool, limit: int, offset: int
) -> tuple[list[Assessment], int]:
    where = [Assessment.organisation_id == organisation_id]
    where.append(
        Assessment.archived_at.is_not(None) if archived else Assessment.archived_at.is_(None)
    )
    total = await db.scalar(select(func.count()).select_from(Assessment).where(*where))
    rows = list(
        await db.scalars(
            select(Assessment)
            .where(*where)
            .order_by(Assessment.created_at.desc(), Assessment.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return rows, total or 0


async def _questions(db: AsyncSession, version_id: int) -> list[AssessmentQuestion]:
    return list(
        await db.scalars(
            select(AssessmentQuestion)
            .where(AssessmentQuestion.version_id == version_id)
            .order_by(AssessmentQuestion.position)
        )
    )


def _question_out(q: AssessmentQuestion) -> QuestionOut:
    return QuestionOut(
        question_id=q.id,
        position=q.position,
        source=q.source,
        **QuestionIn.columns_to_fields(q),
    )


async def version_out(db: AsyncSession, version: AssessmentVersion) -> VersionDetail:
    (summary,) = await version_summaries(db, [version])
    settings = settings_of(version)
    return VersionDetail(
        **summary.model_dump(),
        assessment_id=version.assessment_id,
        settings=settings,
        skills=await skill_refs(db, settings.skill_ids),
        generation_status=version.generation_status,
        generation_error=version.generation_error,
        editable=version.status == "draft",
        questions=[_question_out(q) for q in await _questions(db, version.id)],
    )


# ---------- creating and changing ----------


async def create_assessment(
    db: AsyncSession, organisation_id: int, learner_id: int, data: AssessmentCreate
) -> Assessment:
    await skill_refs(db, data.settings.skill_ids)
    row = Assessment(
        organisation_id=organisation_id,
        name=data.name.strip(),
        description=(data.description or "").strip() or None,
        created_by=learner_id,
        created_at=_now(),
    )
    db.add(row)
    await db.flush()
    db.add(
        AssessmentVersion(
            assessment_id=row.id,
            version_no=1,
            status="draft",
            settings=data.settings.model_dump(mode="json"),
            generation_status="idle",
            created_by=learner_id,
            created_at=_now(),
        )
    )
    await db.flush()
    logger.info("assessment_created", assessment_id=row.id, organisation_id=organisation_id)
    return row


async def update_assessment(
    db: AsyncSession, organisation_id: int, assessment_id: int, data: AssessmentUpdate
) -> Assessment:
    row = await own_assessment(db, organisation_id, assessment_id, lock=True)
    if data.name is not None:
        row.name = data.name.strip()
    if "description" in data.model_fields_set:
        row.description = (data.description or "").strip() or None
    await db.flush()
    return row


async def set_archived(
    db: AsyncSession, organisation_id: int, assessment_id: int, archived: bool
) -> Assessment:
    row = await own_assessment(db, organisation_id, assessment_id, lock=True)
    if archived and row.archived_at is None:
        row.archived_at = _now()
    elif not archived:
        row.archived_at = None
    await db.flush()
    return row


async def _has_attempts(db: AsyncSession, version_id: int) -> bool:
    found = await db.scalar(
        select(AssessmentAttempt.id).where(AssessmentAttempt.version_id == version_id).limit(1)
    )
    return found is not None


async def _editable(
    db: AsyncSession, organisation_id: int, assessment_id: int, version_id: int
) -> AssessmentVersion:
    """The draft, locked. Anything else is a 409 version_locked: clone it to change it."""
    version = await own_version(db, organisation_id, assessment_id, version_id, lock=True)
    if version.status != "draft" or await _has_attempts(db, version.id):
        raise VersionLockedError(
            f"VersionDetail {version.version_no} is {version.status}: it can no longer change. "
            "Clone it into a new draft to make changes."
        )
    if version.generation_status == "generating" and not _stale(version):
        raise ConflictError("Questions are being generated for this draft. Wait for them.")
    return version


async def update_settings(
    db: AsyncSession,
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    settings: AssessmentSettings,
) -> AssessmentVersion:
    version = await _editable(db, organisation_id, assessment_id, version_id)
    await skill_refs(db, settings.skill_ids)
    version.settings = settings.model_dump(mode="json")
    await db.flush()
    return version


async def clone_version(
    db: AsyncSession, organisation_id: int, assessment_id: int, version_id: int, learner_id: int
) -> AssessmentVersion:
    await own_assessment(db, organisation_id, assessment_id, lock=True)  # one clone at a time
    source = await own_version(db, organisation_id, assessment_id, version_id)
    draft = await db.scalar(
        select(AssessmentVersion.id).where(
            AssessmentVersion.assessment_id == assessment_id, AssessmentVersion.status == "draft"
        )
    )
    if draft is not None:
        raise DraftExistsError(
            "This assessment already has a draft: change that one",
            details={"version_id": draft},
        )
    number = await db.scalar(
        select(func.max(AssessmentVersion.version_no)).where(
            AssessmentVersion.assessment_id == assessment_id
        )
    )
    row = AssessmentVersion(
        assessment_id=assessment_id,
        version_no=(number or 0) + 1,
        status="draft",
        settings=dict(source.settings),
        generation_status="idle",
        created_by=learner_id,
        created_at=_now(),
    )
    db.add(row)
    await db.flush()
    for q in await _questions(db, source.id):
        db.add(
            AssessmentQuestion(
                version_id=row.id,
                position=q.position,
                skill_id=q.skill_id,
                format=q.format,
                difficulty=q.difficulty,
                prompt=q.prompt,
                options=list(q.options),
                correct=list(q.correct),
                explanation=q.explanation,
                source=q.source,
                answer_key=q.answer_key,
                rubric=q.rubric,
                response_schema=q.response_schema,
                question_version_id=q.question_version_id,
            )
        )
    await db.flush()
    return row


def _check_question_skill(settings: AssessmentSettings, skill_id: int) -> None:
    if skill_id not in settings.skill_ids:
        raise ConflictError(f"Skill {skill_id} is not one of this assessment's skills")


async def add_question(
    db: AsyncSession, organisation_id: int, assessment_id: int, version_id: int, data: QuestionIn
) -> AssessmentQuestion:
    version = await _editable(db, organisation_id, assessment_id, version_id)
    _check_question_skill(settings_of(version), data.skill_id)
    position = await db.scalar(
        select(func.max(AssessmentQuestion.position)).where(
            AssessmentQuestion.version_id == version.id
        )
    )
    row = AssessmentQuestion(
        version_id=version.id, position=(position or 0) + 1, source="manual", **data.to_columns()
    )
    db.add(row)
    await db.flush()
    return row


async def _own_question(db: AsyncSession, version_id: int, question_id: int) -> AssessmentQuestion:
    row = await db.get(AssessmentQuestion, question_id)
    if row is None or row.version_id != version_id:
        raise NotFoundError(f"Question {question_id} not found")
    return row


async def update_question(
    db: AsyncSession,
    organisation_id: int,
    assessment_id: int,
    version_id: int,
    question_id: int,
    data: QuestionIn,
) -> AssessmentQuestion:
    version = await _editable(db, organisation_id, assessment_id, version_id)
    _check_question_skill(settings_of(version), data.skill_id)
    row = await _own_question(db, version.id, question_id)
    for key, value in data.to_columns().items():
        setattr(row, key, value)
    row.source = "manual"
    row.question_version_id = None  # no longer the bank's question
    await db.flush()
    return row


async def delete_question(
    db: AsyncSession, organisation_id: int, assessment_id: int, version_id: int, question_id: int
) -> None:
    version = await _editable(db, organisation_id, assessment_id, version_id)
    row = await _own_question(db, version.id, question_id)
    await db.delete(row)
    await db.flush()
    for position, q in enumerate(await _questions(db, version.id), start=1):
        q.position = position
    await db.flush()


# ---------- generating with AI ----------


def _stale(version: AssessmentVersion) -> bool:
    started = version.generation_started_at
    return version.generation_status == "generating" and (
        started is None or _now() - started > GENERATION_STALE_AFTER
    )


def _split(total: int, parts: int) -> list[int]:
    return [total // parts + (1 if i < total % parts else 0) for i in range(parts)]


def question_plan(settings: AssessmentSettings) -> list[tuple[int, str, str]]:
    """(skill_id, format, difficulty) for every question: skills share the count evenly,
    difficulties follow the mix (largest remainder), formats take turns."""
    count = settings.question_count
    mix = settings.difficulty.model_dump()
    exact = {d: count * pct / 100 for d, pct in mix.items()}
    sizes = {d: int(v) for d, v in exact.items()}
    for d in sorted(exact, key=lambda d: exact[d] - sizes[d], reverse=True)[
        : count - sum(sizes.values())
    ]:
        sizes[d] += 1
    difficulties = [d for d in ("easy", "medium", "hard") for _ in range(sizes[d])]
    plan: list[tuple[int, str, str]] = []
    per_skill = _split(count, len(settings.skill_ids))
    i = 0
    for skill_id, n in zip(settings.skill_ids, per_skill, strict=True):
        for _ in range(n):
            fmt = settings.question_formats[i % len(settings.question_formats)]
            plan.append((skill_id, fmt, difficulties[i]))
            i += 1
    return plan


@dataclass(frozen=True)
class _Written:
    question: QuestionIn
    question_version_id: int | None
    source: str  # ai | manual (a hand-written bank question)


def _from_bank(skill_id: int, picked: selector.Picked) -> _Written:
    schema = picked.response_schema or {}
    return _Written(
        QuestionIn(
            skill_id=skill_id,
            format=picked.format,
            difficulty=picked.difficulty,
            prompt=picked.prompt,
            options=picked.options,
            correct=picked.correct,
            explanation=picked.explanation,
            accepted=list((picked.answer_key or {}).get("accepted") or []),
            rubric=list((picked.rubric or {}).get("criteria") or []),
            fields=list(schema.get("fields") or []),
            language=schema.get("language"),
        ),
        picked.question_version_id,
        "ai" if picked.source in ("ai", "organisation") else "manual",
    )


async def _generate(
    db: AsyncSession,
    skill_id: int,
    settings: AssessmentSettings,
    wanted: list[tuple[str, str]],
    instructions: str | None,
    ctx: AIContext,
    *,
    avoid: tuple[str, ...] = (),
    deadline: float | None = None,
) -> list[_Written]:
    """New AI questions for one skill, written into the bank (private to the organisation)
    by app/question_bank/generator, then turned into version questions. Fewer than asked when
    some fail the checks."""
    assert ctx.organisation_id is not None
    made = await generator.generate(
        db,
        generator.Request(
            skill_id=skill_id,
            cells=[(fmt, DIFFICULTY_LEVEL[d]) for fmt, d in wanted],
            level=settings.expected_level.value,
            created_by=f"organisation:{ctx.organisation_id}",
            organisation_id=ctx.organisation_id,
            assessment_type=settings.assessment_type,
            instructions=instructions,
            avoid=avoid,
        ),
        ctx,
        deadline=deadline,
    )
    allowed = set(settings.question_formats)
    written = []
    for item, version_id in zip(made.items, made.version_ids, strict=True):
        if item.format not in allowed:
            continue
        try:
            question = QuestionIn(
                skill_id=skill_id,
                format=item.format,
                difficulty=selector.LEVEL_DIFFICULTY[item.difficulty],
                prompt=item.prompt,
                options=item.options,
                correct=item.correct,
                explanation=item.explanation,
                accepted=item.accepted,
                rubric=[c.model_dump() for c in item.rubric],
                fields=[f.model_dump() for f in item.fields],
                language=item.language,
            )
        except ValueError:
            continue
        written.append(_Written(question, version_id, "ai"))
    if len(written) < len(wanted):
        logger.info("ai_questions_dropped", skill_id=skill_id, asked=len(wanted), kept=len(written))
    return written


async def start_generation(
    db: AsyncSession, organisation_id: int, assessment_id: int, version_id: int
) -> AssessmentVersion:
    version = await _editable(db, organisation_id, assessment_id, version_id)
    version.generation_status, version.generation_error = "generating", None
    version.generation_started_at = _now()
    await db.flush()
    await enqueue(db, GENERATION_JOB, {"version_id": version.id}, max_attempts=1)
    logger.info("assessment_generation_queued", version_id=version.id)
    return version


@job(GENERATION_JOB)
async def generate_version_questions(session: AsyncSession, payload: dict[str, Any]) -> None:
    version = await session.scalar(
        select(AssessmentVersion)
        .where(AssessmentVersion.id == int(payload["version_id"]))
        .with_for_update()
    )
    if version is None or version.status != "draft" or version.generation_status != "generating":
        return
    settings = settings_of(version)
    plan = question_plan(settings)
    organisation_id = await session.scalar(
        select(Assessment.organisation_id).where(Assessment.id == version.assessment_id)
    )
    ctx = AIContext(
        feature="assessment_generation",
        organisation_id=organisation_id,
        assessment_id=version.assessment_id,
    )
    deadline = time.monotonic() + GENERATION_AI_SECONDS
    rng = random.Random()
    written: list[_Written] = []
    try:
        for skill_id in settings.skill_ids:
            wanted = [(fmt, d) for s, fmt, d in plan if s == skill_id]
            # the bank first; the generator writes only the cells its pool cannot fill
            picked, missing = await selector.assemble(
                session,
                skill_id=skill_id,
                wanted=wanted,
                organisation_id=organisation_id,
                rng=rng,
            )
            written += [_from_bank(skill_id, p) for p in picked]
            if missing:
                written += await _generate(
                    session,
                    skill_id,
                    settings,
                    missing,
                    settings.instructions,
                    ctx,
                    deadline=deadline,
                )
    except (AIUnavailableError, AIBudgetExceededError) as error:
        version.generation_status, version.generation_error = "failed", str(error)[:300]
        logger.warning("assessment_generation_failed", version_id=version.id)
        return
    if not written:
        version.generation_status = "failed"
        version.generation_error = "The AI wrote no usable questions. Try again."
        return
    await session.execute(
        delete(AssessmentQuestion).where(AssessmentQuestion.version_id == version.id)
    )
    for position, w in enumerate(written, start=1):
        session.add(
            AssessmentQuestion(
                version_id=version.id,
                position=position,
                source=w.source,
                question_version_id=w.question_version_id,
                **w.question.to_columns(),
            )
        )
    version.generation_status = "idle"
    version.generation_error = (
        None
        if len(written) == len(plan)
        else f"The AI wrote {len(written)} of {len(plan)} usable questions: add the rest "
        "yourself or generate again."
    )
    logger.info("assessment_generated", version_id=version.id, questions=len(written))


async def regenerate_question(
    db: AsyncSession, organisation_id: int, assessment_id: int, version_id: int, question_id: int
) -> AssessmentQuestion:
    """Asks the AI for one new question like this one (same skill, format and difficulty)."""
    version = await _editable(db, organisation_id, assessment_id, version_id)
    row = await _own_question(db, version.id, question_id)
    settings = settings_of(version)
    others = tuple(q.prompt for q in await _questions(db, version.id))
    ctx = AIContext(
        feature="question_regeneration",
        organisation_id=organisation_id,
        assessment_id=assessment_id,
    )
    written = await _generate(
        db,
        row.skill_id,
        settings,
        [(row.format, row.difficulty)],
        settings.instructions,
        ctx,
        avoid=others,
    )
    if not written:
        raise AIUnavailableError("The AI did not write a usable question. Try again.")
    new = written[0]
    for key, value in new.question.to_columns().items():
        setattr(row, key, value)
    row.source = "ai"
    row.question_version_id = new.question_version_id
    await db.flush()
    return row


# ---------- approving and publishing ----------


async def approve(
    db: AsyncSession, organisation_id: int, assessment_id: int, version_id: int, learner_id: int
) -> AssessmentVersion:
    version = await _editable(db, organisation_id, assessment_id, version_id)
    settings = settings_of(version)
    questions = await _questions(db, version.id)
    if len(questions) != settings.question_count:
        raise IncompleteVersionError(
            f"This draft has {len(questions)} of its {settings.question_count} questions",
            details={"questions": len(questions), "question_count": settings.question_count},
        )
    missing = set(settings.skill_ids) - {q.skill_id for q in questions}
    if missing:
        raise IncompleteVersionError(
            "Every skill needs at least one question", details={"skill_ids": sorted(missing)}
        )
    version.status, version.approved_at, version.approved_by = "approved", _now(), learner_id
    version.generation_error = None
    await db.flush()
    return version


async def publish(
    db: AsyncSession, organisation_id: int, assessment_id: int, version_id: int
) -> AssessmentVersion:
    assessment = await own_assessment(db, organisation_id, assessment_id, lock=True)
    if assessment.archived_at is not None:
        raise ConflictError("This assessment is archived: restore it first")
    version = await own_version(db, organisation_id, assessment_id, version_id, lock=True)
    if version.status == "published":
        return version
    if version.status != "approved":
        raise ConflictError(
            f"Only an approved version can be published (this one is {version.status})"
        )
    current = await db.scalar(
        select(AssessmentVersion).where(
            AssessmentVersion.assessment_id == assessment_id,
            AssessmentVersion.status == "published",
        )
    )
    if current is not None:
        current.status = "retired"
        await db.flush()
    version.status, version.published_at = "published", _now()
    await db.flush()
    logger.info("assessment_published", assessment_id=assessment_id, version_id=version.id)
    return version


async def published_version(
    db: AsyncSession, organisation_id: int, assessment_id: int
) -> tuple[Assessment, AssessmentVersion]:
    """What invitations are sent for: 409 not_published without one."""
    assessment = await own_assessment(db, organisation_id, assessment_id)
    if assessment.archived_at is not None:
        raise ConflictError("This assessment is archived")
    version = await db.scalar(
        select(AssessmentVersion).where(
            AssessmentVersion.assessment_id == assessment_id,
            AssessmentVersion.status == "published",
        )
    )
    if version is None:
        raise NotPublishedError("Publish a version of this assessment before inviting anyone")
    return assessment, version


async def version_facts(
    db: AsyncSession, version_ids: set[int]
) -> dict[int, tuple[Assessment, AssessmentVersion, list[str]]]:
    """For invitation pages: each version's assessment, the version and its skill names."""
    if not version_ids:
        return {}
    rows = (
        await db.execute(
            select(AssessmentVersion, Assessment)
            .join(Assessment, Assessment.id == AssessmentVersion.assessment_id)
            .where(AssessmentVersion.id.in_(version_ids))
        )
    ).all()
    skill_ids = {i for v, _ in rows for i in settings_of(v).skill_ids}
    names = await skill_name_map(db, skill_ids)
    return {v.id: (a, v, [names.get(i, "") for i in settings_of(v).skill_ids]) for v, a in rows}
