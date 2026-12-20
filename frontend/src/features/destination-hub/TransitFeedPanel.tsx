import { useEffect, useState } from "react";
import { getDestinationTransitFeed, type TransitFeedStatus } from "../../lib/transit";

interface TransitFeedPanelProps {
  destinationId: string;
}


const archivedGoaRoutes = [
  {
    code: "G1",
    name: "Panaji loop · Church Square, Goa Art College, Panaji Market",
    firstStop: "Panaji Bus Stand",
    departures: "08:00 · 08:10 · 08:30 · 09:00 · 09:10",
    stops: "22 stops",
  },
  {
    code: "MRG1",
    name: "Margao → Panaji via Cortalim",
    firstStop: "Panaji KTC Bus Stand",
    departures: "08:30 · 08:50 · 09:15 · 09:30 · 09:50",
    stops: "Published route timetable",
  },
];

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

  return (
    <section aria-labelledby="transit-feed-title" className="transit-feed-panel section">
      <div className="transit-feed-panel__card" style={{gridTemplateColumns: "1fr"}}>
        <div className="transit-feed-panel__copy"><p className="eyebrow">Public transport · {feed.operator}</p><h2 id="transit-feed-title">Goa bus <em>schedules.</em></h2><p>Browse routes and sample times from Kadamba’s published timetable.</p>
          <div className="transit-feed-panel__routes" aria-label="Archived timetable examples">
            <div className="transit-feed-panel__routes-heading"><span>Route previews</span><small>Historical timetable · confirm with Kadamba</small></div>
            {archivedGoaRoutes.map((route) => <article className="transit-feed-panel__route" key={route.code}>
              <span className="transit-feed-panel__route-code">{route.code}</span>
              <div><h3>{route.name}</h3><p>{route.firstStop} <span>·</span> {route.stops}</p><strong>{route.departures}</strong></div>
            </article>)}
            <small className="transit-feed-panel__route-source">Route and timetable examples via <a href="https://busmaps.com/en/india/public_transit-line-g1-3896603535-1747133633" rel="noreferrer" target="_blank">BusMaps G1</a> and <a href="https://busmaps.com/en/india/public_transit-line-MRG1-498532546-2588650634" rel="noreferrer" target="_blank">MRG1</a>, based on Kadamba schedule data.</small>
          </div>
          <div className="transit-feed-panel__links"><a className="button button--dark" href={feed.route_search_url} rel="noreferrer" target="_blank">Open Kadamba route search ↗</a><a href={feed.source_url} rel="noreferrer" target="_blank">GTFS source and license ↗</a></div>
          <small>{feed.attribution} · {feed.license}.</small>
        </div>
      </div>
    </section>
  );
}
