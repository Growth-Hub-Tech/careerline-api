from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.models import LevelName

PathStatus = Literal["active", "completed", "superseded"]


class LearningPathItem(BaseModel):
    """One weakness the test found, and what to do about it."""

    item_id: int
    subskill_id: int
    subskill_name: str
    priority: int = Field(description="1 first")
    kind: Literal["foundation", "gap"] = Field(
        description="foundation: the basics are missing, so it comes first; gap: weak, but "
        "past the basics"
    )
    score_at_start: int = Field(ge=0, le=100, description="The subskill's % on the test")
    objectives: list[str]
    topics: list[str]
    exercises: list[str]
    project: str
    checkpoint: str
    source: Literal["plain", "ai"] = Field(
        description="ai once the AI's plan replaced the plain one"
    )
    done: bool
    done_at: datetime | None


class LearningPathSummary(BaseModel):
    path_id: int
    skill_id: int
    skill_name: str
    test_id: int = Field(description="The test to take again (200 + skill_id)")
    source_result_id: int = Field(description="The result the path was built from")
    current_level: LevelName
    target_level: LevelName
    score_at_start: int
    status: PathStatus
    items_total: int
    items_done: int
    reassess_after: datetime
    ready_to_reassess: bool = Field(
        description="true once reassess_after has passed or every item is done"
    )
    reassessment_result_id: int | None
    reassessment_score: int | None
    score_change: int | None = Field(description="reassessment_score - score_at_start")
    created_at: datetime
    completed_at: datetime | None


class LearningPath(LearningPathSummary):
    items: list[LearningPathItem]


class LearningPathUpdate(BaseModel):
    target_level: LevelName


class LearningPathItemUpdate(BaseModel):
    done: bool


class ProgressPoint(BaseModel):
    result_id: int
    level: LevelName
    percentage_score: int
    completed_at: datetime


class ProgressPath(BaseModel):
    path_id: int
    status: PathStatus
    created_at: datetime
    completed_at: datetime | None
    items_total: int
    items_done: int


class LearningProgress(BaseModel):
    """A skill over time: every finished test and every learning path, oldest first."""

    skill_id: int
    skill_name: str
    results: list[ProgressPoint]
    paths: list[ProgressPath]
    score_change: int | None = Field(description="The latest score minus the first; null with one")
    trend: Literal["improving", "steady", "declining"] | None = Field(
        description="From score_change; null until there are two results"
    )
