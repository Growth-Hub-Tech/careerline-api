"""Organisation assessments: the builder, invitations to them, taking them and their results."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.schemas.common import LevelName
from app.schemas.integrity import IntegrityReport, IntegrityStatus, MonitoringPolicy

QuestionFormat = Literal[
    "single_choice",
    "multiple_choice",
    "true_false",
    "short_text",
    "long_text",
    "scenario",
    "structured",
    "code",
]
CHOICE_FORMATS = ("single_choice", "multiple_choice", "true_false")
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


MAX_REMINDER_DAYS = 30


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
    reminder_days_before_deadline: list[int] = Field(
        default_factory=lambda: [3, 1],
        max_length=3,
        description="In-app reminders this many days before an invitation's deadline (none: no "
        "reminders); only a window that opens after the invitation was sent reminds",
    )
    allow_public_sharing: bool = Field(
        default=False,
        description="The candidate may make their result number public for anyone to verify "
        "(answers and reports are never public)",
    )
    monitoring: MonitoringPolicy | None = Field(
        default=None,
        description="What an attempt records (none: the defaults: tab and window switches and "
        "clipboard use, a warning from the first, flagged for review after 5). Evidence for "
        "review, not proof; browser monitoring is not proctoring.",
    )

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
        if any(not 1 <= d <= MAX_REMINDER_DAYS for d in self.reminder_days_before_deadline):
            raise ValueError(f"reminder days are 1 to {MAX_REMINDER_DAYS}")
        self.reminder_days_before_deadline = sorted(
            set(self.reminder_days_before_deadline), reverse=True
        )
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


class RubricCriterionIn(BaseModel):
    id: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    description: str = Field(min_length=5, max_length=500)
    points: float = Field(gt=0, le=100)


class StructuredFieldIn(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"^[a-z][a-z0-9_]*$")
    label: str = Field(min_length=1, max_length=120)


class QuestionIn(BaseModel):
    """A question of a version. Choice formats use options and correct; short_text uses
    accepted; long_text, scenario, structured and code use a rubric (graded by AI against it,
    criterion by criterion; code is read, never run), structured also fields, code a
    language."""

    skill_id: int
    format: QuestionFormat
    difficulty: Difficulty
    prompt: str = Field(min_length=1, max_length=2000)
    options: list[str] = Field(default_factory=list, max_length=6)
    correct: list[int] = Field(default_factory=list, description="indexes into options")
    explanation: str | None = Field(default=None, max_length=2000)
    accepted: list[str] = Field(
        default_factory=list, max_length=20, description="short_text: every accepted answer"
    )
    rubric: list[RubricCriterionIn] = Field(default_factory=list, max_length=12)
    fields: list[StructuredFieldIn] = Field(default_factory=list, max_length=20)
    language: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def _valid(self):
        self.prompt = self.prompt.strip()
        if self.format in CHOICE_FORMATS:
            options = [o.strip() for o in self.options]
            if len(options) < 2:
                raise ValueError("a choice question needs at least 2 options")
            if any(not o or len(o) > 500 for o in options):
                raise ValueError("every option needs 1-500 characters")
            if len({o.lower() for o in options}) != len(options):
                raise ValueError("options must differ")
            if not self.correct:
                raise ValueError("mark the correct option")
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
            return self
        if self.options or self.correct:
            raise ValueError(f"a {self.format} question has no options")
        if self.format == "short_text":
            self.accepted = [a.strip() for a in self.accepted if a.strip()]
            if not self.accepted or any(len(a) > 200 for a in self.accepted):
                raise ValueError("a short_text question needs accepted answers of 1-200 characters")
            return self
        if len(self.rubric) < 2:
            raise ValueError(f"a {self.format} question needs a rubric of 2 or more criteria")
        if len({c.id for c in self.rubric}) != len(self.rubric):
            raise ValueError("rubric criteria need different ids")
        if self.format == "structured" and not self.fields:
            raise ValueError("a structured question names the fields to fill in")
        return self

    def to_columns(self) -> dict:
        """The assessment_questions columns this question fills."""
        return {
            "skill_id": self.skill_id,
            "format": self.format,
            "difficulty": self.difficulty,
            "prompt": self.prompt,
            "options": self.options,
            "correct": self.correct,
            "explanation": self.explanation,
            "answer_key": {"accepted": self.accepted} if self.format == "short_text" else None,
            "rubric": {"criteria": [c.model_dump() for c in self.rubric]} if self.rubric else None,
            "response_schema": (
                {"fields": [f.model_dump() for f in self.fields]}
                if self.format == "structured"
                else {"language": self.language}
                if self.format == "code"
                else None
            ),
        }

    @classmethod
    def columns_to_fields(cls, row) -> dict:
        """The reverse of to_columns, for a stored question."""
        schema = row.response_schema or {}
        return {
            "skill_id": row.skill_id,
            "format": row.format,
            "difficulty": row.difficulty,
            "prompt": row.prompt,
            "options": list(row.options),
            "correct": list(row.correct),
            "explanation": row.explanation,
            "accepted": list((row.answer_key or {}).get("accepted") or []),
            "rubric": list((row.rubric or {}).get("criteria") or []),
            "fields": list(schema.get("fields") or []),
            "language": schema.get("language"),
        }


class QuestionOut(QuestionIn):
    """A question with its answer key: only the organisation sees this."""

    options: list[str] = Field(max_length=6, description="[] for a written question")
    correct: list[int] = Field(description="indexes into options; [] for a written question")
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


class InvitationBatchOut(BaseModel):
    """A bulk invitation the job queue sends: queued, then done (or failed, with why)."""

    batch_id: int
    assessment_id: int
    status: Literal["queued", "done", "failed"]
    total: int
    sent: int
    skipped: int
    rows: list[BulkInvitationRow]
    error: str | None
    created_at: datetime
    finished_at: datetime | None


# ---------- taking an assessment ----------


class AttemptQuestion(BaseModel):
    """What the candidate sees: never the answer key."""

    question_id: int
    position: int
    skill_id: int
    format: QuestionFormat
    prompt: str
    options: list[str]
    choose: Literal["one", "one_or_more"] | None = Field(
        default=None, description="Choice formats: how many options to pick"
    )
    fields: list[StructuredFieldIn] | None = Field(
        default=None, description="structured: the fields to fill in"
    )
    language: str | None = Field(default=None, description="code: the language to write in")
    max_length: int | None = Field(default=None, description="Written formats: most characters")


class SkillScore(BaseModel):
    skill_id: int
    skill_name: str
    correct: int
    total: int
    percentage: float
    demonstrated_level: LevelName | None = Field(
        default=None, description="The level this skill's percentage reaches on the score bands"
    )
    claimed_level: LevelName | None = Field(
        default=None, description="The level the candidate said they have (never scored)"
    )


class AttemptFacts(BaseModel):
    """What an invitation's attempt shows the organisation (no answers)."""

    attempt_id: int
    status: Literal["in_progress", "submitted"]
    started_at: datetime
    submitted_at: datetime | None
    duration_seconds: int | None
    score: float | None
    passed: bool | None
    evaluation_status: Literal["scored", "pending_evaluation", "failed"] | None
    integrity_status: IntegrityStatus
    assessed_level: Literal["BEGINNER", "JUNIOR", "MID", "ADVANCED"] | None = Field(
        description="The level the score reaches on CareerLine's score bands (null: no score)"
    )
    result_available: bool = Field(description="Scored: the result can be read")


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
    responses: dict[str, dict[str, Any]] = Field(
        default_factory=dict,
        description="question_id -> a written answer ({text}, {fields} or {code})",
    )
    score: float | None = None
    passed: bool | None = None
    evaluation_status: Literal["scored", "pending_evaluation", "failed"] | None = Field(
        default=None,
        description="pending_evaluation: written answers are still being graded; the score follows",
    )
    server_now: datetime | None = Field(
        default=None, description="The server's clock, to correct the countdown"
    )
    monitoring: MonitoringPolicy | None = Field(
        default=None,
        description="What this attempt records (null: not monitored). Report events with "
        "POST .../integrity-events",
    )


