#!/usr/bin/env python3
"""Validate a downloaded KTCL GTFS archive before any timetable is shown."""

import argparse
import csv
import io
import json
import re
import sys
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import TextIO

GOA_BOUNDS = (14.8, 73.6, 15.9, 74.5)  # south, west, north, east; filter only, not a boundary claim


class FeedValidationError(ValueError):
    pass


def _read_table(archive: zipfile.ZipFile, name: str, required: set[str], optional: bool = False) -> list[dict[str, str]]:
    matches = [entry for entry in archive.namelist() if Path(entry).name.lower() == name.lower()]
    if not matches and optional:
        return []
    if len(matches) != 1:
        raise FeedValidationError(f"Expected exactly one {name} in the archive.")
    with archive.open(matches[0]) as raw:
        text: TextIO = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
        reader = csv.DictReader(text)
        headers = set(reader.fieldnames or [])
        missing = required - headers
        if missing:
            raise FeedValidationError(f"{name} is missing required fields: {', '.join(sorted(missing))}.")
        return list(reader)


def _parse_date(value: str, field: str) -> date:
    if not re.fullmatch(r"\d{8}", value or ""):
        raise FeedValidationError(f"{field} must use GTFS YYYYMMDD format.")
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError as error:
        raise FeedValidationError(f"{field} is not a valid calendar date.") from error


def _date_range(feed_info: list[dict[str, str]], calendar: list[dict[str, str]], calendar_dates: list[dict[str, str]]) -> tuple[date, date]:
    service_starts = [_parse_date(row["start_date"], "calendar.start_date") for row in calendar if row.get("start_date")]
    service_ends = [_parse_date(row["end_date"], "calendar.end_date") for row in calendar if row.get("end_date")]
    for row in calendar_dates:
        if row.get("exception_type") not in {"1", "2"}:
            raise FeedValidationError("calendar_dates.exception_type must be 1 or 2.")
    exception_dates = [_parse_date(row["date"], "calendar_dates.date") for row in calendar_dates if row.get("date") and row["exception_type"] == "1"]
    if not service_starts and not exception_dates:
        raise FeedValidationError("The feed has no calendar service dates.")

    starts = service_starts + exception_dates
    ends = service_ends + exception_dates
    calendar_start = min(starts)
    calendar_end = max(ends)
    info = feed_info[0] if feed_info else {}
    info_start = None
    info_end = None
    if info.get("feed_start_date"):
        info_start = _parse_date(info["feed_start_date"], "feed_info.feed_start_date")
    if info.get("feed_end_date"):
        info_end = _parse_date(info["feed_end_date"], "feed_info.feed_end_date")
    if info_start and info_end and info_end < info_start:
        raise FeedValidationError("feed_info.txt ends before its declared start date.")
    effective_start = max(calendar_start, info_start) if info_start else calendar_start
    effective_end = min(calendar_end, info_end) if info_end else calendar_end
    if effective_end < effective_start:
        raise FeedValidationError("The feed_info date range does not overlap its calendar service dates.")
    return effective_start, effective_end


