from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from verification import CheckFailed, DESTINATIONS, ROOT, require


GEOGRAPHY_STATES = {
    "official_name_reference_pending_osm_match",
    "osm_reference_linked_needs_direct_map_check",
}


def validate_data(directory: Path, as_of: date) -> dict:
    def load(name):
        return json.loads((directory / name).read_text(encoding="utf-8"))

    def unique(records, label):
        identifiers = [record["id"] for record in records]
        require(len(set(identifiers)) == len(identifiers), f"Duplicate {label} IDs")
        return {record["id"]: record for record in records}

    def checked(value):
        require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is not None, "Missing or invalid checked_at date")
        require(date.fromisoformat(value) <= as_of, "Future checked_at date")

    destinations = unique([json.loads(path.read_text()) for path in sorted((directory / "destinations").glob("*.json"))], "destination")
    require(set(destinations) == DESTINATIONS, "Unexpected canonical destination IDs")
    sources = unique(load("sources.json"), "source")
    zones = unique(load("zones.json"), "zone")
    places = unique(load("places.json"), "place")
    templates = unique(load("mission_templates.json"), "template")
    for source in sources.values():
        require(bool(source["destination_ids"]) and set(source["destination_ids"]) <= DESTINATIONS, "Invalid source destination")
        require(urlsplit(source["url"]).scheme == "https", "Source URL must use HTTPS")
        require(bool(source["source_type"]) and bool(source["limitations"]), "Missing source scope/type")
        checked(source["checked_at"])
    for zone in zones.values():
        require(zone["destination_id"] in DESTINATIONS and bool(zone["scope_note"]), "Invalid zone scope")
    for destination in destinations.values():
        location = destination["weather_location"]
        require(-90 <= location["latitude"] <= 90 and -180 <= location["longitude"] <= 180, "Invalid weather coordinates")
        require(bool(location["scope_note"]) and bool(location["label"]), "Missing weather scope")
        ZoneInfo(location["timezone"])
        source = sources[location["coordinate_source_id"]]
        require(destination["id"] in source["destination_ids"], "Wrong weather coordinate source scope")
    for place in places.values():
        destination_id = place["destination_id"]
        require(destination_id in DESTINATIONS, "Invalid place destination")
        require(zones[place["zone_id"]]["destination_id"] == destination_id, "Place zone belongs to another destination")
        require(bool(place["source_ids"]), "Place has no source")
        for source_id in place["source_ids"]:
            require(destination_id in sources[source_id]["destination_ids"], "Place source belongs to another destination")
        require(place["geography_status"] in GEOGRAPHY_STATES, "Unreviewed geography-state change; human approval required")
        require(place.get("osm_feature_id") is None, "Primary OSM match requires human review and validator update")
        candidates = place.get("osm_feature_ids", [])
        require(len(candidates) == len(set(candidates)), "Duplicate OSM candidates")
        for candidate in candidates:
            require(re.fullmatch(r"(node|way|relation)/[1-9][0-9]*", candidate) is not None, "Invalid OSM object syntax")
        if candidates:
            require(place["geography_status"] == "osm_reference_linked_needs_direct_map_check", "Candidates must stay unverified")
        checked(place["checked_at"])
    for template in templates.values():
        require(template["destination_id"] in DESTINATIONS, "Invalid mission-template destination")
        require(isinstance(template["requires_handover"], bool), "Invalid handover flag")
    feeds = load("transit_feeds.json")
    require(len({feed["feed_id"] for feed in feeds}) == len(feeds), "Duplicate transit feed IDs")
    for feed in feeds:
        require(feed["destination_id"] in DESTINATIONS, "Invalid transit destination")
        checked(feed["checked_at"])
        checked(feed["publisher_updated_at"])
        start, end = date.fromisoformat(feed["service_start_date"]), date.fromisoformat(feed["service_end_date"])
        require(start <= end, "Invalid transit service dates")
        require(feed["data_status"] in {"current_static", "expired", "unavailable"}, "Invalid transit freshness state")
        require(feed["schedule_type"] == "static" and bool(feed["attribution"]) and bool(feed["limitations"]), "Missing transit scope/attribution")
        if feed["data_status"] == "current_static":
            require(start <= as_of <= end, "Current transit feed is outside its service dates")
        else:
            require(feed["loaded_route_count"] == 0 and feed["realtime_available"] is False, "Stale/unavailable transit must not expose predictions")
    counts = Counter(place["destination_id"] for place in places.values())
    require(set(counts) == DESTINATIONS, "Missing destination places")
    require(sum(zone["destination_id"] == "goa" for zone in zones.values()) == 5, "Expected five Goa zones")
    return {"destinations": len(destinations), "places": len(places), "places_by_destination": dict(counts),
            "geography_states": dict(Counter(place["geography_status"] for place in places.values())),
            "osm_candidates": sum(len(place.get("osm_feature_ids", [])) for place in places.values())}


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline catalog validation; never changes geography or fetches sources.")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    try:
        print(json.dumps(validate_data(args.data_dir, args.as_of), indent=2, sort_keys=True))
        print("PASS: catalog structure and references; pending geography remains pending (not a source freshness certification).")
        return 0
    except (CheckFailed, KeyError, ValueError, OSError, TypeError) as error:
        print(f"FAIL: source-data validation ({type(error).__name__}); inspect local catalogs.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