class AnswerSave(BaseModel):
    question_id: int
    selected: list[int] = Field(
        default_factory=list, max_length=6, description="option indexes; [] clears it"
    )
    response: dict[str, Any] | None = Field(
        default=None,
        description="Written formats: {text} (short_text, long_text, scenario), {fields} "
        "(structured) or {code} (code); an empty one clears it",
    )


class AssessmentPreview(BaseModel):
    """A version as a candidate will see it: never the answer key or rubric."""

    assessment_name: str
    version_id: int
    version_no: int
    time_limit_minutes: int
    questions: list[AttemptQuestion]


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
    assessed_level: LevelName | None = Field(
        default=None, description="The level the score reaches on the score bands (null: no score)"
    )
    evaluation_status: Literal["scored", "pending_evaluation", "failed"] | None = Field(
        default=None,
        description="pending_evaluation: written answers are still being graded (no score "
        "yet); failed: one could not be graded, so there is no score",
    )
    integrity_status: IntegrityStatus = Field(
        default="clear",
        description="From the monitoring events (evidence for review, not proof): warned, "
        "flagged for review, or disqualified by a reviewer",
    )


class CriterionJudgement(BaseModel):
    id: str
    points: float
    met: bool
    evidence: str | None = None


class AnswerEvaluation(BaseModel):
    """How a written answer was graded. The AI judged each rubric criterion; the points come
    from the rubric. Evidence for review, not a final verdict."""

    status: Literal["graded", "pending", "failed"]
    method: str | None = None
    feedback: str | None = None
    criteria: list[CriterionJudgement] = Field(default_factory=list)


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
    format: QuestionFormat = "single_choice"
    response: dict[str, Any] | None = Field(default=None, description="Written formats: the answer")
    points_share: float | None = Field(
        default=None, description="Share of the question's points earned, 0-1 (None while pending)"
    )
    evaluation: AnswerEvaluation | None = Field(
        default=None, description="Written formats: how the answer was graded"
    )


