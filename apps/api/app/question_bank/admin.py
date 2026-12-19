"""The admin area's question bank: list, view, edit (a new version each time), approve,
retire, and fill a skill's pool with the generator (a background job). Every change is in the
audit log."""

import time
from collections import Counter
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.context import AIContext
from app.ai.errors import AIBudgetExceededError, AIUnavailableError
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.logging import get_logger
from app.jobs.queue import enqueue
from app.jobs.registry import PermanentJobError, job
from app.models.models import LevelName, Option, Question, QuestionStatus, Skill, Subskill
from app.models.question_bank import QuestionStats, QuestionVersion
from app.platform import audit_log
from app.question_bank import (
    formats,
    generator,
    question_quality,
    question_repo,
    validator,
    versions,
)
from app.question_bank.validator import BankItem
from app.schemas.admin_question_bank import (
    BankFillRequest,
    BankOptionOut,
    BankQuestionDetail,
    BankQuestionRow,
    BankQuestionUpdate,
    BankSkillRow,
    BankStatsOut,
    BankVersionOut,
)

logger = get_logger(__name__)

FILL_JOB = "question_bank_fill"
FILL_AI_SECONDS = 220.0  # under the job runner's 240 s handler timeout


class Actor:
    def __init__(self, admin_id: int, ip: str | None):
        self.admin_id, self.ip = admin_id, ip

    @property
    def label(self) -> str:
        return f"admin:{self.admin_id}"


async def _audit(
    db: AsyncSession, actor: Actor, action: str, question_id: int, details: dict[str, Any]
) -> None:
    await audit_log.record(
        db,
        action=action,
        actor_kind="admin",
        actor_id=actor.admin_id,
        target_type="question",
        target_id=question_id,
        ip=actor.ip,
        details=details,
    )


def _stats(row: QuestionStats | None) -> BankStatsOut | None:
    if row is None:
        return None
    return BankStatsOut(
        exposures=row.exposures,
        answered=row.answered,
        correct=row.correct,
        p_value=float(row.p_value) if row.p_value is not None else None,
        point_biserial=float(row.point_biserial) if row.point_biserial is not None else None,
        avg_seconds=float(row.avg_seconds) if row.avg_seconds is not None else None,
        calibrated_difficulty=row.calibrated_difficulty,
        calibrated_at=row.calibrated_at,
    )


def _base_query():
    current = (
        select(QuestionVersion.id, QuestionVersion.question_id, QuestionVersion.version_no)
    ).subquery()
    return (
        select(Question, Skill.skill_id, Skill.skill_name, Subskill.subskill_name, QuestionStats)
        .join(Subskill, Subskill.subskill_id == Question.subskill_id)
        .join(Skill, Skill.skill_id == Subskill.skill_id)
        .outerjoin(
            current,
            (current.c.question_id == Question.question_id)
            & (current.c.version_no == Question.current_version),
        )
        .outerjoin(QuestionStats, QuestionStats.question_version_id == current.c.id)
    )


def _row(q: Question, skill_id: int, skill_name: str, subskill_name: str, stats) -> dict:
    return {
        "question_id": q.question_id,
        "skill_id": skill_id,
        "skill_name": skill_name,
        "subskill_id": q.subskill_id,
        "subskill_name": subskill_name,
        "format": q.format,
        "difficulty": q.difficulty_level,
        "status": q.status.value,
        "source": q.source,
        "organisation_id": q.organisation_id,
        "prompt": q.question_text,
        "current_version": q.current_version,
        "quality_issues": list(q.quality_issues or []),
        "stats": _stats(stats),
    }


async def list_questions(
    db: AsyncSession,
    *,
    skill_id: int | None,
    fmt: str | None,
    status: str | None,
    source: str | None,
    search: str | None,
    limit: int,
    offset: int,
) -> tuple[list[BankQuestionRow], int]:
    query = _base_query()
    if skill_id is not None:
        query = query.where(Skill.skill_id == skill_id)
    if fmt:
        query = query.where(Question.format == fmt)
    if status:
        query = query.where(Question.status == QuestionStatus(status))
    if source:
        query = query.where(Question.source == source)
    if search:
        query = query.where(Question.question_text.ilike(f"%{search.strip()}%"))
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await db.execute(query.order_by(Question.question_id.desc()).limit(limit).offset(offset))
    return [BankQuestionRow(**_row(*r)) for r in rows.all()], total


async def _owned(db: AsyncSession, question_id: int, *, lock: bool = False) -> Question:
    query = select(Question).where(Question.question_id == question_id)
    question = await db.scalar(query.with_for_update() if lock else query)
    if question is None:
        raise NotFoundError(f"Question {question_id} not found")
    return question


