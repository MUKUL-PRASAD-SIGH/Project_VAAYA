import { SiteHeader } from "../../SiteHeader";
import { useEffect, useMemo, useState } from "react";
import { getDestinations, type Destination } from "../../lib/destinations";
import { getDestinationPlaces, getDestinationSources, type DestinationPlace, type DestinationSource } from "../../lib/places";
import { createSavedTrip, persistSavedTrip, readSavedTrip, type SavedTrip, type TripStop } from "../../lib/trips";
import { bedrockTripExplanationsEnabled, createTripImpactExplanation, type TripImpactExplanation } from "../../lib/tripExplanation";

function stopFor(place: DestinationPlace, sources: DestinationSource[]): TripStop {
  const linked = place.source_ids.map((id) => sources.find((source) => source.id === id)).filter((source): source is DestinationSource => source !== undefined);
  const stopId = typeof crypto.randomUUID === "function" ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  return { stop_id: stopId, place_id: place.id, source_ids: linked.map((source) => source.id), source_names: linked.map((source) => source.name) };
}

function initialTrip(): SavedTrip {
  const requestedDestination = new URLSearchParams(window.location.search).get("destination");
  const supported = ["gulmarg", "goa", "rann_of_kutch", "kaziranga"];
  const validRequested = requestedDestination && supported.includes(requestedDestination) ? requestedDestination : null;
  const saved = readSavedTrip();
  if (saved) {
    if (validRequested && saved.stops.length === 0 && saved.destination_id !== validRequested) {
      return { ...saved, destination_id: validRequested, last_impact: null };
    }
    return saved;
  }
  return createSavedTrip(validRequested ?? "goa");
}

