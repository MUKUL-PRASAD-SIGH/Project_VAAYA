export interface DestinationPlace {
  id: string;
  destination_id: string;
  zone_id: string;
  name: string;
  category: string;
  summary: string;
  source_ids: string[];
  osm_feature_id: string | null;
  osm_feature_ids?: string[];
  osm_reference_url?: string | null;
  geography_status: string;
  checked_at: string;
}

export interface DestinationSource {
  id: string;
  name: string;
  url: string;
  source_type: string;
  destination_ids: string[];
  checked_at: string | null;
  license: string | null;
  attribution: string | null;
  limitations: string;
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export async function getDestinationPlaces(
  destinationId: string,
  signal?: AbortSignal,
): Promise<DestinationPlace[]> {
  const response = await fetch(
    `${apiBaseUrl}/api/v1/destinations/${encodeURIComponent(destinationId)}/places`,
    { signal },
  );

  if (!response.ok) {
    throw new Error(`Place information returned ${response.status}.`);
  }

  return (await response.json()) as DestinationPlace[];
}

export async function getDestinationSources(
  destinationId: string,
  signal?: AbortSignal,
): Promise<DestinationSource[]> {
  const response = await fetch(
    `${apiBaseUrl}/api/v1/destinations/${encodeURIComponent(destinationId)}/sources`,
    { signal },
  );

  if (!response.ok) {
    throw new Error(`Source information returned ${response.status}.`);
  }

  return (await response.json()) as DestinationSource[];
}