def validate_archive(path: Path, as_of: date) -> dict[str, object]:
    if not path.is_file():
        raise FeedValidationError(f"GTFS archive not found: {path}")
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as error:
        raise FeedValidationError("The supplied file is not a readable GTFS ZIP archive.") from error

    with archive:
        for entry in archive.namelist():
            member = Path(entry)
            if member.is_absolute() or ".." in member.parts:
                raise FeedValidationError("The archive contains a path outside its root folder.")

        agency = _read_table(archive, "agency.txt", {"agency_name"})
        stops = _read_table(archive, "stops.txt", {"stop_id", "stop_name", "stop_lat", "stop_lon"})
        routes = _read_table(archive, "routes.txt", {"route_id", "route_type"})
        trips = _read_table(archive, "trips.txt", {"route_id", "service_id", "trip_id"})
        stop_times = _read_table(archive, "stop_times.txt", {"trip_id", "stop_id", "stop_sequence", "arrival_time", "departure_time"})
        calendar = _read_table(archive, "calendar.txt", {"service_id", "start_date", "end_date"}, optional=True)
        calendar_dates = _read_table(archive, "calendar_dates.txt", {"service_id", "date", "exception_type"}, optional=True)
        feed_info = _read_table(archive, "feed_info.txt", {"feed_publisher_name"}, optional=True)
        if not calendar and not calendar_dates:
            raise FeedValidationError("The feed needs calendar.txt or calendar_dates.txt service dates.")
        if not agency or not stops or not routes or not trips or not stop_times:
            raise FeedValidationError("Required GTFS tables must each contain at least one record.")

        route_ids = {row["route_id"] for row in routes}
        service_ids = {row["service_id"] for row in calendar} | {row["service_id"] for row in calendar_dates}
        trip_by_id = {row["trip_id"]: row for row in trips}
        stop_ids = {row["stop_id"] for row in stops}
        for trip in trips:
            if trip["route_id"] not in route_ids:
                raise FeedValidationError(f"Trip {trip['trip_id']} references an unknown route.")
            if trip["service_id"] not in service_ids:
                raise FeedValidationError(f"Trip {trip['trip_id']} references an unknown service calendar.")
        for stop_time in stop_times:
            if stop_time["trip_id"] not in trip_by_id or stop_time["stop_id"] not in stop_ids:
                raise FeedValidationError("A stop time references an unknown trip or stop.")
            try:
                if int(stop_time["stop_sequence"]) < 0:
                    raise ValueError
            except ValueError as error:
                raise FeedValidationError("stop_times.stop_sequence must be a non-negative integer.") from error
            for field in ("arrival_time", "departure_time"):
                value = stop_time.get(field, "")
                if not isinstance(value, str) or not re.fullmatch(r"\d{2,3}:[0-5]\d:[0-5]\d", value) or int(value.split(":", 1)[0]) > 99:
                    raise FeedValidationError(f"stop_times.{field} must use GTFS HH:MM:SS format.")

        service_start, service_end = _date_range(feed_info, calendar, calendar_dates)
        if service_start > as_of:
            raise FeedValidationError(
                f"Feed service has not started as of {as_of.isoformat()}; no timetable output was written."
            )
        if service_end < as_of:
            raise FeedValidationError(
                f"Feed service ended {service_end.isoformat()} and is expired as of {as_of.isoformat()}; no timetable output was written."
            )

        south, west, north, east = GOA_BOUNDS
        goa_stop_ids: set[str] = set()
        for stop in stops:
            try:
                latitude, longitude = float(stop["stop_lat"]), float(stop["stop_lon"])
            except ValueError as error:
                raise FeedValidationError(f"Stop {stop['stop_id']} has invalid coordinates.") from error
            if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
                raise FeedValidationError(f"Stop {stop['stop_id']} has coordinates outside the valid range.")
            if south <= latitude <= north and west <= longitude <= east:
                goa_stop_ids.add(stop["stop_id"])

        goa_trip_ids = {row["trip_id"] for row in stop_times if row["stop_id"] in goa_stop_ids}
        goa_route_ids = {trip_by_id[trip_id]["route_id"] for trip_id in goa_trip_ids}
        return {
            "feed_id": "ktcl-goa-static",
            "operator": agency[0]["agency_name"],
            "service_start_date": service_start.isoformat(),
            "service_end_date": service_end.isoformat(),
            "checked_at": as_of.isoformat(),
            "status": "current_static",
            "schedule_type": "static",
            "realtime_available": False,
            "goa_filter_bounds": list(GOA_BOUNDS),
            "counts": {
                "routes_in_archive": len(routes),
                "stops_in_archive": len(stops),
                "trips_in_archive": len(trips),
                "stop_times_in_archive": len(stop_times),
                "routes_with_a_stop_in_goa_filter": len(goa_route_ids),
                "stops_in_goa_filter": len(goa_stop_ids),
                "trips_with_a_stop_in_goa_filter": len(goa_trip_ids),
            },
            "license": "CC BY 4.0; attribute Kadamba Transport Corporation Limited.",
            "limitations": "This is static schedule data, not live bus tracking, service alerts, seat availability or an operator safety notice. Confirm service with Kadamba.",
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Path to a GTFS ZIP downloaded from the official KTCL page.")
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today(), help="Date for feed-expiry validation (YYYY-MM-DD).")
    parser.add_argument("--output", type=Path, help="Optional path to write a JSON validation summary when the feed is current.")
    args = parser.parse_args()
    try:
        summary = validate_archive(args.archive, args.as_of)
    except FeedValidationError as error:
        print(f"GTFS validation rejected: {error}", file=sys.stderr)
        return 2

    rendered = json.dumps(summary, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"Validated static feed summary written to {args.output}.")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
