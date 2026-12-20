import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from botocore.exceptions import BotoCoreError, ClientError

from app.schemas.destination import Destination
from app.schemas.weather import DestinationWeather, WeatherMeasure
from app.services.aws_storage import dynamodb_resource

FORECAST_ENDPOINT = "https://api.open-meteo.com/v1/forecast"
ATTRIBUTION = "Weather data by Open-Meteo.com"
CACHE_SECONDS = 600

CURRENT_FIELDS = (
    "temperature_2m,apparent_temperature,relative_humidity_2m,"
    "precipitation,weather_code,wind_speed_10m,is_day"
)


@dataclass
class CachedWeather:
    payload: dict[str, Any]
    fetched_at: datetime


_cache: dict[str, CachedWeather] = {}
_cache_lock = Lock()
_fetch_locks: dict[str, Lock] = {}


def _request_url(destination: Destination) -> str:
    location = destination.weather_location
    query = urlencode(
        {
            "latitude": f"{location.latitude:.5f}",
            "longitude": f"{location.longitude:.5f}",
            "current": CURRENT_FIELDS,
            "timezone": location.timezone,
            "forecast_days": "1",
        }
    )
    return f"{FORECAST_ENDPOINT}?{query}"


def _measure(current: dict[str, Any], units: dict[str, Any], value_key: str) -> WeatherMeasure:
    value = current[value_key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Weather provider returned a non-numeric value for {value_key}.")
    return WeatherMeasure(value=float(value), unit=str(units[value_key]))


def _fetch(destination: Destination) -> CachedWeather:
    request_url = _request_url(destination)
    request = Request(
        request_url,
        headers={"User-Agent": "VAAYA/0.1 (source-aware destination guide)"},
    )
    with urlopen(request, timeout=8) as response:
        result = json.loads(response.read().decode("utf-8"))

    current = result["current"]
    units = result["current_units"]
    payload = {
        "observed_at": str(current["time"]),
        "temperature": _measure(current, units, "temperature_2m").model_dump(),
        "apparent_temperature": _measure(current, units, "apparent_temperature").model_dump(),
        "relative_humidity": _measure(current, units, "relative_humidity_2m").model_dump(),
        "precipitation": _measure(current, units, "precipitation").model_dump(),
        "wind_speed": _measure(current, units, "wind_speed_10m").model_dump(),
        "weather_code": int(current["weather_code"]),
        "is_day": bool(current["is_day"]),
    }
    return CachedWeather(payload=payload, fetched_at=datetime.now(timezone.utc))


def _weather_response(
    destination: Destination,
    status: str,
    cached: CachedWeather | None,
    message: str | None = None,
) -> DestinationWeather:
    location = destination.weather_location
    payload = cached.payload if cached else {}
    return DestinationWeather(
        destination_id=destination.id,
        status=status,
        location_label=location.label,
        latitude=location.latitude,
        longitude=location.longitude,
        timezone=location.timezone,
        scope_note=location.scope_note,
        coordinate_source_id=location.coordinate_source_id,
        provider="Open-Meteo Forecast API",
        attribution=ATTRIBUTION,
        source_url=_request_url(destination),
        observed_at=payload.get("observed_at"),
        fetched_at=cached.fetched_at if cached else None,
        **{key: WeatherMeasure.model_validate(value) for key, value in payload.items() if key in {
            "temperature", "apparent_temperature", "relative_humidity", "precipitation", "wind_speed"
        }},
        weather_code=payload.get("weather_code"),
        is_day=payload.get("is_day"),
        message=message,
    )


def _read_shared_cache(destination_id: str) -> CachedWeather | None:
    table_name = os.getenv("VAAYA_WEATHER_CACHE_TABLE", "").strip()
    if not table_name:
        return None
    try:
        item = dynamodb_resource().Table(table_name).get_item(
            Key={"entity_key": f"weather#{destination_id}"}
        ).get("Item")
        if not item or "payload" not in item or "fetched_at" not in item:
            return None
        return CachedWeather(
            payload=json.loads(item["payload"]),
            fetched_at=datetime.fromisoformat(item["fetched_at"]),
        )
    except (BotoCoreError, ClientError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def _write_shared_cache(destination_id: str, cached: CachedWeather) -> None:
    table_name = os.getenv("VAAYA_WEATHER_CACHE_TABLE", "").strip()
    if not table_name:
        return
    try:
        dynamodb_resource().Table(table_name).put_item(
            Item={
                "entity_key": f"weather#{destination_id}",
                "status": "fresh",
                "last_checked_at": cached.fetched_at.isoformat(),
                "fetched_at": cached.fetched_at.isoformat(),
                "expires_at": int(cached.fetched_at.timestamp()) + 7 * 86400,
                "payload": json.dumps(cached.payload),
            }
        )
    except (BotoCoreError, ClientError, TypeError, ValueError):
        pass


def get_destination_weather(destination: Destination) -> DestinationWeather:
    with _cache_lock:
        fetch_lock = _fetch_locks.setdefault(destination.id, Lock())

    with fetch_lock:
        now = datetime.now(timezone.utc)
        with _cache_lock:
            cached = _cache.get(destination.id)
        if not cached:
            cached = _read_shared_cache(destination.id)
            if cached:
                with _cache_lock:
                    _cache[destination.id] = cached
        if cached and (now - cached.fetched_at).total_seconds() < CACHE_SECONDS:
            return _weather_response(destination, "fresh", cached)

        try:
            fresh = _fetch(destination)
        except (HTTPError, URLError, TimeoutError, OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            with _cache_lock:
                cached = _cache.get(destination.id)
            if not cached:
                cached = _read_shared_cache(destination.id)
            if cached:
                return _weather_response(destination, "stale", cached, "Showing the last successful model response.")
            return _weather_response(
                destination,
                "unavailable",
                None,
                "Weather data is temporarily unavailable. Please try again later.",
            )

        with _cache_lock:
            _cache[destination.id] = fresh
        _write_shared_cache(destination.id, fresh)
        return _weather_response(destination, "fresh", fresh)
