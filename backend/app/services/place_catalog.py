import json
from functools import lru_cache

from app.schemas.place import Place, Source
from app.services.project_paths import project_root

PROJECT_ROOT = project_root()
DATA_DIRECTORY = PROJECT_ROOT / "data"


@lru_cache(maxsize=1)
def _load_places() -> tuple[Place, ...]:
    records = json.loads((DATA_DIRECTORY / "places.json").read_text(encoding="utf-8"))
    return tuple(Place.model_validate(record) for record in records)


@lru_cache(maxsize=1)
def _load_sources() -> tuple[Source, ...]:
    records = json.loads((DATA_DIRECTORY / "sources.json").read_text(encoding="utf-8"))
    return tuple(Source.model_validate(record) for record in records)


def list_places(destination_id: str) -> list[Place]:
    return [place for place in _load_places() if place.destination_id == destination_id]


def list_sources(destination_id: str) -> list[Source]:
    return [source for source in _load_sources() if destination_id in source.destination_ids]
