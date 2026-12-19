from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import LevelName

Band = Literal["strong", "developing", "weak"]
ReportStatus = Literal["generating", "ready", "failed"]


class ResultSummary(BaseModel):
    """A finished test (result_id is the attempt_id). No pass or fail."""

    result_id: int
    attempt_id: int
    test_id: int = Field(description="200 + skill_id, as in GET /roles")
    skill_id: int
    skill_name: str
    level: LevelName
    percentage_score: float
    completed_at: datetime


class SubskillScore(BaseModel):
    subskill_id: int
    subskill_name: str
    percentage_score: float
    band: Band


class ResultRecommendation(BaseModel):
    subskill_name: str
    text: str
    programme_id: int | None = None


class PreviousResult(BaseModel):
    """The person's result in the same skill just before this one (pre/post re-test)."""

    result_id: int
    level: LevelName
    percentage_score: float
    completed_at: datetime


class ResultDetail(ResultSummary):
    confidence: float = Field(ge=0, le=1, description="0-1: how sure the level is")
    confidence_label: Literal["low", "medium", "high"]
    percentile: int | None = Field(
        description="Share of all results of this skill (in %) with a lower score; null until "
        "the skill has enough results to compare"
    )
    subskills: list[SubskillScore]
    strengths: list[str]
    gaps: list[str]
    recommendations: list[ResultRecommendation]
    previous_result: PreviousResult | None = Field(
        default=None, description="the result in the same skill just before this one"
    )
    score_delta: float | None = Field(
        default=None,
        description="percentage_score minus the previous result's (null without one)",
    )
    claimed_level: LevelName | None = Field(
        default=None, description="The level the person claimed before the test (null: none)"
    )
    claim_check: Literal["matches", "above_claim", "below_claim"] | None = Field(
        default=None,
        description="The assessed level (level) against the claimed one: the claim is never "
        "taken as the level",
    )
    learning_path_id: int | None = Field(
        default=None,
        description="The learning path built from this result (GET /learning/paths/{id}); null "
        "when the test found no weakness",
    )


class Report(BaseModel):
    """The PDF report of one result. Poll until status is "ready", then download."""

    result_id: int
    status: ReportStatus
    download_url: str | None
    expires_at: datetime | None
    generated_at: datetime | None


class ResultSharing(BaseModel):
    """How one result is shared. Private until is_public is turned on."""

    result_id: int
    result_number: str = Field(description="e.g. SKL-2026-000042: what employers verify")
    is_public: bool
    show_score: bool = Field(description="Off: the verification page shows the level only")
    verify_url: str = Field(description="The public page anyone can open (works once public)")
    image_url: str = Field(description="A PNG of the result, for the owner to download")
    can_be_public: bool = Field(
        default=True,
        description="false: an organisation result whose assessment does not allow sharing",
    )
    revoked_at: datetime | None = Field(
        default=None,
        description="Set once a public result was made private (or disqualified): it can "
        "never be public again, and verification answers revoked",
    )
    revoked_reason: Literal["owner_withdrew", "disqualified", "admin"] | None = None


class ResultSharingUpdate(BaseModel):
    is_public: bool | None = None
    show_score: bool | None = None


class ResultIntegrity(BaseModel):
    signature_valid: bool = Field(
        description="false: the result no longer matches what was issued (do not trust it)"
    )
    algorithm: str
    scheme: str = Field(description="v1: a skill test; v2: an organisation assessment")
    issued_at: datetime


class ResultVerification(BaseModel):
    """What anyone with a result number sees. valid: public now; revoked: withdrawn by its
    owner or disqualified (no details); not_found: no such number, or one never made public."""

    status: Literal["valid", "revoked", "not_found"]
    result_number: str
    holder_name: str | None = None
    assessment_title: str | None = None
    version_no: int | None = Field(default=None, description="An organisation assessment's")
    skills: list[str] = Field(default_factory=list)
    assessed_level: LevelName | None = None
    percentage_score: float | None = Field(
        default=None, description="null when the owner hides the score"
    )
    completed_at: datetime | None = None
    revoked_at: datetime | None = None
    issued_by: str = "CareerLine"
    integrity: ResultIntegrity | None = None


class VerifiedResult(BaseModel):
    """What anyone with the result number sees, once its owner made it public."""

    result_number: str
    holder_name: str
    skill_name: str
    level: LevelName
    percentage_score: float | None = Field(description="null when the owner hides the score")
    completed_at: datetime
    issued_by: str = "CareerLine"
    signature_valid: bool = Field(
        description="false: the result no longer matches what was issued (do not trust it)"
    )
