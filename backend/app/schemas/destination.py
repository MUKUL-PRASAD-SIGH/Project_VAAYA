from pydantic import BaseModel, ConfigDict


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
