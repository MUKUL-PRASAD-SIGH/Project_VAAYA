from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SourceNoteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination_id: str = Field(min_length=2, max_length=80)
    source_id: str = Field(min_length=2, max_length=120)
    summary: str = Field(min_length=20, max_length=900)

    @model_validator(mode="after")
    def strip_summary(self):
        self.summary = self.summary.strip()
        if len(self.summary) < 20:
            raise ValueError("Add a short, useful paraphrase of at least 20 characters.")
        return self


class SourceNoteReviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    reason: str | None = Field(default=None, max_length=900)

    @model_validator(mode="after")
    def require_rejection_reason(self):
        if self.reason is not None:
            self.reason = self.reason.strip()
        if self.decision == "rejected" and not self.reason:
            raise ValueError("Add a reason when rejecting a source observation.")
        return self


class SourceNoteView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_id: str
    destination_id: str
    source_id: str
    source_name: str
    source_url: str
    source_limitations: str
    summary: str
    submitted_at: str
    status: Literal["pending_review", "approved", "rejected"]
    reviewed_at: str | None = None
    review_reason: str | None = None
