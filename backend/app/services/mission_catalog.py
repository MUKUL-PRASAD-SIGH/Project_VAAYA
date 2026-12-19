import json
from functools import lru_cache
from pathlib import Path

from app.schemas.mission import MissionTemplate

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TEMPLATES_FILE = PROJECT_ROOT / "data" / "mission_templates.json"


@lru_cache(maxsize=1)
def _load_templates() -> tuple[MissionTemplate, ...]:
    records = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))
    return tuple(MissionTemplate.model_validate(record) for record in records)


def list_mission_templates(destination_id: str) -> list[MissionTemplate]:
    return [template for template in _load_templates() if template.destination_id == destination_id]


def get_mission_template(template_id: str) -> MissionTemplate | None:
    return next((template for template in _load_templates() if template.id == template_id), None)
