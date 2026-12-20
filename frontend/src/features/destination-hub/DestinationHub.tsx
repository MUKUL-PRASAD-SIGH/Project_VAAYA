import { Save, remember } from "../../Explore";
import { Layers } from "../../Reels";
import { SiteHeader } from "../../SiteHeader";
import { Discover } from "../../Discover";
import { useEffect, useState } from "react";
import type { Destination } from "../../lib/destinations";
import { WeatherPanel } from "../weather/WeatherPanel";
import { DestinationContextMap } from "./DestinationContextMap";
import { CommunityReports } from "../reports/CommunityReports";
import { MissionBoard } from "../missions/MissionBoard";
import { ImpactDashboard } from "../rewards/ImpactDashboard";
import { TransitFeedPanel } from "./TransitFeedPanel";
import { SourceNotesPanel } from "../sources/SourceNotesPanel";
import {
  getDestinationPlaces,
  getDestinationSources,
  type DestinationPlace,
  type DestinationSource,
} from "../../lib/places";
import { getDestinationZones, type DestinationZone } from "../../lib/zones";

interface DestinationHubProps {
  destination: Destination;
  onHome: () => void;
}

export function DestinationHub({ destination, onHome }: DestinationHubProps) {
  const [area,choose]=useState(new URLSearchParams(location.search).get("zone")||"");
  useEffect(()=>{remember("guide",destination.id)},[destination.id]);
  const [zones, setZones] = useState<DestinationZone[]>([]);
  const [places, setPlaces] = useState<DestinationPlace[]>([]);
  const [sources, setSources] = useState<DestinationSource[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    Promise.all([
      getDestinationZones(destination.id, controller.signal),
      getDestinationPlaces(destination.id, controller.signal),
      getDestinationSources(destination.id, controller.signal),
    ])
      .then(([nextZones, nextPlaces, nextSources]) => {
        setZones(nextZones);
        setPlaces(nextPlaces);
        setSources(nextSources);
      })
      .catch((cause: unknown) => {
        if (cause instanceof DOMException && cause.name === "AbortError") return;
        setError(cause instanceof Error ? cause.message : "Zone information is unavailable.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [destination.id]);

  const active=zones.some(z=>z.id===area)?area:"";
  const visible=places.filter(p=>!active||p.zone_id===active);
  useEffect(()=>{
    if(!loading&&location.hash)requestAnimationFrame(()=>document.getElementById(location.hash.slice(1))?.scrollIntoView());
  },[loading,places]);
  return (
    <main className="hub-page">
      <SiteHeader label="Destination navigation" onHome={onHome}>
        <a href={`/trips?destination=${encodeURIComponent(destination.id)}`}>Plan a trip</a>
        <a className="site-nav__wallet" href="/rewards">Wallet</a>
        <a href="/steward">Steward workspace</a>
        <a href="/review">Steward review</a>
        <a href="/steward/sources">Update source notes</a>
        <a href="/review/sources">Review source notes</a>
        <button className="site-nav__cta" onClick={onHome} type="button">
            All destinations <span aria-hidden="true">↗</span>
          </button>
      </SiteHeader>

      <section className={`hub-hero hub-hero--${destination.id}`}>
        <div className="hub-hero__copy">
          <button className="hub-back" onClick={onHome} type="button">← All destinations</button>
          <p className="eyebrow">Destination field guide · curated preview</p>
          <p className="hub-hero__region">{destination.region}</p>
          <h1>{destination.name}<br /><em>{destination.tagline}</em></h1>
          <p className="hub-hero__summary">{destination.summary}</p>
          <div className="hub-focus">
            {destination.focus.map((item) => <span key={item}>{item}</span>)}
          </div>
          <Save id={destination.id}/> <a className="pill" href="#community">Community</a> <a className="button button--dark" href="#zones">Explore by area <span aria-hidden="true">↓</span></a>
        </div>
        <div className={`hub-art hub-art--${destination.id}`} aria-hidden="true">
          <span>Field guide / 0{destination.order}</span>
          <strong>{destination.region}</strong>
        </div>
      </section>

      <nav className="guide-index section" aria-label="In this guide">
        <a href="#weather-title">Weather</a>
        <a href="#context-map-title">Map</a>
        <a href="#zones">Explore zones</a>
        <a href="#places">Visitor places</a>
        <a href="#source-notes-title">Source notes</a>
        <a href="#community">Community</a>
        <a href="#missions">Missions</a>
      </nav>
      <div className="hub-statusbar">
        <span><i /> Official visitor references · {places.length} places</span>
        <span>Place names are sourced; exact map matches are pending</span>
      </div>

      <WeatherPanel destinationId={destination.id} />
      <div className="section chips areas"><button aria-pressed={!active} onClick={()=>choose("")}>All areas</button>{zones.map(z=><button key={z.id} aria-pressed={z.id===active} onClick={()=>choose(z.id)}>{z.name}</button>)}</div>
      <div className="atlas"><DestinationContextMap
        coordinateSource={sources.find((source) => source.id === destination.weather_location.coordinate_source_id)}
        destination={destination}
      />
      <Layers id={destination.id} area={active} places={visible}/></div>
      {destination.id === "goa" && <TransitFeedPanel destinationId={destination.id} />}

      <Discover area={active} key={destination.id} id={destination.id} />
      <section aria-labelledby="zones-title" className="hub-section section" id="zones">
        <div className="hub-section__heading">
          <div>
            <p className="eyebrow">Get to know the area</p>
            <h2 id="zones-title">Explore by <em>zone.</em></h2>
          </div>
          <p>These starter areas follow the project’s public-visitor scope. Boundaries and place details still need source review.</p>
        </div>

        {loading && <p className="service-message" role="status">Loading starter areas…</p>}
        {error && <p className="service-message service-message--error" role="alert">{error}</p>}
        {!loading && !error && zones.length === 0 && (
          <p className="service-message">No starter areas are available for this destination yet.</p>
        )}
        {!loading && !error && zones.length > 0 && (
          <div className="zone-grid">
            {zones.map((zone, index) => (
              <article className="zone-card" key={zone.id}>
                <span className="zone-card__number">{String(index + 1).padStart(2, "0")}</span>
                <div>
                  <p className="zone-card__eyebrow">{destination.name} · starter area</p>
                  <h3>{zone.name}</h3>
                  <p>{zone.summary}</p>
                  <small>{zone.scope_note}</small>
                  <button className="pill" aria-pressed={active===zone.id} onClick={()=>{choose(zone.id);document.querySelector(".areas")?.scrollIntoView()}}>View area ↑</button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section aria-labelledby="places-title" className="hub-section section hub-places" id="places">
        <div className="hub-section__heading">
          <div>
            <p className="eyebrow">Places to explore</p>
            <h2 id="places-title">Local <em>field notes.</em></h2>
          </div>
          <p>Names come from the linked tourism sources. Opening, access, safety, and live service information are not implied.</p>
        </div>

        {!loading && !error && visible.length === 0 && (
          <p className="service-message">No sourced visitor references are available for this destination yet.</p>
        )}
        {!loading && !error && visible.length > 0 && (
          <div className="place-grid">
            {visible.map((place, index) => {
              const zone = zones.find((candidate) => candidate.id === place.zone_id);
              const placeSources = place.source_ids
                .map((sourceId) => sources.find((source) => source.id === sourceId))
                .filter((source): source is DestinationSource => source !== undefined);
              const osmSearchUrl = `https://www.openstreetmap.org/search?query=${encodeURIComponent(`${place.name}, ${destination.name}, India`)}`;
              const linkedFeatures = place.osm_feature_ids?.filter((featureId) => /^(node|way|relation)\/\d+$/.test(featureId)) ?? [];
              const osmFeatureIds = linkedFeatures.length > 0 ? linkedFeatures : place.osm_feature_id ? [place.osm_feature_id] : [];

              return (
                <article id={"place-"+place.id} className="place-card" key={place.id}>
                  <span className="place-card__number">{String(index + 1).padStart(2, "0")}</span>
                  <div className="place-card__main">
                    <p className="place-card__eyebrow">{place.category} · {zone?.name ?? destination.name}</p>
                    <h3>{place.name}</h3>
                    <p>{place.summary}</p>
                    <small>Curated reference · Checked {place.checked_at}</small>
                    <div className="place-card__sources">
                      {placeSources.map((source) => (
                        <a href={source.url} key={source.id} rel="noreferrer" target="_blank">{source.name} ↗</a>
                      ))}
                    </div>
                    <div className="place-card__mapline">
                      {osmFeatureIds.length > 0 ? <><span>Candidate OSM references · geometry review pending</span>{osmFeatureIds.map((featureId) => <a href={`https://www.openstreetmap.org/${featureId}`} key={featureId} rel="noreferrer" target="_blank">{featureId.replace("/", " ")} ↗</a>)}{place.osm_reference_url && <a href={place.osm_reference_url} rel="noreferrer" target="_blank">ID cross-reference ↗</a>}</> : <><span>Map feature match pending</span><a href={osmSearchUrl} rel="noreferrer" target="_blank">Search OpenStreetMap ↗</a></>}
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
        <p className="place-attribution">Map search: © OpenStreetMap contributors, ODbL. Visitor names link to official tourism references; they are not operational status reports.</p>
      </section>

      <SourceNotesPanel destinationId={destination.id} destinationName={destination.name} />

      <CommunityReports area={active} destinationId={destination.id} destinationName={destination.name} zones={zones} />

      <MissionBoard area={active} destinationId={destination.id} destinationName={destination.name} />

      <section aria-label="Destination activity preview" className="hub-activity section">
        <article className="hub-panel hub-panel--accent">
          <span className="hub-panel__icon">02</span>
          <p className="eyebrow">Community missions</p>
          <h3>Make a little good happen.</h3>
          <p>Only activities with confirmed permission and independent review can recruit volunteers.</p>
          <a className="hub-panel__status" href="#missions">See open missions ↓</a>
        </article>
        <ImpactDashboard destinationId={destination.id} />
      </section>

      <footer className="site-footer">
        <a
          className="brand brand--footer"
          href="/"
          onClick={(event) => {
            if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            onHome();
          }}
        >
          <span aria-hidden="true" className="brand__mark">v</span><span>vaaya</span>
        </a>
        <p>See destinations as they are. Join the people making them better.</p>
        <span>BUILT AROUND PLACE & PEOPLE</span>
      </footer>
    </main>
  );
}
