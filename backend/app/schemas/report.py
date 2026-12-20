import base64
import binascii
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ReportCategory = Literal[
    "crowd",
    "cleanliness",
    "access",
    "facility_issue",
    "local_event",
    "activity_update",
    "local_recommendation",
    "safety_observation",
]
MediaType = Literal["image/jpeg", "image/png", "image/webp", "video/mp4"]


class UploadIntentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination_id: str
    zone_id: str
    content_type: MediaType
    size_bytes: int = Field(gt=0, le=25 * 1024 * 1024)
    checksum_sha256: str

    @field_validator("checksum_sha256")
    @classmethod
    def validate_sha256_checksum(cls, value: str) -> str:
        try:
            decoded = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ValueError("Checksum must be base64-encoded SHA-256.") from error
        if len(decoded) != 32 or base64.b64encode(decoded).decode("ascii") != value:
            raise ValueError("Checksum must be a canonical base64-encoded SHA-256 value.")
        return value

    @model_validator(mode="after")
    def validate_media_size(self):
        maximum = 25 * 1024 * 1024 if self.content_type == "video/mp4" else 15 * 1024 * 1024
        if self.size_bytes > maximum:
            raise ValueError(f"{self.content_type} files must be {maximum // (1024 * 1024)} MB or smaller.")
        return self


class UploadIntentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: str
    capture_session_id: str
    put_url: str
    required_headers: dict[str, str]
    expires_at: datetime


class CreateReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: str
    category: ReportCategory
    headline: str = Field(min_length=6, max_length=120)
    description: str = Field(min_length=10, max_length=2000)
    media_public_consent: bool
    automated_moderation_consent: bool = False
    device_capture_time: datetime | None = None

    @field_validator("headline", "description")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned

    @model_validator(mode="after")
    def require_public_media_consent(self):
        if not self.media_public_consent:
            raise ValueError("Consent is required before report media can appear in the reviewed community feed.")
        return self


class ReviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_rejection_reason(self):
        if self.reason is not None:
            self.reason = self.reason.strip()
        if self.decision == "rejected" and not self.reason:
            raise ValueError("A short reason is required when rejecting a report.")
        return self


class ModerationAssistLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    parent_name: str | None = None
    confidence: float = Field(ge=0, le=100)
    timestamp_ms: int | None = Field(default=None, ge=0)


class ReportView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_id: str
    destination_id: str
    zone_id: str
    zone_name: str
    category: ReportCategory
    headline: str
    description: str
    content_type: MediaType
    size_bytes: int
    capture_session_id: str
    received_at: datetime
    device_capture_time: datetime | None = None
    moderation_status: Literal["pending_review", "approved", "rejected"]
    trust_status: Literal["community_reported", "steward_verified", "rejected"]
    reviewed_at: datetime | None = None
    review_reason: str | None = None
    media_url: str
    moderation_assist_status: Literal["not_requested", "disabled", "in_progress", "completed", "unavailable", "failed"] | None = None
    moderation_assist_labels: list[ModerationAssistLabel] = Field(default_factory=list)
    moderation_assist_model_version: str | None = None
