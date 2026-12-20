from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.schemas.status import EvidenceClass, OperationalStatus
from app.services.destination_catalog import get_destination
from app.services.zone_catalog import list_zones

AUTHORITY_WEIGHT: dict[str, float] = {
    "district_order": 1.0,
    "traffic_police": 0.95,
    "operator_notice": 0.90,
    "ndma_sachet": 0.85,
    "imd_cap": 0.80,
    "secondary_aggregator": 0.45,
    "community_report": 0.40,
}

CORRIDOR_ROUTES: dict[str, dict[str, Any]] = {
    "srinagar-jammu-nh44": {
        "destination_id": "gulmarg",
        "label": "Srinagar–Jammu NH-44 Approach",
        "keywords": ("nh44", "nh-44", "srinagar", "jammu", "ramban", "banihal"),
    },
    "tangmarg-gulmarg": {
        "destination_id": "gulmarg",
        "label": "Tangmarg–Gulmarg Approach",
        "keywords": ("tangmarg", "gulmarg", "baramulla"),
    },
    "panaji-mapusa-nh66": {
        "destination_id": "goa",
        "label": "Panaji–Mapusa NH-66 Corridor",
        "keywords": ("nh66", "nh-66", "panaji", "mapusa", "north goa", "goa"),
    },
    "bhuj-dhordo": {
        "destination_id": "rann_of_kutch",
        "label": "Bhuj–Dhordo Rann Approach",
        "keywords": ("bhuj", "dhordo", "white rann", "kachchh", "kutch"),
    },
    "guwahati-kaziranga-nh715": {
        "destination_id": "kaziranga",
        "label": "Guwahati–Kaziranga NH-715 Corridor",
        "keywords": ("nh715", "nh-715", "kaziranga", "kohora", "bokakhat", "golaghat"),
    },
}

DESTINATION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "gulmarg": ("gulmarg", "tangmarg", "baramulla", "jammu & kashmir", "jammu and kashmir", "kashmir"),
    "goa": ("goa", "north goa", "south goa", "panaji", "madgaon", "mormugao"),
    "rann_of_kutch": ("rann of kutch", "dhordo", "bhuj", "kachchh", "kutch"),
    "kaziranga": ("kaziranga", "kohora", "golaghat", "nagaon", "bokakhat", "biswanath", "karbi anglong"),
}


def parse_iso_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def compute_freshness(
    checked_at: datetime | str | None,
    now: datetime | None = None,
    max_age_hours: float = 24.0,
) -> float:
    reference = now or datetime.now(timezone.utc)
    ts = parse_iso_datetime(checked_at)
    if ts is None or max_age_hours <= 0:
        return 0.0
    age_hours = max(0.0, (reference - ts).total_seconds() / 3600.0)
    if age_hours >= max_age_hours:
        return 0.0
    return round(1.0 - (age_hours / max_age_hours), 3)


def compute_confidence(
    authority: str,
    freshness: float,
    directness: float,
    corroboration: float,
) -> float:
    base = AUTHORITY_WEIGHT.get(authority, 0.3)
    raw = base * max(0.0, min(1.0, freshness)) * max(0.0, min(1.0, directness)) * max(0.0, min(1.0, corroboration))
    return round(max(0.0, min(1.0, raw)), 3)


def is_event_expired(event: dict[str, Any], now: datetime | None = None) -> bool:
    if event.get("expired"):
        return True
    reference = now or datetime.now(timezone.utc)
    effective_to = parse_iso_datetime(event.get("effective_to") or event.get("expires_at"))
    if effective_to is not None and effective_to <= reference:
        return True
    return False


def resolve_display_status(
    events: list[dict[str, Any]],
    now: datetime | None = None,
) -> tuple[OperationalStatus, EvidenceClass, dict[str, Any] | None]:
    """Never average an official closure with a weather risk alert or unverified report."""
    reference = now or datetime.now(timezone.utc)
    valid = [event for event in events if not is_event_expired(event, reference)]
    if not valid:
        return "unknown", "unknown_stale", None

    def _sort_key(event: dict[str, Any]) -> tuple[float, str]:
        return (
            float(event.get("confidence_score", 0.0)),
            str(event.get("ingested_at", "")),
        )

    official_closures = [
        event for event in valid
        if event.get("evidence_class") == "confirmed" and event.get("status") == "closed"
    ]
    if official_closures:
        return "closed", "confirmed", max(official_closures, key=_sort_key)

    restrictions = [
        event for event in valid
        if event.get("evidence_class") in {"confirmed", "restricted"} and event.get("status") == "restricted"
    ]
    if restrictions:
        return "restricted", "restricted", max(restrictions, key=_sort_key)

    hazards = [event for event in valid if event.get("evidence_class") == "risk_alert"]
    if hazards:
        return "at_risk", "risk_alert", max(hazards, key=_sort_key)

    official_open = [
        event for event in valid
        if event.get("evidence_class") == "confirmed" and event.get("status") == "open"
    ]
    if official_open:
        return "open", "confirmed", max(official_open, key=_sort_key)

    unverified = [event for event in valid if event.get("evidence_class") == "unverified_report"]
    if unverified:
        return "unknown", "unverified_report", max(unverified, key=_sort_key)

    return "unknown", "unknown_stale", None


def resolve_route_meta(route_id: str) -> dict[str, str] | None:
    normalized = route_id.strip().lower()
    if normalized in CORRIDOR_ROUTES:
        entry = CORRIDOR_ROUTES[normalized]
        return {
            "route_id": normalized,
            "entity_key": f"route#{normalized}",
            "destination_id": str(entry["destination_id"]),
            "label": str(entry["label"]),
        }
    for destination_id in DESTINATION_KEYWORDS:
        for zone in list_zones(destination_id):
            if zone.id == normalized:
                return {
                    "route_id": zone.id,
                    "entity_key": f"route#{zone.id}",
                    "destination_id": zone.destination_id,
                    "label": zone.name,
                }
    return None


def is_valid_entity_key(entity_key: str, destination_id: str) -> bool:
    if get_destination(destination_id) is None:
        return False
    if entity_key == f"destination#{destination_id}":
        return True
    if entity_key.startswith("route#"):
        route_meta = resolve_route_meta(entity_key.removeprefix("route#"))
        return route_meta is not None and route_meta["destination_id"] == destination_id
    return False
