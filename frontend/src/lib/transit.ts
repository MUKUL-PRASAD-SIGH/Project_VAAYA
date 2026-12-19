export interface TransitFeedStatus {
  feed_id: string;
  destination_id: string;
  operator: string;
  source_url: string;
  route_search_url: string;
  validation_url: string;
  publisher_updated_at: string;
  service_start_date: string;
  service_end_date: string;
  checked_at: string;
  data_status: "current_static" | "expired" | "unavailable";
  schedule_type: "static";
  license: string;
  attribution: string;
  loaded_route_count: number;
  realtime_available: boolean;
  limitations: string;
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export async function getDestinationTransitFeed(destinationId: string, signal?: AbortSignal): Promise<TransitFeedStatus> {
  const response = await fetch(`${apiBaseUrl}/api/v1/destinations/${encodeURIComponent(destinationId)}/transit-feed`, { signal });
  if (!response.ok) {
    let detail = `Transit schedule information returned ${response.status}.`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // Keep the status based message when no JSON error body exists.
    }
    throw new Error(detail);
  }
  return (await response.json()) as TransitFeedStatus;
}
