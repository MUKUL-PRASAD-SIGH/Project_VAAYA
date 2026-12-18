export interface WeatherMeasure {
  value: number;
  unit: string;
}

export interface DestinationWeather {
  destination_id: string;
  status: "fresh" | "stale" | "unavailable";
  location_label: string;
  latitude: number;
  longitude: number;
  timezone: string;
  scope_note: string;
  coordinate_source_id: string;
  provider: string;
  attribution: string;
  source_url: string;
  observed_at: string | null;
  fetched_at: string | null;
  temperature: WeatherMeasure | null;
  apparent_temperature: WeatherMeasure | null;
  relative_humidity: WeatherMeasure | null;
  precipitation: WeatherMeasure | null;
  wind_speed: WeatherMeasure | null;
  weather_code: number | null;
  is_day: boolean | null;
  message: string | null;
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export async function getDestinationWeather(
  destinationId: string,
  signal?: AbortSignal,
): Promise<DestinationWeather> {
  const response = await fetch(
    `${apiBaseUrl}/api/v1/destinations/${encodeURIComponent(destinationId)}/weather`,
    { signal },
  );

  if (!response.ok) {
    throw new Error(`Weather information returned ${response.status}.`);
  }

  return (await response.json()) as DestinationWeather;
}
