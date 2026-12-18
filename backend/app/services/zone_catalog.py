import json
from functools import lru_cache
from pathlib import Path

from app.schemas.zone import Zone

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ZONES_FILE = PROJECT_ROOT / "data" / "zones.json"


@lru_cache(maxsize=1)
def _load_zones() -> tuple[Zone, ...]:
    records = json.loads(ZONES_FILE.read_text(encoding="utf-8"))
    return tuple(Zone.model_validate(record) for record in records)


def list_zones(destination_id: str) -> list[Zone]:
    return [zone for zone in _load_zones() if zone.destination_id == destination_id]
