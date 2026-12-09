# Organisation audit (PRD 6.2): upload the team, test everyone for their role, then see
# benchmarks, a capability heatmap and progress against targets.
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, EmailStr, Field, HttpUrl, UrlConstraints

from app.schemas.common import LevelName

MemberStatus = Literal["not_invited", "invited", "in_progress", "completed"]
AuditStatus = Literal["draft", "in_progress", "completed"]
GroupBy = Literal["department", "role", "member"]
CellBand = Literal["strong", "developing", "weak", "not_tested"]


ORGANISATION_NAME_MAX_LENGTH = 160


class Organisation(BaseModel):
    organisation_id: int
    name: str
    industry: str | None
    size: str | None
    description: str | None = None
    website: str | None = None
    contact_email: str | None = None
    country: str | None = None
    seats_total: int
    seats_used: int
    created_at: datetime


class OrganisationProfile(BaseModel):
    """An organisation's own details. Its name is unique: 409 organisation_name_taken."""

    name: str = Field(min_length=1, max_length=ORGANISATION_NAME_MAX_LENGTH, pattern=r"\S")
    description: str | None = Field(default=None, max_length=1000)
    industry: str | None = Field(default=None, max_length=80)
    size: str | None = Field(default=None, max_length=40)
    website: Annotated[HttpUrl, UrlConstraints(max_length=200)] | None = None
    contact_email: EmailStr | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=80)

    def fields(self) -> dict[str, Any]:
        """Column values, with the website as text."""
        values = self.model_dump(exclude_unset=True)
        if values.get("website") is not None:
            values["website"] = str(values["website"])
        return values


class OrganisationUpdate(OrganisationProfile):
    """Send only the fields to change (null clears an optional one; the name cannot be null)."""

    name: str = Field(  # type: ignore[assignment]
        default=None, min_length=1, max_length=ORGANISATION_NAME_MAX_LENGTH, pattern=r"\S"
    )


class TeamMember(BaseModel):
    member_id: int
    full_name: str
    email: EmailStr
    department: str | None
    role_id: int
    role_title: str
    status: MemberStatus
    latest_level: LevelName | None


class TeamMemberCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    department: str | None = Field(default=None, max_length=80)
    role_id: int


class RosterUpload(BaseModel):
    members: list[TeamMemberCreate] = Field(min_length=1, max_length=1000)


class RosterResult(BaseModel):
    added: int
    updated: int
    members_total: int


class Benchmark(BaseModel):
    role_id: int
    role_title: str
    skill_id: int
    skill_name: str
    target_level: LevelName
    team_average_score: float
    industry_average_score: float | None
    members_at_or_above_target: int
    members_tested: int
    # A re-test: the baseline audit's team average for this role and skill, and the change
    baseline_average_score: float | None = None
    score_delta: float | None = None


class AuditSummary(BaseModel):
    audit_id: int
    name: str
    status: AuditStatus
    role_ids: list[int]
    members_total: int
    members_completed: int
    started_at: datetime | None
    completed_at: datetime | None
    baseline_audit_id: int | None = Field(
        default=None, description="a re-test of this audit (null: not a re-test)"
    )


class Audit(AuditSummary):
    benchmarks: list[Benchmark]


class AuditCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    role_ids: list[int] = Field(min_length=1)
    member_ids: list[int] | None = Field(
        default=None, description="Default: everyone in those roles"
    )
    send_invitations: bool = True


class AuditRetest(BaseModel):
    """test the same people for the same tests again (after training, for example)."""

    name: str | None = Field(
        default=None, min_length=1, max_length=120, description='Default: "<name> (re-test)"'
    )
    member_ids: list[int] | None = Field(
        default=None, description="Default: everyone in the baseline audit"
    )
    send_invitations: bool = True


class MemberDelta(BaseModel):
    member_id: int
    full_name: str
    role_id: int
    skill_id: int
    skill_name: str
    before_score: float | None
    before_level: LevelName | None
    after_score: float | None
    after_level: LevelName | None
    score_delta: float | None


class AuditDeltas(BaseModel):
    """Each person's before (the baseline audit) and after (this re-test) per skill."""

    audit_id: int
    baseline_audit_id: int
    items: list[MemberDelta]


class HeatmapSkill(BaseModel):
    skill_id: int
    skill_name: str


class HeatmapCell(BaseModel):
    skill_id: int
    average_score: float | None
    level: LevelName | None
    members_tested: int
    band: CellBand


class HeatmapRow(BaseModel):
    key: str
    label: str
    members: int
    cells: list[HeatmapCell]


class Heatmap(BaseModel):
    """Rows are departments, roles or people; columns are skills; cells are average scores."""

    organisation_id: int
    audit_id: int | None
    group_by: GroupBy
    skills: list[HeatmapSkill]
    rows: list[HeatmapRow]


class Target(BaseModel):
    role_id: int
    role_title: str
    skill_id: int
    skill_name: str
    target_level: LevelName
    due_date: date | None
    members_total: int
    members_meeting: int
    progress_percent: int = Field(ge=0, le=100)


class Targets(BaseModel):
    organisation_id: int
    items: list[Target]


class TargetSet(BaseModel):
    role_id: int
    skill_id: int
    target_level: LevelName
    due_date: date | None = None


class TargetsUpdate(BaseModel):
    """Replaces all targets of the organisation."""

    items: list[TargetSet]
