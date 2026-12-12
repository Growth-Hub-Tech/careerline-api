"""Writing new questions into the bank.

The workflow, step by step:
1. requirements: the skill, the expected level, the organisation's instructions;
2. competencies: the skill's stored ones, or (none yet) the assessment_generation task's,
   stored for next time;
3-5. counts, difficulty spread and formats: the caller's cells, one (format, level) per
   question (the organisation builder works them out from its settings, the admin from a form);
6. the question_generation task writes the questions;
7. each is validated (validator.BankItem, then the quality rules);
8. duplicates of the skill's questions, or of each other, are dropped (text, then embeddings
   when an embedding model is set up);
9. the question_validation task checks keys and rubrics; flagged questions are dropped;
10. the rest are stored: question, options, version 1, embedding, and how they were made
    (task, prompt version, model, usage id);
11-12. organisation questions stay private to that organisation; platform questions wait as
   DRAFT until an admin approves them.

Nothing that fails a step is repaired; the result says how many were dropped and why.
"""

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import gateway
from app.ai.context import AIContext
from app.ai.errors import AIBudgetExceededError, AIOutputRejectedError, AIUnavailableError
from app.core.logging import get_logger
from app.models.models import (
    LevelName,
    Option,
    Question,
    QuestionStatus,
    Skill,
    Subskill,
)
from app.models.question_bank import Competency, QuestionEmbedding
from app.question_bank import validator, versions
from app.question_bank.scoring import normalise
from app.question_bank.validator import BankItem

logger = get_logger(__name__)

AVOID_LIMIT = 60  # existing prompts shown to the AI so it does not repeat them


@dataclass(frozen=True)
class Request:
    skill_id: int
    cells: list[tuple[str, str]]  # (format, level) per question wanted
    level: str  # the level the role expects
    created_by: str
    organisation_id: int | None = None
    assessment_type: str = "skill_check"
    instructions: str | None = None
    avoid: tuple[str, ...] = ()


@dataclass
class Generated:
    items: list[BankItem] = field(default_factory=list)  # kept, in the order asked
    question_ids: list[int | None] = field(default_factory=list)  # None: not stored
    version_ids: list[int | None] = field(default_factory=list)
    dropped: Counter[str] = field(default_factory=Counter)
    reviewed: bool = False


async def _competencies(
    db: AsyncSession,
    skill: Skill,
    subskills: list[Subskill],
    req: Request,
    ctx: AIContext,
    deadline: float | None,
) -> list[Competency]:
    stored = list(await db.scalars(select(Competency).where(Competency.skill_id == skill.skill_id)))
    if stored:
        return stored
    try:
        result = await gateway.run_task(
            "assessment_generation",
            {
                "skill_name": skill.skill_name,
                "level": req.level,
                "subskills": [s.subskill_name for s in subskills],
                "requirements": req.instructions,
            },
            ctx,
            deadline=deadline,
        )
    except (AIUnavailableError, AIOutputRejectedError):
        return []  # the questions can still be written without a blueprint
    by_name = {s.subskill_name.casefold(): s.subskill_id for s in subskills}
    rows = []
    seen: set[str] = set()
    for c in result.output.competencies:
        if c.name.casefold() in seen:
            continue
        seen.add(c.name.casefold())
        row = Competency(
            skill_id=skill.skill_id,
            subskill_id=by_name.get((c.subskill or "").casefold()),
            name=c.name,
            learning_objective=c.learning_objective,
            source="ai",
        )
        db.add(row)
        rows.append(row)
    await db.flush()
    return rows


async def _existing(
    db: AsyncSession, skill_id: int, organisation_id: int | None
) -> tuple[list[str], list[int]]:
    """(prompts, latest version ids) of the skill's questions this request must not repeat."""
    scope: ColumnElement[bool] = Question.organisation_id.is_(None)
    if organisation_id is not None:
        scope = or_(scope, Question.organisation_id == organisation_id)
    rows = await db.execute(
        select(Question.question_id, Question.question_text)
        .join(Subskill, Subskill.subskill_id == Question.subskill_id)
        .where(Subskill.skill_id == skill_id, Question.status != QuestionStatus.RETIRED, scope)
        .order_by(Question.question_id.desc())
    )
    pairs = rows.all()
    latest = await versions.latest(db, [qid for qid, _ in pairs])
    return [text for _, text in pairs], [v.id for v in latest.values()]


async def _vectors(
    db: AsyncSession, items: list[BankItem], existing_version_ids: list[int], ctx: AIContext
) -> tuple[str, list[list[float]], list[list[float]]] | None:
    """(model, the items' vectors, the skill's stored vectors of that model); None when no
    embedding model answers (duplicates are then found by text only)."""
    try:
        model, vectors = await gateway.embed_with_model(
            [validator.embedding_text(i) for i in items], ctx
        )
    except (AIUnavailableError, AIBudgetExceededError):
        return None
    stored = []
    if existing_version_ids:
        stored = [
            list(v)
            for v in await db.scalars(
                select(QuestionEmbedding.vector).where(
                    QuestionEmbedding.question_version_id.in_(existing_version_ids),
                    QuestionEmbedding.model == model,
                )
            )
        ]
    return model, vectors, stored