export function TripPlanner() {
  const [trip, setTrip] = useState<SavedTrip>(initialTrip);
  const [destinations, setDestinations] = useState<Destination[]>([]);
  const [places, setPlaces] = useState<DestinationPlace[]>([]);
  const [sources, setSources] = useState<DestinationSource[]>([]);
  const [selectedImpactStop, setSelectedImpactStop] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [bedrockEnabled, setBedrockEnabled] = useState(false);
  const [explanation, setExplanation] = useState<TripImpactExplanation | null>(null);
  const [explanationError, setExplanationError] = useState<string | null>(null);
  const [explaining, setExplaining] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const catalog = await getDestinations(controller.signal);
        const placePacks = await Promise.all(catalog.map((destination) => getDestinationPlaces(destination.id, controller.signal)));
        const sourcePacks = await Promise.all(catalog.map((destination) => getDestinationSources(destination.id, controller.signal)));
        setDestinations(catalog);
        setPlaces(placePacks.flat());
        setSources(sourcePacks.flat());
      } catch (cause) {
        if (cause instanceof DOMException && cause.name === "AbortError") return;
        setError(cause instanceof Error ? cause.message : "The destination catalogue is unavailable.");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void load();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void bedrockTripExplanationsEnabled(controller.signal).then(setBedrockEnabled).catch(() => setBedrockEnabled(false));
    return () => controller.abort();
  }, []);

  const destination = destinations.find((item) => item.id === trip.destination_id);
  const destinationPlaces = useMemo(() => places.filter((place) => place.destination_id === trip.destination_id), [places, trip.destination_id]);
  const sourceById = useMemo(() => new Map(sources.map((source) => [source.id, source])), [sources]);
  const placeById = useMemo(() => new Map(places.map((place) => [place.id, place])), [places]);
  const addedPlaceIds = new Set(trip.stops.map((stop) => stop.place_id));

  function update(next: SavedTrip, message = "Trip saved in this browser.") {
    try {
      setTrip(persistSavedTrip(next));
      setSaveNotice(message);
    } catch {
      setTrip(next);
      setSaveNotice("The trip is open for this session, but browser storage is unavailable.");
    }
  }

  function addPlace(place: DestinationPlace) {
    if (addedPlaceIds.has(place.id) || trip.stops.length >= 8) return;
    const stop = stopFor(place, sources);
    update({ ...trip, stops: [...trip.stops, stop], last_impact: null });
  }

  function removeStop(stopId: string) {
    update({ ...trip, stops: trip.stops.filter((stop) => stop.stop_id !== stopId), last_impact: trip.last_impact?.stop_id === stopId ? null : trip.last_impact });
    if (selectedImpactStop === stopId) setSelectedImpactStop("");
  }

  function moveStop(stopId: string, direction: -1 | 1) {
    const index = trip.stops.findIndex((stop) => stop.stop_id === stopId);
    const nextIndex = index + direction;
    if (index < 0 || nextIndex < 0 || nextIndex >= trip.stops.length) return;
    const stops = [...trip.stops];
    [stops[index], stops[nextIndex]] = [stops[nextIndex], stops[index]];
    update({ ...trip, stops });
  }

  function simulateSourceChange() {
    const selected = trip.stops.find((stop) => stop.stop_id === selectedImpactStop);
    const impactedPlace = selected ? placeById.get(selected.place_id) : undefined;
    if (!selected || !impactedPlace) return;
    setExplanation(null);
    setExplanationError(null);
    const alternatives = destinationPlaces.filter((place) => place.id !== impactedPlace.id && !addedPlaceIds.has(place.id));
    const alternative = alternatives.find((place) => place.zone_id === impactedPlace.zone_id)
      ?? alternatives.find((place) => place.category === impactedPlace.category)
      ?? alternatives[0];
    const sourceId = selected.source_ids[0] ?? null;
    const sourceName = sourceId ? sourceById.get(sourceId)?.name ?? selected.source_names[0] ?? "linked public reference" : "linked public reference";
    update({
      ...trip,
      last_impact: {
        stop_id: selected.stop_id,
        impacted_place_id: impactedPlace.id,
        source_id: sourceId,
        source_name: sourceName,
        alternative_place_id: alternative?.id ?? null,
        created_at: new Date().toISOString(),
        applied: false,
        label: "DEMO / SIMULATED",
      },
    }, "Demo impact saved in this browser.");
  }

  async function explainImpact() {
    const impact = trip.last_impact;
    if (!impact) return;
    setExplaining(true);
    setExplanation(null);
    setExplanationError(null);
    try {
      setExplanation(await createTripImpactExplanation({
        destinationId: trip.destination_id,
        impactedPlaceId: impact.impacted_place_id,
        alternativePlaceId: impact.alternative_place_id,
        sourceId: impact.source_id,
      }));
    } catch (cause) {
      setExplanationError(cause instanceof Error ? cause.message : "The Bedrock explanation is unavailable.");
    } finally {
      setExplaining(false);
    }
  }

  function applyAlternative() {
    const impact = trip.last_impact;
    if (!impact?.alternative_place_id) return;
    const alternative = placeById.get(impact.alternative_place_id);
    if (!alternative) return;
    const replacement = stopFor(alternative, sources);
    update({
      ...trip,
      stops: trip.stops.map((stop) => stop.stop_id === impact.stop_id ? { ...replacement, stop_id: stop.stop_id } : stop),
      last_impact: { ...impact, applied: true },
    }, "Alternative added to your saved trip.");
  }

  function startNewTrip() {
    if (!window.confirm("Start a new trip? This will replace the itinerary saved in this browser.")) return;
    update(createSavedTrip(trip.destination_id), "New trip started in this browser.");
    setSelectedImpactStop("");
  }

  const impactedPlace = trip.last_impact ? placeById.get(trip.last_impact.impacted_place_id) : undefined;
  const alternativePlace = trip.last_impact?.alternative_place_id ? placeById.get(trip.last_impact.alternative_place_id) : undefined;
  const impactSource = trip.last_impact?.source_id ? sourceById.get(trip.last_impact.source_id) : undefined;

  return (
    <main className="trip-page">
      <SiteHeader label="Trip planner navigation">
        <a href="/">Destinations</a>
        <a href="/rewards">Rewards wallet</a>
        <a href="/steward">Steward workspace</a>
      </SiteHeader>
      <section className="review-section section trip-section">
        <div className="review-section__heading"><div><p className="eyebrow">Source-aware itinerary</p><h1>Plan with <em>context.</em></h1></div><p>Save a short itinerary using VAAYA place and source references. Trip details stay in this browser.</p></div>
        <div className="trip-controls">
          <label>Trip name<input maxLength={100} onChange={(event) => update({ ...trip, title: event.target.value })} value={trip.title} /></label>
          <label>Destination<select disabled={trip.stops.length > 0} onChange={(event) => update({ ...trip, destination_id: event.target.value, last_impact: null })} value={trip.destination_id}>{destinations.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label>Travel date<input onChange={(event) => update({ ...trip, travel_date: event.target.value })} type="date" value={trip.travel_date} /></label>
          <button className="button button--quiet" onClick={startNewTrip} type="button">Start a new trip</button>
        </div>
        {saveNotice && <p className="trip-save-status" role="status">{saveNotice} Last updated {new Date(trip.updated_at).toLocaleString()}.</p>}
        {error && <p className="service-message service-message--error" role="alert">{error}</p>}
        {loading && <p className="service-message" role="status">Loading place and source references…</p>}
        {destination && <>
          <section aria-labelledby="trip-stops-title" className="trip-itinerary">
            <div className="report-feed__heading"><div><p className="eyebrow">{destination.name} · {trip.stops.length}/8 stops</p><h2 id="trip-stops-title">{trip.title || "Your itinerary"}.</h2></div><p>Stops retain the source references that were linked when you added them.</p></div>
            {trip.stops.length === 0 ? <p className="wallet-empty">Your saved trip has no stops yet. Add places from this destination below.</p> : <ol className="trip-stop-list">{trip.stops.map((stop, index) => {
              const place = placeById.get(stop.place_id);
              const affected = trip.last_impact?.stop_id === stop.stop_id && !trip.last_impact.applied;
              return <li className={`trip-stop${affected ? " trip-stop--affected" : ""}`} key={stop.stop_id}>
                <span className="trip-stop__number">{String(index + 1).padStart(2, "0")}</span>
                <div className="trip-stop__body"><p className="eyebrow">{place?.category ?? "Place"} · {place?.zone_id.replaceAll("-", " ")}</p><h3>{place?.name ?? stop.place_id}</h3><p>{place?.summary}</p><small>Source links: {stop.source_names.length > 0 ? stop.source_names.join(" · ") : "No linked public source"}</small>{affected && <strong className="trip-stop__affected-label">Impacted by a simulated source change</strong>}</div>
                <div className="trip-stop__actions"><button aria-label={`Move ${place?.name ?? "stop"} earlier`} disabled={index === 0} onClick={() => moveStop(stop.stop_id, -1)} type="button">↑</button><button aria-label={`Move ${place?.name ?? "stop"} later`} disabled={index === trip.stops.length - 1} onClick={() => moveStop(stop.stop_id, 1)} type="button">↓</button><button aria-label={`Remove ${place?.name ?? "stop"}`} onClick={() => removeStop(stop.stop_id)} type="button">Remove</button></div>
              </li>;
            })}</ol>}
            <div className="trip-impact-launch"><div><p className="eyebrow">Trip Impact preview</p><p>Simulate one source change, mark its dependent stop, and see a curated alternative from the same destination.</p></div><label>Stop to affect<select disabled={trip.stops.length === 0} onChange={(event) => setSelectedImpactStop(event.target.value)} value={selectedImpactStop}><option value="">Choose a stop</option>{trip.stops.map((stop) => <option key={stop.stop_id} value={stop.stop_id}>{placeById.get(stop.place_id)?.name ?? stop.place_id}</option>)}</select></label><button className="button button--dark" disabled={!selectedImpactStop || trip.stops.length === 0} onClick={simulateSourceChange} type="button">Simulate source change</button></div>
            {trip.last_impact && <article className="trip-impact-result"><p className="eyebrow">{trip.last_impact.label} · {new Date(trip.last_impact.created_at).toLocaleString()}</p><h3>One stop may need a new plan.</h3><p>For this demonstration, pretend the linked source “{trip.last_impact.source_name}” changed. This is a simulated test event; VAAYA did not detect a real closure or change.</p>{impactedPlace && <p><b>Affected stop:</b> {impactedPlace.name}</p>}{impactSource && <p className="trip-impact-source">Linked source: <a href={impactSource.url} rel="noreferrer" target="_blank">{impactSource.name} ↗</a> · checked {impactSource.checked_at ?? "date not recorded"}. {impactSource.limitations}</p>}{alternativePlace ? <div className="trip-alternative"><div><span>Curated alternative · same destination</span><strong>{alternativePlace.name}</strong><small>{alternativePlace.summary}</small></div>{trip.last_impact.applied ? <span>Added to itinerary ✓</span> : <button className="button button--quiet" onClick={applyAlternative} type="button">Use this alternative</button>}</div> : <p>No other curated place is available as an alternative in this destination pack.</p>}
              <section aria-label="AI trip impact explanation" className="trip-bedrock-explanation"><div className="trip-bedrock-explanation__heading"><div><p className="eyebrow">Optional AI explanation</p><strong>Bedrock uses the selected places and linked source context.</strong></div>{bedrockEnabled && <button className="button button--quiet" disabled={explaining} onClick={() => void explainImpact()} type="button">{explaining ? "Generating…" : explanation ? "Regenerate explanation" : "Generate explanation"}</button>}</div>{bedrockEnabled ? <p className="trip-bedrock-explanation__notice">Selecting Generate sends the place and source context plus this simulated event to AWS Bedrock. Your trip name and travel date stay in this browser. The model output is advisory; it does not verify a real source change.</p> : <p className="trip-bedrock-explanation__notice">Bedrock explanations are not enabled for this deployment.</p>}{explanation && <blockquote>{explanation.summary}<small>Generated by {explanation.model_id} · {new Date(explanation.generated_at).toLocaleString()}</small></blockquote>}{explanationError && <p className="service-message service-message--error" role="alert">{explanationError}</p>}</section>
            </article>}
          </section>
          <section aria-labelledby="trip-places-title" className="trip-place-section"><div className="report-feed__heading"><div><p className="eyebrow">{destination.name} · sourced visitor references</p><h2 id="trip-places-title">Choose your stops.</h2></div><p>These are planning references. Opening, access, live conditions and availability are not implied.</p></div>
            {destinationPlaces.length > 0 ? <div className="trip-place-grid">{destinationPlaces.map((place) => <article className="trip-place-card" key={place.id}><p className="eyebrow">{place.category}</p><h3>{place.name}</h3><p>{place.summary}</p><small>{place.source_ids.length > 0 ? place.source_ids.map((id) => sourceById.get(id)?.name ?? id).join(" · ") : "No linked source"}</small><button className="button button--quiet" disabled={addedPlaceIds.has(place.id) || trip.stops.length >= 8} onClick={() => addPlace(place)} type="button">{addedPlaceIds.has(place.id) ? "Added to trip" : "Add stop"}</button></article>)}</div> : !loading && <p className="wallet-empty">No curated visitor references are available for this destination.</p>}
          </section>
        </>}
      </section>
      <footer className="site-footer section"><p>Saved locally in this browser. This trip does not check bookings, closures, route times or live availability.</p><span>DEMO IMPACT EVENTS ARE LABELLED</span></footer>
    </main>
  );
}
