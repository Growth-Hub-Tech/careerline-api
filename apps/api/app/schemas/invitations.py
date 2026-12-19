# A recruiter invites a candidate (or an organisation a team member) to take a test.
# sent -> accepted (the invitee opens the link and starts) -> completed (test submitted).
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.integrity import Accommodation, AccommodationStatus, MonitoringPolicy
from app.schemas.notifications import NoticeSummary
from app.schemas.org_assessments import (
    ConsentRequirement,
    InvitedAssessment,
    InvitingOrganisation,
)

InvitationKind = Literal["candidate", "team_member"]
InvitationStatus = Literal["sent", "accepted", "completed", "expired", "revoked"]
# Where an invitation is (a finer view than status, which stays for older readers)
InvitationStage = Literal[
    "invited",
    "accepted",
    "in_progress",
    "submitted",
    "completed",
    "expired",
    "revoked",
    "disqualified",
]


class InvitationCreate(BaseModel):
    kind: InvitationKind = "candidate"
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)
    test_id: int
    candidate_id: int | None = None
    organisation_id: int | None = None
    message: str | None = Field(default=None, max_length=1000)
    expires_in_days: int = Field(default=7, ge=1, le=30)


class Invitation(BaseModel):
    """What the sender sees."""

    invitation_id: int
    token: str
    kind: InvitationKind
    status: InvitationStatus
    email: EmailStr
    full_name: str
    test_id: int
    test_title: str
    candidate_id: int | None
    organisation_id: int | None
    attempt_id: int | None
    result_id: int | None
    invite_url: str
    sent_at: datetime
    accepted_at: datetime | None
    completed_at: datetime | None
    expires_at: datetime
    assessment_id: int | None = Field(
        default=None,
        description="Set for an organisation assessment (test_id is then its first skill)",
    )
    assessment_version_id: int | None = None
    assessment_name: str | None = None
    assessment_attempt_id: int | None = None
    opened_at: datetime | None = Field(default=None, description="When the link was first opened")
    resent_count: int = 0
    accommodation_status: AccommodationStatus | None = Field(
        default=None,
        description="The candidate's accommodation request, if any: read and decide it at "
        "/invitations/{id}/accommodation",
    )
    stage: InvitationStage | None = Field(
        default=None,
        description="submitted: handed in, not scored yet; completed: scored; disqualified: by "
        "a reviewer of the monitoring events",
    )
    last_notice: NoticeSummary | None = Field(
        default=None, description="The newest in-app notice about it, and how far it got"
    )


class InvitationPublic(BaseModel):
    """What the invitee sees from the link, before and after logging in."""

    token: str
    status: InvitationStatus
    invited_by: str
    full_name: str
    test_id: int
    test_title: str
    duration_minutes: int
    message: str | None
    expires_at: datetime
    attempt_id: int | None
    email: str | None = Field(
        default=None, description="The invited email: sign in or register with exactly this one"
    )
    organisation: InvitingOrganisation | None = None
    assessment: InvitedAssessment | None = Field(
        default=None, description="Set for an organisation assessment"
    )
    assessment_attempt_id: int | None = Field(
        default=None, description="Once accepted: take it with /assessment-attempts/{id}"
    )
    consents_required: list[ConsentRequirement] = Field(
        default_factory=list,
        description="Send each one back (kind and version) when accepting",
    )
    monitoring: MonitoringPolicy | None = Field(
        default=None,
        description="An organisation assessment: what the attempt will record and require "
        "(camera check, fullscreen), with a granted accommodation already applied",
    )
    accommodation: Accommodation | None = Field(
        default=None, description="The candidate's accommodation request, if any"
    )
    has_account: bool | None = Field(
        default=None,
        description="Opened by link: whether the invited email has an account (sign in) or not "
        "(sign up from this link with that email)",
    )


CandidateSort = Literal["newest", "oldest", "name", "score"]


class InvitationDeadline(BaseModel):
    expires_at: datetime = Field(description="The new deadline, in the future")


class CandidateInvitation(BaseModel):
    """One person an organisation invited to an assessment, with how far they got."""

    invitation_id: int
    assessment_id: int
    assessment_name: str
    full_name: str
    email: str
    invited_at: datetime
    accepted_at: datetime | None
    expires_at: datetime
    stage: InvitationStage
    attempt_id: int | None
    started_at: datetime | None
    submitted_at: datetime | None
    duration_seconds: int | None
    score: float | None
    assessed_level: Literal["BEGINNER", "JUNIOR", "MID", "ADVANCED"] | None
    integrity_status: Literal["clear", "warned", "flagged", "disqualified"] | None = Field(
        description="Monitoring flags (evidence for review, not proof)"
    )
    result_available: bool
    last_notice: NoticeSummary | None
