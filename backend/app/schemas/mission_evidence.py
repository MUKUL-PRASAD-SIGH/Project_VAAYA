import base64
import binascii
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EvidenceStage = Literal["baseline", "during", "after", "handover_receipt"]
EvidenceMediaType = Literal["image/jpeg", "image/png", "image/webp", "video/mp4"]


class MissionCheckinRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    member_id: str
    participant_id: str = Field(min_length=30, max_length=40)
    participant_profile_token: str = Field(min_length=24, max_length=128)
    checkpoint: Literal["arrival", "departure"]
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy_m: float = Field(gt=0, le=50)


class MissionCheckinView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_id: str
    mission_id: str
    member_id: str
    checkpoint: Literal["arrival", "departure"]
    recorded_at: datetime
    distance_m: int
    accuracy_m: float


class MissionEvidenceUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    member_id: str
    participant_id: str = Field(min_length=30, max_length=40)
    participant_profile_token: str = Field(min_length=24, max_length=128)
    stage: EvidenceStage
    content_type: EvidenceMediaType
    size_bytes: int = Field(gt=0, le=25 * 1024 * 1024)
    checksum_sha256: str
    device_capture_time: datetime | None = None
    private_evidence_consent: bool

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
        if not self.private_evidence_consent:
            raise ValueError("Consent is required before media can be stored for private mission review.")
        return self


class MissionEvidenceUploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: str
    put_url: str
    required_headers: dict[str, str]
    expires_at: datetime


class CreateMissionEvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: str
    member_id: str
    participant_id: str = Field(min_length=30, max_length=40)
    participant_profile_token: str = Field(min_length=24, max_length=128)
    headline: str = Field(min_length=6, max_length=120)
    notes: str = Field(default="", max_length=1200)

    @field_validator("headline")
    @classmethod
    def strip_headline(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 6:
            raise ValueError("Add a short, meaningful evidence caption.")
        return value

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value: str) -> str:
        return value.strip()


class MissionEvidenceView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    mission_id: str
    member_id: str
    stage: EvidenceStage
    headline: str
    notes: str
    content_type: EvidenceMediaType
    size_bytes: int
    checksum_sha256: str
    received_at: datetime
    device_capture_time: datetime | None = None
    media_url: str


class MissionBatchCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    material_category: Literal["recyclable_plastic", "mixed_non_hazardous", "other_non_hazardous"]
    label: str | None = Field(default=None, max_length=80)

    @field_validator("label")
    @classmethod
    def strip_label(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class MissionBatchView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: str
    mission_id: str
    label_code: str
    material_category: Literal["recyclable_plastic", "mixed_non_hazardous", "other_non_hazardous"]
    label: str | None = None
    status: Literal["collected", "handed_over"]
    collected_at: datetime
    handover_id: str | None = None


class MissionBatchScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    member_id: str
    participant_id: str = Field(min_length=30, max_length=40)
    participant_profile_token: str = Field(min_length=24, max_length=128)
    qr_payload: str = Field(min_length=20, max_length=200)


class MissionBatchScanView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_id: str
    mission_id: str
    member_id: str
    batch_id: str
    label_code: str
    scanned_at: datetime
    already_scanned: bool = False


class HandoverRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_ids: list[str] = Field(min_length=1, max_length=20)
    receipt_reference: str | None = Field(default=None, max_length=240)
    measured_weight_kg: Decimal | None = Field(default=None, gt=0, le=10000)

    @field_validator("receipt_reference")
    @classmethod
    def strip_receipt_reference(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None

    @model_validator(mode="after")
    def unique_batch_ids(self):
        if len(set(self.batch_ids)) != len(self.batch_ids):
            raise ValueError("A batch can appear only once in the handover record.")
        return self


class HandoverView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    handover_id: str
    mission_id: str
    partner: str
    batch_ids: list[str]
    receipt_reference: str | None = None
    measured_weight_kg: float | None = None
    recorded_at: datetime


class MissionEvidenceReviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "request_changes"]
    reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_rejection_reason(self):
        if self.reason is not None:
            self.reason = self.reason.strip()
        if self.decision == "request_changes" and not self.reason:
            raise ValueError("Add a short note describing the evidence changes required.")
        return self
