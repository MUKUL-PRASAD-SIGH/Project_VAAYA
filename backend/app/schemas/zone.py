from pydantic import BaseModel, ConfigDict


class Zone(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    destination_id: str
    name: str
    summary: str
    scope_note: str
