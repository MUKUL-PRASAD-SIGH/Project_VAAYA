from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class Place(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    destination_id: str
    zone_id: str
    name: str
    category: str
    summary: str
    source_ids: list[str]
    osm_feature_id: str | None = None
    osm_feature_ids: list[str] = Field(default_factory=list)
    osm_reference_url: HttpUrl | None = None
    geography_status: str
    checked_at: str


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    url: str
    source_type: str
    destination_ids: list[str]
    checked_at: str | None = None
    license: str | None = None
    attribution: str | None = None
    limitations: str
