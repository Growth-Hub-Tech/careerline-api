"""Organisation assessments: the builder, invitations to them, taking them and their results."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.schemas.common import LevelName

QuestionFormat = Literal["single_choice", "multiple_choice", "true_false"]
Difficulty = Literal["easy", "medium", "hard"]
AssessmentType = Literal["screening", "skills_check", "certification", "practice"]
VersionStatus = Literal["draft", "approved", "published", "retired"]
GenerationStatus = Literal["idle", "generating", "failed"]

MAX_QUESTIONS = 60
MAX_SKILLS = 8


class DifficultyMix(BaseModel):
    """Share of questions per difficulty, in %; adds up to 100."""

    easy: int = Field(default=30, ge=0, le=100)
    medium: int = Field(default=50, ge=0, le=100)
    hard: int = Field(default=20, ge=0, le=100)

    @model_validator(mode="after")
    def _adds_up(self):
        if self.easy + self.medium + self.hard != 100:
            raise ValueError("easy, medium and hard must add up to 100")
        return self


class AssessmentSettings(BaseModel):
    """What a version asks. Every field is fixed once the version is approved."""

    skill_ids: list[int] = Field(min_length=1, max_length=MAX_SKILLS)
    expected_level: LevelName = LevelName.MID
    assessment_type: AssessmentType = "skills_check"
    question_formats: list[QuestionFormat] = Field(
        default_factory=lambda: list[QuestionFormat](["single_choice"]), min_length=1
    )
    question_count: int = Field(default=20, ge=1, le=MAX_QUESTIONS)
    difficulty: DifficultyMix = Field(default_factory=DifficultyMix)
    time_limit_minutes: int = Field(default=30, ge=5, le=240)
    passing_score: int = Field(default=60, ge=0, le=100, description="% of questions right")
    instructions: str | None = Field(
        default=None, max_length=2000, description="Extra guidance for the question writer"
    )
    invitation_deadline: datetime | None = Field(
        default=None, description="Invitations expire at this time at the latest"
    )
    available_from: datetime | None = None
    available_until: datetime | None = None

    @model_validator(mode="after")
    def _clean(self):
        if len(set(self.skill_ids)) != len(self.skill_ids):
            raise ValueError("skill_ids must not repeat")
        if len(set(self.question_formats)) != len(self.question_formats):
            raise ValueError("question_formats must not repeat")
        if (
            self.available_from is not None
            and self.available_until is not None
            and self.available_until <= self.available_from
        ):
            raise ValueError("available_until must be after available_from")
        return self


class AssessmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    settings: AssessmentSettings


class AssessmentUpdate(BaseModel):
    """Name and description only: they do not change what candidates answer."""

    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)


class SkillRef(BaseModel):
    skill_id: int
    skill_name: str


class QuestionIn(BaseModel):
    skill_id: int
    format: QuestionFormat
    difficulty: Difficulty
    prompt: str = Field(min_length=1, max_length=2000)
    options: list[str] = Field(min_length=2, max_length=6)
    correct: list[int] = Field(min_length=1, description="indexes into options")
    explanation: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _valid(self):
        options = [o.strip() for o in self.options]
        if any(not o or len(o) > 500 for o in options):
            raise ValueError("every option needs 1-500 characters")
        if len({o.lower() for o in options}) != len(options):
            raise ValueError("options must differ")
        if len(set(self.correct)) != len(self.correct) or any(
            i < 0 or i >= len(options) for i in self.correct
        ):
            raise ValueError("correct must name options by their index, once each")
        if self.format == "true_false" and [o.lower() for o in options] != ["true", "false"]:
            raise ValueError("a true_false question has the options True and False")
        if self.format in ("single_choice", "true_false") and len(self.correct) != 1:
            raise ValueError(f"a {self.format} question has exactly one correct option")
        if self.format == "multiple_choice" and len(self.correct) == len(options):
            raise ValueError("a multiple_choice question needs at least one wrong option")
        self.options = options
        self.prompt = self.prompt.strip()
        return self


class QuestionOut(QuestionIn):
    """A question with its answer key: only the organisation sees this."""

    question_id: int
    position: int
    source: Literal["ai", "manual"]


class VersionSummary(BaseModel):
    version_id: int
    version_no: int
    status: VersionStatus
    question_count: int
    attempts: int
    created_at: datetime
    approved_at: datetime | None
    published_at: datetime | None


class VersionDetail(VersionSummary):
    assessment_id: int
    settings: AssessmentSettings
    skills: list[SkillRef]
    generation_status: GenerationStatus
    generation_error: str | None
    editable: bool = Field(description="Only a draft changes; edit others with clone")
    questions: list[QuestionOut]


class OrgAssessmentSummary(BaseModel):
    assessment_id: int
    name: str
    description: str | None
    created_at: datetime
    archived: bool
    published_version_id: int | None
    latest_version: VersionSummary
    invited: int
    completed: int


class OrgAssessmentDetail(OrgAssessmentSummary):
    versions: list[VersionSummary]


class AssessmentInvite(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)


class AssessmentInvitationCreate(AssessmentInvite):
    message: str | None = Field(default=None, max_length=1000)
    expires_in_days: int = Field(default=7, ge=1, le=30)


class BulkInvitationCreate(BaseModel):
    invitations: list[AssessmentInvite] = Field(min_length=1, max_length=500)
    message: str | None = Field(default=None, max_length=1000)
    expires_in_days: int = Field(default=7, ge=1, le=30)


class BulkInvitationRow(BaseModel):
    row: int = Field(description="1 for the first person sent")
    email: str
    status: Literal["sent", "skipped"]
    invitation_id: int | None = None
    invite_url: str | None = None
    reason: str | None = None


class BulkInvitationResult(BaseModel):
    sent: int
    skipped: int
    rows: list[BulkInvitationRow]


# ---------- taking an assessment ----------


class AttemptQuestion(BaseModel):
    """What the candidate sees: never the answer key."""

    question_id: int
    position: int
    skill_id: int
    format: QuestionFormat
    prompt: str
    options: list[str]


class SkillScore(BaseModel):
    skill_id: int
    skill_name: str
    correct: int
    total: int
    percentage: float


class AssessmentAttemptState(BaseModel):
    attempt_id: int
    assessment_name: str
    organisation_name: str
    status: Literal["in_progress", "submitted"]
    started_at: datetime
    expires_at: datetime
    submitted_at: datetime | None
    ended_by: Literal["finished", "time_up"] | None
    questions: list[AttemptQuestion]
    answers: dict[str, list[int]] = Field(description="question_id -> chosen option indexes")
    score: float | None = None
    passed: bool | None = None


class AnswerSave(BaseModel):
    question_id: int
    selected: list[int] = Field(max_length=6, description="option indexes; [] clears it")


# ---------- results (the organisation) ----------


class DifficultyScore(BaseModel):
    correct: int
    total: int
    percentage: float


class CandidateResult(BaseModel):
    attempt_id: int
    invitation_id: int | None
    version_id: int
    version_no: int
    full_name: str
    email: str
    status: Literal["in_progress", "submitted"]
    started_at: datetime
    submitted_at: datetime | None
    duration_seconds: int | None
    score: float | None
    passed: bool | None
    skills: list[SkillScore]


class AnsweredQuestion(BaseModel):
    question_id: int
    position: int
    skill_id: int
    difficulty: Difficulty
    prompt: str
    options: list[str]
    correct: list[int]
    selected: list[int]
    is_correct: bool


class AIInsight(BaseModel):
    text: str
    evidence: str = Field(description="what in the result it rests on")


class AIReport(BaseModel):
    """An AI interpretation of one result. Advisory only: it never says hire or reject."""

    ai_generated: Literal[True] = True
    summary: str
    strengths: list[AIInsight]
    development_areas: list[AIInsight]
    generated_at: datetime
    model: str


class CandidateResultDetail(CandidateResult):
    assessment_name: str
    passing_score: int
    expected_level: LevelName
    difficulty: dict[str, DifficultyScore]
    strengths: list[str] = Field(description="skills at 70% or more")
    gaps: list[str] = Field(description="skills under 50%")
    questions: list[AnsweredQuestion]
    ai_report: AIReport | None


# ---------- consents ----------

ConsentKind = Literal["on_behalf", "terms", "monitoring"]


class ConsentRequirement(BaseModel):
    kind: ConsentKind
    version: str
    text: str


class ConsentGiven(BaseModel):
    kind: ConsentKind
    version: str = Field(max_length=20)


class InvitationAccept(BaseModel):
    """The consents the invitee ticked; an assessment invitation needs every one it lists."""

    consents: list[ConsentGiven] = Field(default_factory=list, max_length=10)


class InvitedAssessment(BaseModel):
    assessment_id: int
    name: str
    description: str | None
    assessment_type: AssessmentType
    skills: list[str]
    question_count: int
    time_limit_minutes: int
    available_from: datetime | None
    available_until: datetime | None


class InvitingOrganisation(BaseModel):
    name: str
    description: str | None
    industry: str | None
    website: str | None
    country: str | None
