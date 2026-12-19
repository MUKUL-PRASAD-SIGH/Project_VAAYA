export interface TripImpactExplanation {
  summary: string;
  model_id: string;
  generated_at: string;
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export async function bedrockTripExplanationsEnabled(signal?: AbortSignal): Promise<boolean> {
  const response = await fetch(`${apiBaseUrl}/api/v1/trip-impact/explanation/status`, { signal });
  if (!response.ok) return false;
  const result = (await response.json()) as { enabled?: boolean };
  return result.enabled === true;
}

export async function createTripImpactExplanation(input: {
  destinationId: string;
  impactedPlaceId: string;
  alternativePlaceId: string | null;
  sourceId: string | null;
}): Promise<TripImpactExplanation> {
  const response = await fetch(`${apiBaseUrl}/api/v1/trip-impact/explanation`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      destination_id: input.destinationId,
      impacted_place_id: input.impactedPlaceId,
      alternative_place_id: input.alternativePlaceId,
      source_id: input.sourceId,
      event_label: "DEMO / SIMULATED",
    }),
  });
  if (!response.ok) {
    let detail = `Bedrock explanation returned ${response.status}.`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // Keep the status-based fallback for empty or non-JSON responses.
    }
    throw new Error(detail);
  }
  return (await response.json()) as TripImpactExplanation;
}
