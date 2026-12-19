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

  return (
    <main className="hub-page">
      <header className="site-header">
        <button aria-label="Back to VAAYA home" className="brand brand-button" onClick={onHome} type="button">
          <span aria-hidden="true" className="brand__mark">v</span>
          <span>vaaya</span>
        </button>
        <nav aria-label="Destination navigation" className="site-nav">
          <a href="#zones">Explore zones</a>
          <a href="#places">Visitor places</a>
          <a href="#community">Community</a>
          <a href="#missions">Missions</a>
          <a href={`/trips?destination=${encodeURIComponent(destination.id)}`}>Plan a trip</a>
          <a className="site-nav__wallet" href="/rewards">Wallet</a>
          <a href="/steward">Steward workspace</a>
          <a href="/review">Steward review</a>
          <a href="/steward/sources">Update source notes</a>
          <a href="/review/sources">Review source notes</a>
          <button className="site-nav__cta" onClick={onHome} type="button">
            All destinations <span aria-hidden="true">↗</span>
          </button>
        </nav>
      </header>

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
          <a className="button button--dark" href="#zones">Explore by area <span aria-hidden="true">↓</span></a>
        </div>
        <div aria-label={`Illustrated overview of ${destination.name}`} className={`hub-art hub-art--${destination.id}`} role="img">
          <div className="hub-art__frame">
            <span className="hub-art__index">FIELD GUIDE / 0{destination.order}</span>
            <span className="hub-art__orbit hub-art__orbit--one" />
            <span className="hub-art__orbit hub-art__orbit--two" />
            <span className="hub-art__landmark"><span>{destination.name}</span></span>
            <span className="hub-art__caption">A place, seen through local context</span>
          </div>
        </div>
      </section>

      <div className="hub-statusbar">
        <span><i /> Official visitor references · {places.length} places</span>
        <span>Place names are sourced; exact map matches are pending</span>
      </div>

      <WeatherPanel destinationId={destination.id} />
      <DestinationContextMap
        coordinateSource={sources.find((source) => source.id === destination.weather_location.coordinate_source_id)}
        destination={destination}
      />
      {destination.id === "goa" && <TransitFeedPanel destinationId={destination.id} />}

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

        {!loading && !error && places.length === 0 && (
          <p className="service-message">No sourced visitor references are available for this destination yet.</p>
        )}
        {!loading && !error && places.length > 0 && (
          <div className="place-grid">
            {places.map((place, index) => {
              const zone = zones.find((candidate) => candidate.id === place.zone_id);
              const placeSources = place.source_ids
                .map((sourceId) => sources.find((source) => source.id === sourceId))
                .filter((source): source is DestinationSource => source !== undefined);
              const osmSearchUrl = `https://www.openstreetmap.org/search?query=${encodeURIComponent(`${place.name}, ${destination.name}, India`)}`;
              const linkedFeatures = place.osm_feature_ids?.filter((featureId) => /^(node|way|relation)\/\d+$/.test(featureId)) ?? [];
              const osmFeatureIds = linkedFeatures.length > 0 ? linkedFeatures : place.osm_feature_id ? [place.osm_feature_id] : [];

              return (
                <article className="place-card" key={place.id}>
                  <span className="place-card__number">{String(index + 1).padStart(2, "0")}</span>
                  <div className="place-card__main">
                    <p className="place-card__eyebrow">{place.category} · {zone?.name ?? destination.name}</p>
                    <h3>{place.name}</h3>
                    <p>{place.summary}</p>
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

      <CommunityReports destinationId={destination.id} destinationName={destination.name} zones={zones} />

      <MissionBoard destinationId={destination.id} destinationName={destination.name} />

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