async def get_question(db: AsyncSession, question_id: int) -> BankQuestionDetail:
    found = (await db.execute(_base_query().where(Question.question_id == question_id))).first()
    if found is None:
        raise NotFoundError(f"Question {question_id} not found")
    question = found[0]
    options = (
        await db.scalars(
            select(Option).where(Option.question_id == question_id).order_by(Option.option_id)
        )
    ).all()
    history = (
        await db.scalars(
            select(QuestionVersion)
            .where(QuestionVersion.question_id == question_id)
            .order_by(QuestionVersion.version_no.desc())
        )
    ).all()
    return BankQuestionDetail(
        **_row(*found),
        options=[
            BankOptionOut(option_id=o.option_id, text=o.option_text, is_correct=bool(o.is_correct))
            for o in options
        ],
        answer_key=question.answer_key,
        rubric=question.rubric,
        response_schema=question.response_schema,
        explanation=question.explanation,
        learning_objective=question.learning_objective,
        generation_meta=question.generation_meta,
        versions=[
            BankVersionOut(
                version_no=v.version_no,
                digest=v.digest,
                created_by=v.created_by,
                created_at=v.created_at,
            )
            for v in history
        ],
    )


def _item_of(question: Question, options: list[Option]) -> dict[str, Any]:
    rubric = (question.rubric or {}).get("criteria") or []
    schema = question.response_schema or {}
    return {
        "format": question.format,
        "difficulty": question.difficulty_level.value,
        "prompt": question.question_text,
        "options": [o.option_text for o in options],
        "correct": [i for i, o in enumerate(options) if o.is_correct],
        "partial_credit": bool((question.answer_key or {}).get("partial_credit")),
        "accepted": list((question.answer_key or {}).get("accepted") or []),
        "rubric": rubric,
        "fields": schema.get("fields") or [],
        "language": schema.get("language"),
        "explanation": question.explanation,
        "learning_objective": question.learning_objective,
    }


async def update_question(
    db: AsyncSession, actor: Actor, question_id: int, data: BankQuestionUpdate
) -> BankQuestionDetail:
    question = await _owned(db, question_id, lock=True)
    options = list(
        (
            await db.scalars(
                select(Option).where(Option.question_id == question_id).order_by(Option.option_id)
            )
        ).all()
    )
    changes = data.model_dump(exclude_unset=True)
    if changes.get("difficulty") is not None:
        changes["difficulty"] = LevelName(changes["difficulty"]).value
    if "options" in changes and len(changes["options"] or []) != len(options):
        raise ConflictError(
            "A question keeps its number of options (earlier answers point at them): "
            "write a new question instead"
        )
    try:
        item = BankItem.model_validate(_item_of(question, options) | changes)
    except ValueError as error:
        raise BadRequestError(str(error).splitlines()[-1][:300]) from error
    # the content as it was keeps a version of its own, even if it never had one
    before = (await versions.snapshot(db, question, created_by=actor.label)).version_no
    question.question_text = item.prompt
    question.difficulty_level = LevelName(item.difficulty)
    question.explanation = item.explanation
    question.learning_objective = item.learning_objective
    question.answer_key = item.answer_key()
    question.rubric = item.stored_rubric()
    question.response_schema = item.response_schema()
    for index, option in enumerate(options):
        option.option_text = item.options[index]
        option.is_correct = index in item.correct
    issues = validator.check_item(item)
    question.quality_issues = [i.code for i in issues]
    if validator.blocking(issues) and question.status == QuestionStatus.ACTIVE:
        question.status = QuestionStatus.NEEDS_REVIEW
    await db.flush()
    version = await versions.snapshot(db, question, created_by=actor.label)
    if version.version_no != before:
        await _audit(
            db,
            actor,
            "question.edited",
            question_id,
            {"version_before": before, "version_after": version.version_no},
        )
    return await get_question(db, question_id)


async def approve(db: AsyncSession, actor: Actor, question_id: int) -> BankQuestionDetail:
    question = await _owned(db, question_id, lock=True)
    if question.status == QuestionStatus.ACTIVE:
        return await get_question(db, question_id)
    options = list(
        (
            await db.scalars(
                select(Option).where(Option.question_id == question_id).order_by(Option.option_id)
            )
        ).all()
    )
    try:
        item = BankItem.model_validate(_item_of(question, options))
    except ValueError as error:
        raise ConflictError(f"Question {question_id} is broken: fix it before approving") from error
    stuck = [
        i.code
        for i in validator.check_item(item)
        if i.severity == question_quality.Severity.BLOCK
        and i.code not in question_quality.APPROVABLE
    ]
    if stuck:
        raise ConflictError(f"Question {question_id} cannot be approved: {', '.join(stuck)}")
    before = question.status.value
    question.status = QuestionStatus.ACTIVE
    await versions.snapshot(db, question, created_by=actor.label)
    await _audit(db, actor, "question.approved", question_id, {"before": before})
    return await get_question(db, question_id)


