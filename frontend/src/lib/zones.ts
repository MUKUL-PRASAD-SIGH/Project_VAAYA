export interface DestinationZone {
  id: string;
  destination_id: string;
  name: string;
  summary: string;
  scope_note: string;
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export async function getDestinationZones(
  destinationId: string,
  signal?: AbortSignal,
): Promise<DestinationZone[]> {
  const response = await fetch(
    `${apiBaseUrl}/api/v1/destinations/${encodeURIComponent(destinationId)}/zones`,
    { signal },
  );

  if (!response.ok) {
    throw new Error(`Zone information returned ${response.status}.`);
  }

  return (await response.json()) as DestinationZone[];
}
