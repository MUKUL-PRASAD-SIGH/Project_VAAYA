from __future__ import annotations

import argparse
import re
import sys
import time

import httpx

from verification import (
    CheckFailed, DESTINATIONS, contract, expected_contract, require, validate_base_url, validate_response,
)
from validate_source_data import GEOGRAPHY_STATES


PRIVATE_MISSION_FIELDS = {
    "organizer_id", "steward_safety_plan", "permission_reference", "handover_partner",
    "meeting_latitude", "meeting_longitude", "checkin_radius_m",
}


class ApiSession:
    def __init__(self, base_url: str, origin: str, *, client=None, min_interval=0.25):
        self.base_url = base_url
        self.origin = validate_base_url(origin)
        require(self.origin == origin and origin.count("/") == 2, "Origin must be scheme and host only")
        self.client = client or httpx.Client(timeout=35, follow_redirects=False, trust_env=False)
        self.document = None
        self.min_interval = min_interval
        self.next_request_at = 0.0

    def pace(self):
        remaining = self.next_request_at - time.monotonic()
        if remaining > 0:
            time.sleep(remaining)
        self.next_request_at = time.monotonic() + self.min_interval

    def close(self):
        self.client.close()

    def request(self, method, route, *, values=None, params=None, body=None, headers=None, status=200):
        path = route.format(**(values or {}))
        self.pace()
        started = time.monotonic()
        response = self.client.request(
            method, self.base_url + path, params=params, json=body,
            headers={"Origin": self.origin, **(headers or {})},
        )
        elapsed = time.monotonic() - started
        try:
            require(response.status_code == status, "Unexpected HTTP status; inspect sanitized server logs")
            require(response.headers.get("access-control-allow-origin") == self.origin, "CORS origin mismatch")
            payload = response.json()
            if self.document is not None and route != "/openapi.json":
                if status < 400 or str(status) in self.document["paths"][route][method.lower()]["responses"]:
                    validate_response(self.document, method, route, status, payload)
                else:
                    require(isinstance(payload, dict) and "detail" in payload, "Missing error detail")
        except Exception:
            print(f"{method} {route} status={response.status_code} elapsed={elapsed:.2f}s FAIL")
            raise
        print(f"{method} {route} status={response.status_code} elapsed={elapsed:.2f}s PASS")
        return payload

    def preflight(self):
        self.pace()
        started = time.monotonic()
        response = self.client.options(
            self.base_url + "/api/v1/media/upload-url",
            headers={"Origin": self.origin, "Access-Control-Request-Method": "POST",
                     "Access-Control-Request-Headers": "content-type,x-vaaya-reviewer-token"},
        )
        allowed = response.headers.get("access-control-allow-headers", "").lower()
        passed = (
            response.status_code in {200, 204}
            and response.headers.get("access-control-allow-origin") == self.origin
            and "POST" in response.headers.get("access-control-allow-methods", "")
            and (allowed == "*" or all(header in allowed for header in ("content-type", "x-vaaya-reviewer-token")))
        )
        elapsed = time.monotonic() - started
        print(f"OPTIONS /api/v1/media/upload-url status={response.status_code} elapsed={elapsed:.2f}s {'PASS' if passed else 'FAIL'}")
        require(passed, "CORS preflight status/origin/method/header mismatch")


