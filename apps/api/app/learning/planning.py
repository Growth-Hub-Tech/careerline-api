"""The rules of a learning path, as pure functions (no database), so tests can replay them."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.models.models import LevelName

# A weak subskill under this score (%) is missing its basics: it is a foundation item, first
FOUNDATION_SCORE = 40
# When a path suggests testing again, counted from its creation
REASSESS_AFTER_DAYS = 14

LEVEL_ORDER: tuple[LevelName, ...] = tuple(LevelName)


@dataclass(frozen=True)
class Weakness:
    subskill_id: int
    subskill_name: str
    score: float


@dataclass(frozen=True)
class PlannedItem:
    subskill_id: int
    priority: int
    kind: str
    score_at_start: int
    objectives: list[str]
    topics: list[str]
    exercises: list[str]
    project: str
    checkpoint: str


def next_level(level: LevelName) -> LevelName:
    """The level after this one; the top level stays the top."""
    index = LEVEL_ORDER.index(level)
    return LEVEL_ORDER[min(index + 1, len(LEVEL_ORDER) - 1)]


def item_kind(score: float) -> str:
    return "foundation" if score < FOUNDATION_SCORE else "gap"


def plain_content(subskill_name: str, kind: str, target: LevelName) -> dict[str, list[str] | str]:
    """Content usable before (or without) the AI's: named after the weakness itself."""
    level = target.value.lower()
    basics = kind == "foundation"
    return {
        "objectives": [
            f"Explain the core ideas of {subskill_name} in your own words"
            if basics
            else f"Apply {subskill_name} confidently at {level} level",
        ],
        "topics": [f"{subskill_name}: fundamentals" if basics else f"{subskill_name} in practice"],
        "exercises": [f"Answer ten practice questions on {subskill_name} and review every miss"],
        "project": f"Build a small piece of work that relies on {subskill_name}",
        "checkpoint": f"You can solve {subskill_name} questions without looking anything up",
    }


def plan_items(weaknesses: list[Weakness], target: LevelName) -> list[PlannedItem]:
    """One item per weakness: foundations first, then the lowest score first."""
    ordered = sorted(weaknesses, key=lambda w: (item_kind(w.score) != "foundation", w.score))
    items = []
    for priority, weakness in enumerate(ordered, start=1):
        kind = item_kind(weakness.score)
        content = plain_content(weakness.subskill_name, kind, target)
        items.append(
            PlannedItem(
                subskill_id=weakness.subskill_id,
                priority=priority,
                kind=kind,
                score_at_start=round(weakness.score),
                objectives=list(content["objectives"]),
                topics=list(content["topics"]),
                exercises=list(content["exercises"]),
                project=str(content["project"]),
                checkpoint=str(content["checkpoint"]),
            )
        )
    return items


def reassess_after(created_at: datetime) -> datetime:
    return created_at + timedelta(days=REASSESS_AFTER_DAYS)


def ready_to_reassess(now: datetime, due: datetime, done: int, total: int) -> bool:
    return now >= due or (total > 0 and done == total)


def status_after_reassessment(done: int, total: int) -> str:
    """A path a new test closes: completed when every item was done, otherwise superseded."""
    return "completed" if total > 0 and done == total else "superseded"


def trend(score_change: int | None) -> str | None:
    if score_change is None:
        return None
    return "improving" if score_change > 0 else "declining" if score_change < 0 else "steady"
