import json
from functools import lru_cache
from pathlib import Path

from app.schemas.destination import Destination

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DESTINATION_DIRECTORY = PROJECT_ROOT / "data" / "destinations"


@lru_cache(maxsize=1)
def list_destinations() -> list[Destination]:
    destinations = [
        Destination.model_validate(json.loads(path.read_text(encoding="utf-8")))
        for path in DESTINATION_DIRECTORY.glob("*.json")
    ]
    return sorted(destinations, key=lambda destination: destination.order)


def get_destination(destination_id: str) -> Destination | None:
    return next(
        (destination for destination in list_destinations() if destination.id == destination_id),
        None,
    )
