from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class WeatherMeasure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: float
    unit: str


class DestinationWeather(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination_id: str
    status: Literal["fresh", "stale", "unavailable"]
    location_label: str
    latitude: float
    longitude: float
    timezone: str
    scope_note: str
    coordinate_source_id: str
    provider: str
    attribution: str
    source_url: str
    observed_at: str | None = None
    fetched_at: datetime | None = None
    temperature: WeatherMeasure | None = None
    apparent_temperature: WeatherMeasure | None = None
    relative_humidity: WeatherMeasure | None = None
    precipitation: WeatherMeasure | None = None
    wind_speed: WeatherMeasure | None = None
    weather_code: int | None = None
    is_day: bool | None = None
    message: str | None = None
