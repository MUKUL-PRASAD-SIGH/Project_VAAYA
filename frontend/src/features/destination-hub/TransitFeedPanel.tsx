import { useEffect, useState } from "react";
import { getDestinationTransitFeed, type TransitFeedStatus } from "../../lib/transit";

interface TransitFeedPanelProps {
  destinationId: string;
}

function formatDate(value: string): string {
  return new Date(`${value}T00:00:00Z`).toLocaleDateString(undefined, { dateStyle: "medium", timeZone: "UTC" });
}

export function TransitFeedPanel({ destinationId }: TransitFeedPanelProps) {
  const [feed, setFeed] = useState<TransitFeedStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getDestinationTransitFeed(destinationId, controller.signal)
      .then(setFeed)
      .catch((cause: unknown) => {
        if (cause instanceof DOMException && cause.name === "AbortError") return;
        setError(cause instanceof Error ? cause.message : "Transport schedule information is unavailable.");
      });
    return () => controller.abort();
  }, [destinationId]);

  if (error) return <section aria-label="Public transport schedule status" className="transit-feed-panel section"><p className="service-message">{error}</p></section>;
  if (!feed) return <section aria-label="Public transport schedule status" className="transit-feed-panel section"><p className="service-message">Loading transport schedule status…</p></section>;

  const expired = feed.data_status === "expired";
  return (
    <section aria-labelledby="transit-feed-title" className="transit-feed-panel section">
      <div className="transit-feed-panel__card">
        <div className="transit-feed-panel__copy"><p className="eyebrow">Public transport · {feed.operator}</p><h2 id="transit-feed-title">Goa bus <em>schedules.</em></h2><p>Kadamba has published a static GTFS schedule for trip-planning tools. The indexed service period has expired; this is not live vehicle tracking.</p>
          <dl><div><dt>Feed status</dt><dd className={expired ? "transit-feed-panel__expired" : ""}>{expired ? "Expired static feed" : "Static schedule"}</dd></div><div><dt>Publisher page update</dt><dd>{formatDate(feed.publisher_updated_at)}</dd></div><div><dt>Service period listed</dt><dd>{formatDate(feed.service_start_date)} – {formatDate(feed.service_end_date)}</dd></div></dl>
          <p className="transit-feed-panel__limitation">{feed.limitations}</p>
          <div className="transit-feed-panel__links"><a className="button button--dark" href={feed.route_search_url} rel="noreferrer" target="_blank">Open Kadamba route search ↗</a><a href={feed.source_url} rel="noreferrer" target="_blank">GTFS source and license ↗</a><a href={feed.validation_url} rel="noreferrer" target="_blank">Feed date-range record ↗</a></div>
          <small>{feed.attribution} · {feed.license} · Checked {formatDate(feed.checked_at)}.</small>
        </div>
        <div className="transit-feed-panel__status" aria-label="No route predictions are shown"><span>Schedule snapshot</span><strong>{feed.loaded_route_count}</strong><small>routes loaded into VAAYA</small><b>{feed.realtime_available ? "Realtime feed connected" : "No realtime feed"}</b><p>{expired ? "Old trips are hidden. Use the operator link for current schedules; VAAYA has not verified them." : "Static timetable only. Confirm service with the operator before travelling."}</p></div>
      </div>
    </section>
  );
}
