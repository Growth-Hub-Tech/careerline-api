"""Learning paths: built when a skill test ends, followed by the learner, closed by the next test.

after_test runs in the transaction that saves the result: it closes the person's active path in
that skill (the new test is its reassessment) and builds a new one from the new test's
weaknesses. Running it twice for one test changes nothing (source_attempt_id is unique).
"""

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.learning import planning
from app.learning.planning import Weakness
from app.models.history import SkillHistory
from app.models.learning import LearningPath, LearningPathItem
from app.models.models import LevelName, Skill, Subskill
from app.schemas.learning import LearningPath as LearningPathOut
from app.schemas.learning import LearningPathItem as LearningPathItemOut
from app.schemas.learning import (
    LearningPathSummary,
    LearningProgress,
    ProgressPath,
    ProgressPoint,
)
from app.services.test_catalogue import TEST_ID_OFFSET


def _now() -> datetime:
    return datetime.now(UTC)


async def _active(
    db: AsyncSession, learner_id: int, skill_id: int, lock: bool = False
) -> LearningPath | None:
    query = select(LearningPath).where(
        LearningPath.learner_id == learner_id,
        LearningPath.skill_id == skill_id,
        LearningPath.status == "active",
    )
    if lock:
        query = query.with_for_update()
    return await db.scalar(query)


async def _counts(db: AsyncSession, path_ids: Sequence[int]) -> dict[int, tuple[int, int]]:
    """(done, total) per path."""
    if not path_ids:
        return {}
    rows = await db.execute(
        select(
            LearningPathItem.path_id,
            func.count(LearningPathItem.done_at),
            func.count(LearningPathItem.id),
        )
        .where(LearningPathItem.path_id.in_(path_ids))
        .group_by(LearningPathItem.path_id)
    )
    return {path_id: (done, total) for path_id, done, total in rows.tuples().all()}


async def after_test(
    db: AsyncSession,
    *,
    learner_id: int,
    skill_id: int,
    attempt_id: int,
    level: LevelName,
    score: int,
    weaknesses: list[Weakness],
) -> int | None:
    """Close the active path (this test reassesses it) and build the next; the new path's id,
    or None when the test found no weakness."""
    existing = await db.scalar(
        select(LearningPath.id).where(LearningPath.source_attempt_id == attempt_id)
    )
    if existing is not None:
        return existing

    now = _now()
    active = await _active(db, learner_id, skill_id, lock=True)
    if active is not None:
        done, total = (await _counts(db, [active.id])).get(active.id, (0, 0))
        active.status = planning.status_after_reassessment(done, total)
        active.reassessment_attempt_id = attempt_id
        active.reassessment_score = score
        active.completed_at = now
        await db.flush()  # the one-active index must see it closed before the new path

    if not weaknesses:
        return None
    target = planning.next_level(level)
    path = LearningPath(
        learner_id=learner_id,
        skill_id=skill_id,
        source_attempt_id=attempt_id,
        current_level=level,
        target_level=target,
        score_at_start=score,
        status="active",
        reassess_after=planning.reassess_after(now),
        created_at=now,
    )
    db.add(path)
    await db.flush()
    for item in planning.plan_items(weaknesses, target):
        db.add(
            LearningPathItem(
                path_id=path.id,
                subskill_id=item.subskill_id,
                priority=item.priority,
                kind=item.kind,
                score_at_start=item.score_at_start,
                objectives=item.objectives,
                topics=item.topics,
                exercises=item.exercises,
                project=item.project,
                checkpoint=item.checkpoint,
            )
        )
    await db.flush()
    return path.id


async def path_id_for_result(db: AsyncSession, attempt_id: int) -> int | None:
    return await db.scalar(
        select(LearningPath.id).where(LearningPath.source_attempt_id == attempt_id)
    )


async def path_for_ai(
    db: AsyncSession, attempt_id: int
) -> tuple[LearningPath, dict[int, LearningPathItem]] | None:
    """The path built from this test and its items by subskill, for the AI job."""
    path = await db.scalar(select(LearningPath).where(LearningPath.source_attempt_id == attempt_id))
    if path is None:
        return None
    items = (
        await db.scalars(select(LearningPathItem).where(LearningPathItem.path_id == path.id))
    ).all()
    return path, {item.subskill_id: item for item in items}


def _summary(
    path: LearningPath, skill_name: str, counts: tuple[int, int], now: datetime
) -> LearningPathSummary:
    done, total = counts
    change = (
        path.reassessment_score - path.score_at_start
        if path.reassessment_score is not None
        else None
    )
    return LearningPathSummary(
        path_id=path.id,
        skill_id=path.skill_id,
        skill_name=skill_name,
        test_id=TEST_ID_OFFSET + path.skill_id,
        source_result_id=path.source_attempt_id,
        current_level=path.current_level,
        target_level=path.target_level,
        score_at_start=path.score_at_start,
        status=path.status,
        items_total=total,
        items_done=done,
        reassess_after=path.reassess_after,
        ready_to_reassess=path.status == "active"
        and planning.ready_to_reassess(now, path.reassess_after, done, total),
        reassessment_result_id=path.reassessment_attempt_id,
        reassessment_score=path.reassessment_score,
        score_change=change,
        created_at=path.created_at,
        completed_at=path.completed_at,
    )