class AIInsight(BaseModel):
    text: str
    evidence: str = Field(description="what in the result it rests on")


class ReportReview(BaseModel):
    note: str
    reviewer_id: int
    reviewed_at: datetime


class ReportReviewIn(BaseModel):
    note: str = Field(min_length=1, max_length=2000)


class AIReport(BaseModel):
    """An AI interpretation of one result. Advisory only: it never says hire or reject, and it
    never changes the result's status, score or stage."""

    ai_generated: Literal[True] = True
    summary: str
    strengths: list[AIInsight]
    development_areas: list[AIInsight]
    weaknesses: list[AIInsight] = Field(default_factory=list)
    recommendations: list[AIInsight] = Field(
        default_factory=list, description="learning steps for the candidate, not decisions"
    )
    generated_at: datetime
    model: str
    review: ReportReview | None = Field(
        default=None, description="A team member's note on this report; a new report clears it"
    )


MIN_COMPARED = 2
MAX_COMPARED = 4


class CandidateResultDetail(CandidateResult):
    assessment_name: str
    passing_score: int
    expected_level: LevelName
    difficulty: dict[str, DifficultyScore]
    strengths: list[str] = Field(description="skills at 70% or more")
    gaps: list[str] = Field(description="skills under 50%")
    questions: list[AnsweredQuestion]
    ai_report: AIReport | None
    integrity: IntegrityReport | None = None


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
    claimed_levels: dict[int, LevelName] | None = Field(
        default=None,
        description="An organisation assessment: the level the candidate says they have, per "
        "skill id (optional, never scored; the report sets it beside the measured level). "
        "Skills the assessment does not cover are ignored.",
    )


class InvitedAssessment(BaseModel):
    assessment_id: int
    name: str
    description: str | None
    assessment_type: AssessmentType
    skills: list[str]
    skill_ids: list[int] = Field(
        default_factory=list, description="In the order of skills: the keys of claimed_levels"
    )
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
