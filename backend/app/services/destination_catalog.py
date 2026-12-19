import json
from functools import lru_cache

from app.schemas.destination import Destination
from app.services.project_paths import project_root

PROJECT_ROOT = project_root()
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