async def list_paths(db: AsyncSession, learner_id: int) -> list[LearningPathSummary]:
    """Every path of the person: active ones first, then the newest."""
    rows = (
        (
            await db.execute(
                select(LearningPath, Skill.skill_name)
                .join(Skill, Skill.skill_id == LearningPath.skill_id)
                .where(LearningPath.learner_id == learner_id)
                .order_by((LearningPath.status != "active"), LearningPath.created_at.desc())
            )
        )
        .tuples()
        .all()
    )
    counts = await _counts(db, [path.id for path, _ in rows])
    now = _now()
    return [_summary(path, name, counts.get(path.id, (0, 0)), now) for path, name in rows]


async def _own(db: AsyncSession, path_id: int, learner_id: int, lock: bool = False) -> LearningPath:
    query = select(LearningPath).where(
        LearningPath.id == path_id, LearningPath.learner_id == learner_id
    )
    if lock:
        query = query.with_for_update()
    path = await db.scalar(query)
    if path is None:
        raise NotFoundError("No learning path of yours with this id")
    return path


async def get_path(db: AsyncSession, path_id: int, learner_id: int) -> LearningPathOut:
    path = await _own(db, path_id, learner_id)
    skill_name = await db.scalar(select(Skill.skill_name).where(Skill.skill_id == path.skill_id))
    rows = (
        (
            await db.execute(
                select(LearningPathItem, Subskill.subskill_name)
                .join(Subskill, Subskill.subskill_id == LearningPathItem.subskill_id)
                .where(LearningPathItem.path_id == path.id)
                .order_by(LearningPathItem.priority)
            )
        )
        .tuples()
        .all()
    )
    done = sum(1 for item, _ in rows if item.done_at is not None)
    summary = _summary(path, skill_name or "", (done, len(rows)), _now())
    return LearningPathOut(
        **summary.model_dump(),
        items=[
            LearningPathItemOut(
                item_id=item.id,
                subskill_id=item.subskill_id,
                subskill_name=name,
                priority=item.priority,
                kind=item.kind,
                score_at_start=item.score_at_start,
                objectives=list(item.objectives),
                topics=list(item.topics),
                exercises=list(item.exercises),
                project=item.project,
                checkpoint=item.checkpoint,
                source=item.source,
                done=item.done_at is not None,
                done_at=item.done_at,
            )
            for item, name in rows
        ],
    )


async def set_target(
    db: AsyncSession, path_id: int, learner_id: int, target: LevelName
) -> LearningPathOut:
    path = await _own(db, path_id, learner_id, lock=True)
    path.target_level = target
    await db.flush()
    return await get_path(db, path_id, learner_id)


async def set_item_done(
    db: AsyncSession, path_id: int, item_id: int, learner_id: int, done: bool
) -> LearningPathOut:
    """Marking an item done twice keeps its first done_at."""
    await _own(db, path_id, learner_id, lock=True)
    item = await db.scalar(
        select(LearningPathItem).where(
            LearningPathItem.id == item_id, LearningPathItem.path_id == path_id
        )
    )
    if item is None:
        raise NotFoundError("No item with this id in the learning path")
    if done and item.done_at is None:
        item.done_at = _now()
    elif not done:
        item.done_at = None
    await db.flush()
    return await get_path(db, path_id, learner_id)


async def progress(db: AsyncSession, learner_id: int, skill_id: int) -> LearningProgress:
    """The skill over time, from the skill history (one entry per finished test)."""
    skill_name = await db.scalar(select(Skill.skill_name).where(Skill.skill_id == skill_id))
    if skill_name is None:
        raise NotFoundError("No skill with this id")
    history = (
        await db.scalars(
            select(SkillHistory)
            .where(SkillHistory.learner_id == learner_id, SkillHistory.skill_id == skill_id)
            .order_by(SkillHistory.recorded_at, SkillHistory.id)
        )
    ).all()
    paths = (
        await db.scalars(
            select(LearningPath)
            .where(LearningPath.learner_id == learner_id, LearningPath.skill_id == skill_id)
            .order_by(LearningPath.created_at)
        )
    ).all()
    counts = await _counts(db, [p.id for p in paths])
    change = history[-1].score - history[0].score if len(history) > 1 else None
    return LearningProgress(
        skill_id=skill_id,
        skill_name=skill_name,
        results=[
            ProgressPoint(
                result_id=h.attempt_id,
                level=LevelName(h.level.value),
                percentage_score=h.score,
                completed_at=h.recorded_at,
            )
            for h in history
        ],
        paths=[
            ProgressPath(
                path_id=p.id,
                status=p.status,
                created_at=p.created_at,
                completed_at=p.completed_at,
                items_total=counts.get(p.id, (0, 0))[1],
                items_done=counts.get(p.id, (0, 0))[0],
            )
            for p in paths
        ],
        score_change=change,
        trend=planning.trend(change),
    )