async def retire(db: AsyncSession, actor: Actor, question_id: int) -> BankQuestionDetail:
    question = await _owned(db, question_id, lock=True)
    if question.status != QuestionStatus.RETIRED:
        before = question.status.value
        question.status = QuestionStatus.RETIRED
        await db.flush()
        await _audit(db, actor, "question.retired", question_id, {"before": before})
    return await get_question(db, question_id)


async def skills_overview(db: AsyncSession) -> list[BankSkillRow]:
    status_rows = await db.execute(
        select(Subskill.skill_id, Question.status, func.count())
        .join(Subskill, Subskill.subskill_id == Question.subskill_id)
        .group_by(Subskill.skill_id, Question.status)
    )
    format_rows = await db.execute(
        select(Subskill.skill_id, Question.format, func.count())
        .join(Subskill, Subskill.subskill_id == Question.subskill_id)
        .where(Question.status == QuestionStatus.ACTIVE)
        .group_by(Subskill.skill_id, Question.format)
    )
    by_status: dict[int, Counter[str]] = {}
    for skill_id, status, n in status_rows.all():
        by_status.setdefault(skill_id, Counter())[status.value] = n
    by_format: dict[int, Counter[str]] = {}
    for skill_id, fmt, n in format_rows.all():
        by_format.setdefault(skill_id, Counter())[fmt] = n
    counts = await question_repo.active_counts(db)
    minimum = question_quality.MIN_ACTIVE_QUESTIONS_PER_LEVEL
    skills = (
        await db.execute(select(Skill.skill_id, Skill.skill_name).order_by(Skill.skill_name))
    ).all()
    out = []
    for skill_id, name in skills:
        testable, short = question_quality.skill_readiness(counts.get(skill_id, {}), minimum)
        out.append(
            BankSkillRow(
                skill_id=skill_id,
                skill_name=name,
                by_status=dict(by_status.get(skill_id, {})),
                by_format=dict(by_format.get(skill_id, {})),
                testable=testable,
                short_levels=short,
            )
        )
    return out


async def queue_fill(db: AsyncSession, actor: Actor, skill_id: int, data: BankFillRequest) -> int:
    if await db.get(Skill, skill_id) is None:
        raise NotFoundError(f"Skill {skill_id} not found")
    unknown = [f for f in data.formats if f not in formats.ENABLED]
    if unknown:
        raise BadRequestError(f"These formats are not available: {', '.join(unknown)}")
    cells = [
        (data.formats[i % len(data.formats)], data.levels[i % len(data.levels)].value)
        for i in range(data.count)
    ]
    job_id = await enqueue(
        db,
        FILL_JOB,
        {
            "skill_id": skill_id,
            "cells": cells,
            "instructions": data.instructions,
            "admin_id": actor.admin_id,
        },
        max_attempts=1,  # AI calls cost money: a failed fill is started again by a person
    )
    await audit_log.record(
        db,
        action="question_bank.fill_queued",
        actor_kind="admin",
        actor_id=actor.admin_id,
        target_type="skill",
        target_id=skill_id,
        ip=actor.ip,
        details={"count": data.count, "formats": data.formats, "job_id": job_id},
    )
    return job_id


@job(FILL_JOB)
async def fill_pool(session: AsyncSession, payload: dict[str, Any]) -> None:
    """Writes DRAFT platform questions for one skill; an admin approves them."""
    try:
        skill_id = int(payload["skill_id"])
        cells = [(str(f), str(level)) for f, level in payload["cells"]]
    except (KeyError, TypeError, ValueError) as error:
        raise PermanentJobError(
            f"question_bank_fill needs a skill and cells: {payload!r}"
        ) from error
    levels = sorted({level for _, level in cells}, key=list(validator.LEVELS).index)
    try:
        made = await generator.generate(
            session,
            generator.Request(
                skill_id=skill_id,
                cells=cells,
                level=levels[-1],
                created_by=f"admin:{payload.get('admin_id')}",
                instructions=payload.get("instructions"),
            ),
            AIContext(feature="question_bank_fill"),
            deadline=time.monotonic() + FILL_AI_SECONDS,
        )
    except (AIUnavailableError, AIBudgetExceededError) as error:
        logger.warning("question_bank_fill_failed", skill_id=skill_id, error=str(error)[:200])
        return
    logger.info(
        "question_bank_filled",
        skill_id=skill_id,
        stored=sum(1 for q in made.question_ids if q is not None),
        dropped=dict(made.dropped),
    )
