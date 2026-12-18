import { useEffect, useState } from "react";
import { getDestinationWeather, type DestinationWeather } from "../../lib/weather";

interface WeatherPanelProps {
  destinationId: string;
}

const weatherDescriptions: Record<number, string> = {
  0: "Clear sky",
  1: "Mainly clear",
  2: "Partly cloudy",
  3: "Overcast",
  45: "Fog",
  48: "Rime fog",
  51: "Light drizzle",
  53: "Drizzle",
  55: "Dense drizzle",
  56: "Freezing drizzle",
  57: "Heavy freezing drizzle",
  61: "Light rain",
  63: "Rain",
  65: "Heavy rain",
  66: "Freezing rain",
  67: "Heavy freezing rain",
  71: "Light snow",
  73: "Snow",
  75: "Heavy snow",
  77: "Snow grains",
  80: "Light rain showers",
  81: "Rain showers",
  82: "Heavy rain showers",
  85: "Light snow showers",
  86: "Heavy snow showers",
  95: "Thunderstorm",
  96: "Thunderstorm with hail",
  99: "Thunderstorm with heavy hail",
};

function formatValue(value: number | undefined, precision = 0): string {
  return value === undefined ? "—" : value.toFixed(precision);
}

export function WeatherPanel({ destinationId }: WeatherPanelProps) {
  const [weather, setWeather] = useState<DestinationWeather | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setWeather(null);
    setLoading(true);
    setError(null);

    getDestinationWeather(destinationId, controller.signal)
      .then(setWeather)
      .catch((cause: unknown) => {
        if (cause instanceof DOMException && cause.name === "AbortError") return;
        setError(cause instanceof Error ? cause.message : "Weather information is unavailable.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [destinationId]);

  const description = weather?.weather_code === null || weather?.weather_code === undefined
    ? "Forecast unavailable"
    : weatherDescriptions[weather.weather_code] ?? "Conditions available from source";

  return (
    <section aria-labelledby="weather-title" className="weather-panel section">
      <div className="weather-panel__heading">
        <div>
          <p className="eyebrow">Conditions from a forecast model</p>
          <h2 id="weather-title">Weather <em>context.</em></h2>
        </div>
        {weather && (
          <span className={`weather-status weather-status--${weather.status}`}>
            {weather.status === "fresh" ? "Recently fetched" : weather.status === "stale" ? "Last response · stale" : "Unavailable"}
          </span>
        )}
      </div>

      {loading && <p className="service-message" role="status">Fetching forecast context…</p>}
      {!loading && error && <p className="service-message service-message--error" role="alert">{error}</p>}
      {!loading && weather?.status === "unavailable" && (
        <p className="service-message">{weather.message ?? "Weather data is temporarily unavailable."}</p>
      )}
      {!loading && weather && weather.status !== "unavailable" && (
        <div className="weather-panel__content">
          <div className="weather-panel__primary">
            <p className="weather-panel__location">{weather.location_label}</p>
            <p className="weather-panel__temperature">
              {formatValue(weather.temperature?.value)}<span>{weather.temperature?.unit ?? "°C"}</span>
            </p>
            <p className="weather-panel__description">{description}</p>
            <p className="weather-panel__feels">Feels like {formatValue(weather.apparent_temperature?.value)}{weather.apparent_temperature?.unit ?? "°C"}</p>
          </div>
          <dl className="weather-metrics">
            <div><dt>Humidity</dt><dd>{formatValue(weather.relative_humidity?.value)}{weather.relative_humidity?.unit ?? "%"}</dd></div>
            <div><dt>Precipitation</dt><dd>{formatValue(weather.precipitation?.value, 1)} {weather.precipitation?.unit ?? "mm"}</dd></div>
            <div><dt>Wind</dt><dd>{formatValue(weather.wind_speed?.value)} {weather.wind_speed?.unit ?? "km/h"}</dd></div>
            <div><dt>Model time</dt><dd>{weather.observed_at ?? "—"} <span>{weather.timezone}</span></dd></div>
          </dl>
        </div>
      )}

      {weather && (
        <div className="weather-panel__footnote">
          <p>{weather.scope_note} Model data is not a local instrument reading or an official safety, opening, or access advisory.</p>
          <p>
            {weather.fetched_at && <>Fetched {new Date(weather.fetched_at).toLocaleString()} · </>}
            <a href={weather.source_url} rel="noreferrer" target="_blank">{weather.attribution} ↗</a>
          </p>
        </div>
      )}
    </section>
  );
}