async def generate(
    db: AsyncSession, req: Request, ctx: AIContext, *, deadline: float | None = None
) -> Generated:
    """Steps 1-12 for one skill. Raises the gateway's errors when the questions cannot be
    written at all (no provider, budget reached); later steps that fail only drop questions
    or skip a check, and say so in the result."""
    skill = await db.get(Skill, req.skill_id)
    if skill is None:
        raise ValueError(f"skill {req.skill_id} does not exist")
    subskills = list(
        await db.scalars(
            select(Subskill).where(Subskill.skill_id == req.skill_id).order_by(Subskill.subskill_id)
        )
    )
    competencies = await _competencies(db, skill, subskills, req, ctx, deadline)
    prompts, version_ids = await _existing(db, req.skill_id, req.organisation_id)

    result = await gateway.run_task(
        "question_generation",
        {
            "skill_name": skill.skill_name,
            "level": req.level,
            "assessment_type": req.assessment_type,
            "plan": [{"format": f, "difficulty": d} for f, d in req.cells],
            "subskills": [s.subskill_name for s in subskills],
            "competencies": [c.name for c in competencies][:20],
            "instructions": req.instructions,
            "avoid": [*req.avoid, *prompts][:AVOID_LIMIT],
        },
        ctx,
        deadline=deadline,
    )
    out = Generated()
    out.dropped["invalid"] = result.output.dropped
    items = list(result.output.questions)

    kept = []
    for item in items:
        if validator.blocking(validator.check_item(item)):
            out.dropped["quality"] += 1
        else:
            kept.append(item)

    embedded = await _vectors(db, kept, version_ids, ctx) if kept else None
    drop = validator.duplicates(
        kept,
        {normalise(p) for p in prompts},
        embedded[1] if embedded else None,
        embedded[2] if embedded else (),
    )
    out.dropped["duplicate"] += len(drop)
    vectors = [v for i, v in enumerate(embedded[1]) if i not in drop] if embedded else None
    kept = [item for i, item in enumerate(kept) if i not in drop]

    try:
        flagged = await validator.ai_review(kept, skill.skill_name, ctx, deadline=deadline)
        out.reviewed = True
    except (AIUnavailableError, AIBudgetExceededError, AIOutputRejectedError):
        flagged = set()  # unchecked questions still go to a person: org drafts, admin DRAFT
        logger.warning("question_review_skipped", skill_id=req.skill_id)
    out.dropped["flagged"] += len(flagged)
    if vectors is not None:
        vectors = [v for i, v in enumerate(vectors) if i not in flagged]
    kept = [item for i, item in enumerate(kept) if i not in flagged]

    meta = {
        "task": "question_generation",
        "prompt_version": result.prompt_version,
        "provider": result.provider,
        "model": result.model,
        "usage_id": result.usage_id,
        "reviewed": out.reviewed,
        "created_by": req.created_by,
    }
    by_name = {s.subskill_name.casefold(): s.subskill_id for s in subskills}
    competency_of = {c.name.casefold(): c.id for c in competencies} | {
        (c.learning_objective or "").casefold(): c.id for c in competencies if c.learning_objective
    }
    for i, item in enumerate(kept):
        out.items.append(item)
        subskill_id = by_name.get((item.subskill or "").casefold()) or (
            subskills[0].subskill_id if subskills else None
        )
        if subskill_id is None:  # a skill without subskills: kept by the caller only
            out.question_ids.append(None)
            out.version_ids.append(None)
            continue
        question = await store(
            db,
            item,
            subskill_id=subskill_id,
            organisation_id=req.organisation_id,
            source="organisation" if req.organisation_id else "ai",
            status=QuestionStatus.ACTIVE if req.organisation_id else QuestionStatus.DRAFT,
            generation_meta=meta,
            competency_id=competency_of.get((item.learning_objective or "").casefold()),
            created_by=req.created_by,
        )
        version = await versions.snapshot(db, question, created_by=req.created_by)
        if embedded is not None and vectors is not None:
            db.add(
                QuestionEmbedding(
                    question_version_id=version.id, model=embedded[0], vector=vectors[i]
                )
            )
        out.question_ids.append(question.question_id)
        out.version_ids.append(version.id)
    await db.flush()
    logger.info(
        "bank_questions_generated",
        skill_id=req.skill_id,
        asked=len(req.cells),
        kept=len(out.items),
        dropped=dict(out.dropped),
    )
    return out


async def store(
    db: AsyncSession,
    item: BankItem,
    *,
    subskill_id: int,
    organisation_id: int | None,
    source: str,
    status: QuestionStatus,
    generation_meta: dict[str, Any] | None = None,
    competency_id: int | None = None,
    created_by: str | None = None,
) -> Question:
    """One checked item as a bank question with its options (no version yet: the caller
    snapshots it)."""
    issues = validator.check_item(item)
    question = Question(
        subskill_id=subskill_id,
        question_text=item.prompt,
        difficulty_level=LevelName(item.difficulty),
        status=status,
        quality_issues=[i.code for i in issues],
        format=item.format,
        competency_id=competency_id,
        learning_objective=item.learning_objective,
        response_schema=item.response_schema(),
        answer_key=item.answer_key(),
        rubric=item.stored_rubric(),
        explanation=item.explanation,
        source=source,
        organisation_id=organisation_id,
        generation_meta=generation_meta,
    )
    db.add(question)
    await db.flush()
    for index, text in enumerate(item.options):
        db.add(
            Option(
                question_id=question.question_id, option_text=text, is_correct=index in item.correct
            )
        )
    await db.flush()
    return question
