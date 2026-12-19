export interface Destination {
  id: string;
  name: string;
  region: string;
  tagline: string;
  summary: string;
  focus: string[];
  demo_focus: boolean;
  order: number;
  weather_location: {
    label: string;
    latitude: number;
    longitude: number;
    timezone: string;
    scope_note: string;
    coordinate_source_id: string;
  };
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export async function getDestinations(signal?: AbortSignal): Promise<Destination[]> {
  const response = await fetch(`${apiBaseUrl}/api/v1/destinations`, { signal });

  if (!response.ok) {
    throw new Error(`The destination service returned ${response.status}.`);
  }

  return (await response.json()) as Destination[];
}
