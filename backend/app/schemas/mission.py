from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

MissionType = Literal[
    "cleanup",
    "visitor_area_stewardship",
    "community_observation",
    "cultural_support",
]
MissionStatus = Literal[
    "draft",
    "submitted_for_review",
    "recruiting",
    "active",
    "evidence_submitted",
    "handover_pending",
    "independent_review",
    "evidence_changes_requested",
    "approved_complete",
    "rejected",
    "cancelled",
]


class MissionTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    destination_id: str
    title: str
    mission_type: MissionType
    summary: str
    safety_note: str
    requires_handover: bool


class MissionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination_id: str
    zone_id: str
    template_id: str
    title: str = Field(min_length=6, max_length=120)
    description: str = Field(min_length=10, max_length=2000)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    safety_class: Literal["low", "moderate", "high"] = "moderate"
    public_safety_instructions: str = Field(min_length=20, max_length=1200)
    steward_safety_plan: str = Field(min_length=20, max_length=2000)
    permission_status: Literal["unknown", "pending", "confirmed"] = "unknown"
    permission_reference: HttpUrl | None = None
    handover_partner: str | None = Field(default=None, max_length=160)
    meeting_latitude: float | None = Field(default=None, ge=-90, le=90)
    meeting_longitude: float | None = Field(default=None, ge=-180, le=180)
    checkin_radius_m: int | None = Field(default=None, ge=25, le=1000)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 6:
            raise ValueError("Provide a mission title with at least six non-space characters.")
        return value

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Provide a mission description with at least ten non-space characters.")
        return value

    @field_validator("public_safety_instructions", "steward_safety_plan")
    @classmethod
    def strip_safety_text(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 20:
            raise ValueError("Safety instructions must contain at least 20 non-space characters.")
        return value

    @model_validator(mode="after")
    def validate_schedule_and_point(self):
        if bool(self.starts_at) != bool(self.ends_at):
            raise ValueError("Provide both a mission start and end time, or leave both blank in the draft.")
        if self.starts_at and self.ends_at:
            if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
                raise ValueError("Mission times must include a timezone.")
            if self.ends_at <= self.starts_at:
                raise ValueError("The mission must end after it starts.")
        point_values = (self.meeting_latitude, self.meeting_longitude, self.checkin_radius_m)
        if any(value is not None for value in point_values) and not all(value is not None for value in point_values):
            raise ValueError("A check-in point needs latitude, longitude and radius together.")
        return self


class MissionReviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_reason_for_rejection(self):
        if self.reason is not None:
            self.reason = self.reason.strip()
        if self.decision == "reject" and not self.reason:
            raise ValueError("A short reason is required when rejecting a mission.")
        return self


class MissionView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mission_id: str
    destination_id: str
    zone_id: str
    zone_name: str
    title: str
    description: str
    mission_type: MissionType
    status: MissionStatus
    safety_class: Literal["low", "moderate", "high"]
    safety_instructions: str
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    permission_status: Literal["unknown", "pending", "confirmed"]
    requires_handover: bool
    participant_count: int
    reward_issue_status: Literal["pending", "complete"] | None = None
    created_at: datetime
    updated_at: datetime


class MissionReviewView(MissionView):
    organizer_id: str
    steward_safety_plan: str
    review_reason: str | None = None
    reviewed_at: datetime | None = None
    permission_reference: HttpUrl | None = None
    handover_partner: str | None = None
    meeting_latitude: float | None = None
    meeting_longitude: float | None = None
    checkin_radius_m: int | None = None


class MissionMemberJoinRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    participant_id: str = Field(min_length=30, max_length=40)
    participant_profile_token: str = Field(min_length=24, max_length=128)
    display_name: str | None = Field(default=None, min_length=2, max_length=50)
    safety_acknowledged: bool

    @model_validator(mode="after")
    def require_safety_acknowledgement(self):
        if not self.safety_acknowledged:
            raise ValueError("Read the steward's safety instructions and confirm before joining.")
        if self.display_name is not None:
            self.display_name = self.display_name.strip()
            if len(self.display_name) < 2:
                raise ValueError("Use a display name with at least two characters.")
        return self


class MissionMemberView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    member_id: str
    display_name: str
    joined_at: datetime


class MissionMemberJoinResponse(MissionMemberView):
    already_joined: bool = False


class ParticipantProfileView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    participant_id: str
    created_at: datetime


class ParticipantProfileCreateResponse(ParticipantProfileView):
    participant_profile_token: str
