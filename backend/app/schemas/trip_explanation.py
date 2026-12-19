from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TripExplanationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination_id: str = Field(min_length=2, max_length=80)
    impacted_place_id: str = Field(min_length=2, max_length=120)
    alternative_place_id: str | None = Field(default=None, min_length=2, max_length=120)
    source_id: str | None = Field(default=None, min_length=2, max_length=120)
    event_label: Literal["DEMO / SIMULATED"]


class TripExplanationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=700)
    model_id: str
    generated_at: str
