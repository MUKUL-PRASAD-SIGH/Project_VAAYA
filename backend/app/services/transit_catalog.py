import json
from functools import lru_cache
from pathlib import Path

from app.schemas.transit import TransitFeedStatus

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA_DIRECTORY = PROJECT_ROOT / "data"


@lru_cache(maxsize=1)
def _load_transit_feeds() -> tuple[TransitFeedStatus, ...]:
    records = json.loads((DATA_DIRECTORY / "transit_feeds.json").read_text(encoding="utf-8"))
    return tuple(TransitFeedStatus.model_validate(record) for record in records)


def get_destination_transit_feed(destination_id: str) -> TransitFeedStatus | None:
    return next((feed for feed in _load_transit_feeds() if feed.destination_id == destination_id), None)