def read_only_smoke(api: ApiSession, *, expect_ai_enabled=False):
    health = api.request("GET", "/health")
    require(health == {"status": "ok", "service": "vaaya-api"}, "Unexpected health response")
    api.document = api.request("GET", "/openapi.json")
    require(contract(api.document) == expected_contract(), "Deployed API contract differs from reviewed local contract")
    api.preflight()
    destinations = api.request("GET", "/api/v1/destinations")
    require({item["id"] for item in destinations} == DESTINATIONS and len(destinations) == 4, "Wrong destination catalog")
    for destination_id in sorted(DESTINATIONS):
        values = {"destination_id": destination_id}
        detail = api.request("GET", "/api/v1/destinations/{destination_id}", values=values)
        require(detail["id"] == destination_id, "Wrong destination detail")
        zones = api.request("GET", "/api/v1/destinations/{destination_id}/zones", values=values)
        require(bool(zones) and all(item["destination_id"] == destination_id for item in zones), "Wrong zone scope")
        if destination_id == "goa":
            require(len(zones) == 5, "Expected five Goa zones")
        sources = api.request("GET", "/api/v1/destinations/{destination_id}/sources", values=values)
        require(bool(sources) and all(destination_id in item["destination_ids"] for item in sources), "Wrong source scope")
        source_ids = {item["id"] for item in sources}
        places = api.request("GET", "/api/v1/destinations/{destination_id}/places", values=values)
        for place in places:
            require(place["destination_id"] == destination_id, "Wrong place scope")
            require(place["zone_id"] in {zone["id"] for zone in zones}, "Unknown place zone")
            require(bool(place["source_ids"]) and set(place["source_ids"]) <= source_ids, "Unresolved place source")
            require(place["osm_feature_id"] is None, "Unexpected primary OSM match; needs review")
            require(place["geography_status"] in GEOGRAPHY_STATES, "Unexpected geography verification state")
            require(all(re.fullmatch(r"(node|way|relation)/[1-9][0-9]*", item) for item in place["osm_feature_ids"]), "Invalid OSM candidate syntax")
        require(bool(places), "Missing places")
        weather = api.request("GET", "/api/v1/destinations/{destination_id}/weather", values=values)
        require(weather["destination_id"] == destination_id, "Wrong weather scope")
        require(bool(weather["attribution"]) and bool(weather["scope_note"]), "Missing weather attribution/scope")
        require(weather["coordinate_source_id"] in source_ids, "Unknown weather coordinate source")
        require(all(weather[field] == detail["weather_location"][field] for field in ("latitude", "longitude", "timezone", "scope_note", "coordinate_source_id")), "Weather point differs from destination catalog")
        require(weather["status"] in {"fresh", "stale", "unavailable"}, "Unknown weather state")
        if weather["status"] != "unavailable":
            require(bool(weather["fetched_at"]) and bool(weather["observed_at"]), "Missing weather timestamps")
            require(all(weather[field] is not None for field in ("temperature", "apparent_temperature", "relative_humidity", "precipitation", "wind_speed", "weather_code", "is_day")), "Incomplete weather measurements")
        impact = api.request("GET", "/api/v1/destinations/{destination_id}/impact", values=values)
        require(impact["destination_id"] == destination_id, "Wrong impact scope")
        notes = api.request("GET", "/api/v1/destinations/{destination_id}/source-notes", values=values)
        require(all(item["destination_id"] == destination_id and item["status"] == "approved" for item in notes), "Unreviewed or wrong-scope source note")
        for route in ("/api/v1/mission-templates", "/api/v1/missions", "/api/v1/reports", "/api/v1/demo-vouchers"):
            records = api.request("GET", route, params={"destination_id": destination_id})
            require(all(item["destination_id"] == destination_id for item in records), "Wrong destination scope")
            if route == "/api/v1/reports":
                require(all(item["moderation_status"] == "approved" and not item.get("moderation_assist_labels") for item in records), "Private or unapproved report exposed")
            if route == "/api/v1/missions":
                for item in records:
                    require(not PRIVATE_MISSION_FIELDS.intersection(item), "Private mission fields exposed")
                    require(item["status"] in {"recruiting", "active", "evidence_submitted", "handover_pending"}, "Unapproved mission exposed")
                if records:
                    detail = api.request("GET", "/api/v1/missions/{mission_id}", values={"mission_id": records[0]["mission_id"]})
                    require(not PRIVATE_MISSION_FIELDS.intersection(detail), "Private mission detail fields exposed")
            if route == "/api/v1/demo-vouchers":
                require(all("simulated" in item["disclaimer"].lower() and "no real" in item["disclaimer"].lower() for item in records), "Missing simulated/non-cash disclaimer")
    transit = api.request("GET", "/api/v1/destinations/{destination_id}/transit-feed", values={"destination_id": "goa"})
    require(transit["data_status"] in {"expired", "unavailable"}, "Transit status changed; fresh-feed review required")
    require(transit["loaded_route_count"] == 0 and transit["realtime_available"] is False, "Expired transit must not expose predictions")
    status = api.request("GET", "/api/v1/trip-impact/explanation/status")
    require(status == {"enabled": expect_ai_enabled}, "Unexpected AI feature state")
    print("PASS: read-only smoke; no write requests or model inference performed.")


def main():
    parser = argparse.ArgumentParser(description="Read-only deployed smoke; JSON bodies and URLs are never logged.")
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--expect-ai-enabled", action="store_true", help="Check status only; never invokes a model")
    args = parser.parse_args()
    api = None
    try:
        api = ApiSession(validate_base_url(args.base_url), args.origin)
        read_only_smoke(api, expect_ai_enabled=args.expect_ai_enabled)
        return 0
    except CheckFailed as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"FAIL ({type(error).__name__}); response bodies, credentials and URLs withheld.", file=sys.stderr)
        return 1
    finally:
        if api:
            api.close()


if __name__ == "__main__":
    raise SystemExit(main())
