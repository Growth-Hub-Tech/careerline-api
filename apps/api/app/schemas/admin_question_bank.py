"""The admin area's question bank (/admin/question-bank/*). Admins see answer keys and rubrics;
candidates never do (they get app/question_bank/formats.public_view)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.models import LevelName
from app.question_bank.validator import RubricCriterion, StructuredField

QuestionStatusName = Literal["ACTIVE", "NEEDS_REVIEW", "RETIRED", "DRAFT"]


class BankFormatOut(BaseModel):
    key: str
    label: str
    enabled: bool
    strategy: str = Field(description="How answers are scored")
    objective: bool = Field(description="Scored without AI at submit")


class BankStatsOut(BaseModel):
    exposures: int
    answered: int
    correct: int
    p_value: float | None
    point_biserial: float | None
    avg_seconds: float | None
    calibrated_difficulty: str | None = Field(
        description="What the answers suggest (from 30 answers on); the author's label stays"
    )
    calibrated_at: datetime | None


class BankQuestionRow(BaseModel):
    question_id: int
    skill_id: int
    skill_name: str
    subskill_id: int
    subskill_name: str
    format: str
    difficulty: LevelName
    status: QuestionStatusName
    source: str
    organisation_id: int | None = Field(description="Set: private to that organisation")
    prompt: str
    current_version: int
    quality_issues: list[str]
    stats: BankStatsOut | None = Field(description="Of the current version")


class BankOptionOut(BaseModel):
    option_id: int
    text: str
    is_correct: bool


class BankVersionOut(BaseModel):
    version_no: int
    digest: str
    created_by: str | None
    created_at: datetime


class BankQuestionDetail(BankQuestionRow):
    options: list[BankOptionOut]
    answer_key: dict[str, Any] | None
    rubric: dict[str, Any] | None
    response_schema: dict[str, Any] | None
    explanation: str | None
    learning_objective: str | None
    generation_meta: dict[str, Any] | None
    versions: list[BankVersionOut]


class BankQuestionUpdate(BaseModel):
    """Changes to a question; each saved change adds a version. Choice questions keep their
    number of options (old answers point at them): write a new question to change it."""

    prompt: str | None = Field(default=None, min_length=5, max_length=4000)
    difficulty: LevelName | None = None
    explanation: str | None = Field(default=None, max_length=2000)
    learning_objective: str | None = Field(default=None, max_length=300)
    options: list[str] | None = Field(default=None, max_length=6)
    correct: list[int] | None = None
    partial_credit: bool | None = None
    accepted: list[str] | None = Field(default=None, max_length=20)
    rubric: list[RubricCriterion] | None = Field(default=None, max_length=12)
    fields: list[StructuredField] | None = Field(default=None, max_length=20)
    language: str | None = Field(default=None, max_length=40)


class BankSkillRow(BaseModel):
    skill_id: int
    skill_name: str
    by_status: dict[str, int]
    by_format: dict[str, int] = Field(description="Active questions per format")
    testable: bool = Field(description="Enough active questions at every level for the test")
    short_levels: dict[str, int] = Field(description="Active questions each short level needs")


class BankFillRequest(BaseModel):
    count: int = Field(ge=1, le=40)
    formats: list[str] = Field(min_length=1, max_length=8)
    levels: list[LevelName] = Field(min_length=1, max_length=4)
    instructions: str | None = Field(default=None, max_length=1000)


class BankFillQueued(BaseModel):
    skill_id: int
    count: int
    job_id: int
    status: Literal["queued"] = "queued"
