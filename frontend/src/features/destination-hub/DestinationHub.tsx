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
  const nearby = places.filter(p => !active || p.zone_id === active);
  const [placeId, selectPlace] = useState(new URLSearchParams(location.search).get("place") || "");
  const selected = nearby.find(p => p.id === placeId);
  const visible = selected ? [selected] : nearby;
  const [question, ask] = useState("");
  const [answer, reply] = useState("");
  const areaName = zones.find(z => z.id === active)?.name ?? destination.name;
  function selectLocation(zone: string, place: string) {
    choose(zone);
    selectPlace(place);
    ask("");
    reply("");
    const url = new URL(location.href);
    if (zone) url.searchParams.set("zone", zone); else url.searchParams.delete("zone");
    if (place) url.searchParams.set("place", place); else url.searchParams.delete("place");
    history.replaceState(history.state, "", url);
  }
  function answerQuestion() {
    const q = question.trim().toLowerCase();
    const match = nearby.find(p => q.includes(p.name.toLowerCase()));
    if (/weather|rain|temperature/.test(q)) reply("Open Weather for the destination forecast.");
    else if (/mission|volunteer|clean.?up/.test(q)) reply("Open Missions to see community activities in " + areaName + ".");
    else if (/bus|transit|transport/.test(q) && destination.id === "goa") reply("Open Bus schedules for Kadamba route examples and times.");
    else if (/near|else|visit|explore|beaches/.test(q)) reply("Places in " + areaName + ": " + (nearby.map(p => p.name).join(", ") || "No listings yet") + ".");
    else if (match || (selected && /about|describe|tell|where/.test(q))) {
      const place = match ?? selected!;
      reply(place.name + " · " + areaName + ". " + place.summary);
    } else reply("Try asking about a listed place, nearby beaches, the weather or local missions.");
  }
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
          <p className="eyebrow">Destination guide</p>
          <p className="hub-hero__region">{destination.region}</p>
          <h1>{destination.name}<br /><em>{destination.tagline}</em></h1>
          <p className="hub-hero__summary">{destination.summary}</p>
          <div className="hub-focus">
            {destination.focus.map((item) => <span key={item}>{item}</span>)}
          </div>
          <Save id={destination.id}/> <a className="pill" href="#community">Community</a> <a className="button button--dark" href="#zones">Explore by area <span aria-hidden="true">↓</span></a>
        </div>
        <div className={`hub-art hub-art--${destination.id}`} aria-hidden="true">
          
          <strong>{destination.region}</strong>
        </div>
      </section>

      <section className="section hub-section" id="zones">
        <p className="eyebrow">{destination.name} · Local guide</p><h2>Where are you visiting?</h2>
        {error && <p role="alert">{error}</p>}
        <div className="visitor-controls">
          <label>Area<select value={active} disabled={loading} onChange={e => selectLocation(e.target.value, "")}>
            <option value="">All areas</option>{zones.map(z => <option key={z.id} value={z.id}>{z.name}</option>)}
          </select></label>
          <label>Beach or place<select disabled={!active} value={selected?.id ?? ""} onChange={e => selectLocation(active, e.target.value)}>
            <option value="">All places in area</option>{nearby.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select></label>
        </div>
        <form className="visitor-guide" onSubmit={e => { e.preventDefault(); answerQuestion(); }}>
          <label htmlFor="visitor-question">Ask about {selected?.name ?? areaName}</label>
          <input id="visitor-question" value={question} onChange={e => ask(e.target.value)} placeholder="What else can I visit nearby?" />
          <button className="button button--dark" disabled={!question.trim()}>Ask guide</button>
          <p role="status">{answer}</p>
        </form>
      </section>
      <nav className="guide-index section" aria-label="In this guide">
        <a href="#weather-title">Weather</a>
        <a href="#context-map-title">Map</a>
        <a href="#zones">Area guide</a><a href="#reels">Reels</a>{destination.id === "goa" && <a href="#transit-feed-title">Bus schedules</a>}<a href="#impact-preview">Impact</a>
        <a href="#places">Visitor places</a>
        <a href="#source-notes-title">Source notes</a>
        <a href="#community">Community</a>
        <a href="#missions">Missions</a>
      </nav>
      <WeatherPanel destinationId={destination.id} />
      <div className="atlas"><DestinationContextMap
        coordinateSource={sources.find((source) => source.id === destination.weather_location.coordinate_source_id)}
        destination={destination}
      />
      <Layers id={destination.id} area={active} places={visible}/></div>
      {destination.id === "goa" && <TransitFeedPanel destinationId={destination.id} />}

      <Discover area={active} key={destination.id} id={destination.id} />
      <section aria-labelledby="places-title" className="hub-section section hub-places" id="places">
        <div className="hub-section__heading">
          <div>
            <p className="eyebrow">Places to explore</p>
            <h2 id="places-title">Local <em>field notes.</em></h2>
          </div>
          <p>{selected?.name ?? areaName}</p>
        </div>

        {!loading && !error && visible.length === 0 && (
          <p className="service-message">No sourced visitor references are available for this destination yet.</p>
        )}
        {!loading && !error && visible.length > 0 && (
          <div className="place-grid">
            {visible.map((place) => {
              const zone = zones.find((candidate) => candidate.id === place.zone_id);
              const osmSearchUrl = `https://www.openstreetmap.org/search?query=${encodeURIComponent(`${place.name}, ${destination.name}, India`)}`;

              return (
                <article id={"place-"+place.id} className="place-card" key={place.id}>

                  <div className="place-card__main">
                    <p className="place-card__eyebrow">{place.category} · {zone?.name ?? destination.name}</p>
                    <h3>{place.name}</h3>
                    <a href={osmSearchUrl} target="_blank" rel="noreferrer">Find on map ↗</a>
                  </div>
                </article>
              );
            })}
          </div>
        )}
        <p className="place-attribution">© OpenStreetMap contributors</p>
      </section>

      <SourceNotesPanel destinationId={destination.id} destinationName={destination.name} />

      <CommunityReports area={active} destinationId={destination.id} destinationName={destination.name} zones={zones} />

      <MissionBoard area={active} destinationId={destination.id} destinationName={destination.name} />

      <section id="impact-preview" aria-label="Destination activity preview" className="hub-activity section">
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
