"""Assessment integrity monitoring: the policy a version sets, the events a browser reports, and
what the organisation sees. Browser monitoring is evidence for review, never proof, and never
guaranteed proctoring: a browser cannot see screenshots, other devices or the operating system.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

EventType = Literal[
    "visibility_hidden",
    "window_blur",
    "fullscreen_exit",
    "copy",
    "paste",
    "cut",
    "camera_unavailable",
    "camera_check_passed",
    "interruption",
]
IntegrityStatus = Literal["clear", "warned", "flagged", "disqualified"]
ThresholdAction = Literal["none", "flag_for_review", "disqualify"]
ReviewOutcome = Literal["cleared", "upheld"]

MAX_EVENTS_PER_BATCH = 20
MAX_EXTRA_MINUTES = 120


class Thresholds(BaseModel):
    warn_from: int = Field(
        default=1, ge=1, le=50, description="the suspicious event that first warns"
    )
    flag_after: int = Field(
        default=5, ge=1, le=100, description="this many suspicious events take the action"
    )
    action: ThresholdAction = Field(
        default="flag_for_review",
        description="flag_for_review: flagged for a person to review. disqualify: also flagged; "
        "a reviewer who upholds the flag disqualifies the attempt. Nothing is disqualified "
        "automatically. none: events are only recorded.",
    )

    @model_validator(mode="after")
    def _order(self):
        if self.flag_after < self.warn_from:
            raise ValueError("flag_after must not be below warn_from")
        return self


class MonitoringPolicy(BaseModel):
    """What an attempt records. Fixed once the version is approved."""

    consent_required: bool = True
    camera_check: Literal["off", "required"] = Field(
        default="off",
        description="required: the browser checks a camera is available before the start. "
        "Nothing is captured, recorded or sent.",
    )
    fullscreen: Literal["off", "required"] = Field(
        default="off", description="required: asked for where the browser supports it"
    )
    track_visibility: bool = True
    track_clipboard: bool = True
    thresholds: Thresholds = Field(default_factory=Thresholds)


class AccommodationOverrides(BaseModel):
    camera_waived: bool = False
    fullscreen_waived: bool = False
    extra_minutes: int = Field(default=0, ge=0, le=MAX_EXTRA_MINUTES)


class IntegrityMeta(BaseModel):
    """The only browser details kept (anything else sent is dropped). No fingerprinting."""

    model_config = ConfigDict(extra="ignore")

    browser: str | None = Field(default=None, max_length=40)
    browser_version: str | None = Field(default=None, max_length=20)
    os: str | None = Field(default=None, max_length=40)
    device_type: Literal["desktop", "mobile", "tablet"] | None = None
    viewport_width: int | None = Field(default=None, ge=0, le=20000)
    viewport_height: int | None = Field(default=None, ge=0, le=20000)
    fullscreen_supported: bool | None = None


class IntegrityEventIn(BaseModel):
    type: EventType
    client_ts: datetime


class IntegrityEventBatch(BaseModel):
    events: list[IntegrityEventIn] = Field(min_length=1, max_length=MAX_EVENTS_PER_BATCH)
    meta: IntegrityMeta = Field(default_factory=IntegrityMeta)


class IntegrityDecision(BaseModel):
    warning: bool = Field(description="show message to the candidate")
    warnings_count: int
    integrity_status: IntegrityStatus
    message: str | None


class MonitoringNotice(BaseModel):
    """What an individual skill test records, shown before it starts."""

    policy: MonitoringPolicy
    consent_version: str
    text: str


class IntegrityEventOut(BaseModel):
    type: EventType
    client_ts: datetime
    server_ts: datetime
    count_in_attempt: int
    warning_issued: bool
    affected_status: bool
    meta: IntegrityMeta


class IntegrityReport(BaseModel):
    """Evidence for review, not proof of cheating."""

    notice: Literal["Evidence for review, not proof"] = "Evidence for review, not proof"
    integrity_status: IntegrityStatus
    warnings_count: int
    policy: MonitoringPolicy | None
    consent_version: str | None
    consented_at: datetime | None
    reviewed_at: datetime | None
    review_outcome: ReviewOutcome | None
    review_note: str | None
    events: list[IntegrityEventOut]


class IntegrityReviewIn(BaseModel):
    outcome: ReviewOutcome
    note: str = Field(min_length=1, max_length=2000)


AccommodationReason = Literal["disability", "no_camera", "device_limitation", "other"]
AccommodationStatus = Literal["requested", "granted", "declined"]


class AccommodationRequest(BaseModel):
    reason_category: AccommodationReason
    note: str | None = Field(default=None, max_length=2000)


class AccommodationDecision(BaseModel):
    status: Literal["granted", "declined"]
    granted_overrides: AccommodationOverrides = Field(default_factory=AccommodationOverrides)
    response_note: str | None = Field(default=None, max_length=2000)


class Accommodation(BaseModel):
    invitation_id: int
    reason_category: AccommodationReason
    note: str | None
    status: AccommodationStatus
    granted_overrides: AccommodationOverrides
    response_note: str | None
    requested_at: datetime
    decided_at: datetime | None
