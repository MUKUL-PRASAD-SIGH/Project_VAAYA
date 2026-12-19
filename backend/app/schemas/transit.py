from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, HttpUrl


class TransitFeedStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feed_id: str
    destination_id: str
    operator: str
    source_url: HttpUrl
    route_search_url: HttpUrl
    validation_url: HttpUrl
    publisher_updated_at: date
    service_start_date: date
    service_end_date: date
    checked_at: date
    data_status: Literal["current_static", "expired", "unavailable"]
    schedule_type: Literal["static"]
    license: str
    attribution: str
    loaded_route_count: int
    realtime_available: bool
    limitations: str
