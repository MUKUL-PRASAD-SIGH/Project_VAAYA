from pydantic import BaseModel, ConfigDict


class WeatherLocation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    latitude: float
    longitude: float
    timezone: str
    scope_note: str
    coordinate_source_id: str


class Destination(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    region: str
    tagline: str
    summary: str
    focus: list[str]
    demo_focus: bool
    order: int
    weather_location: WeatherLocation
