from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

OperationalStatus = Literal["open", "closed", "restricted", "at_risk", "unknown"]
EvidenceClass = Literal["confirmed", "restricted", "risk_alert", "unverified_report", "unknown_stale"]
ExtractionMethod = Literal["cap_xml", "json_api", "html_notice", "pdf_notice", "ocr_image", "manual_review"]


class StatusRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_key: str
    destination_id: str
    status: OperationalStatus
    evidence_class: EvidenceClass
    affected_segment: str | None = None
    reason: str
    effective_from: datetime | None = None
    effective_to: datetime | None = None
    source_url: str
    source_authority: str
    source_published_at: datetime | None = None
    ingested_at: datetime
    last_checked_at: datetime
    confidence_score: float = Field(ge=0.0, le=1.0)
    raw_evidence_reference: str
    parser_version: str
    extraction_method: ExtractionMethod


class StatusEventSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status_event_id: str
    entity_key: str
    destination_id: str
    status: OperationalStatus
    evidence_class: EvidenceClass
    affected_segment: str | None = None
    reason: str
    source_url: str
    source_authority: str
    confidence_score: float = Field(ge=0.0, le=1.0)
    extraction_method: ExtractionMethod
    parser_version: str
    ingested_at: datetime
    effective_from: datetime | None = None
    effective_to: datetime | None = None


class DestinationOperationalStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_key: str
    destination_id: str
    label: str
    status: OperationalStatus
    evidence_class: EvidenceClass
    reason: str
    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)
    last_checked_at: datetime | None = None
    effective_from: datetime | None = None
    effective_to: datetime | None = None
    source_url: str | None = None
    source_authority: str | None = None
    active_alerts_count: int = 0
    recent_events: list[StatusEventSummary] = Field(default_factory=list)


class StatusEvidenceDetail(StatusEventSummary):
    raw_evidence_reference: str
    presigned_evidence_url: str | None = None
    source_published_at: datetime | None = None
    last_checked_at: datetime | None = None
    payload_sha256: str | None = None


class AlertSubscriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_key: str = Field(min_length=3, max_length=120)
    destination_id: str = Field(min_length=2, max_length=64)
    channel: Literal["sns_email", "sns_sms", "webhook_digest"]
    endpoint_label: str = Field(min_length=3, max_length=120)


class AlertSubscriptionView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subscription_id: str
    entity_key: str
    destination_id: str
    channel: str
    status: Literal["pending_confirmation", "active"]
    created_at: datetime
