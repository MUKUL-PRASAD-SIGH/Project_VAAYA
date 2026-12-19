import { useCallback, useEffect, useState } from "react";
import { DestinationHub } from "./features/destination-hub/DestinationHub";
import { DestinationGrid } from "./features/destinations/DestinationGrid";
import { ReviewQueue } from "./features/reports/ReviewQueue";
import { MissionBoard } from "./features/missions/MissionBoard";
import { MissionReviewQueue } from "./features/missions/MissionReviewQueue";
import { MissionEvidenceReviewQueue } from "./features/missions/MissionEvidenceReviewQueue";
import { MissionCapture } from "./features/missions/MissionCapture";
import { StewardWorkspace } from "./features/missions/StewardWorkspace";
import { RewardsWallet } from "./features/rewards/RewardsWallet";
import { DemoVoucherPartnerConsole } from "./features/rewards/DemoVoucherPartnerConsole";
import { SourceObservationConsole } from "./features/sources/SourceObservationConsole";
import { SourceNoteReviewQueue } from "./features/sources/SourceNoteReviewQueue";
import { TripPlanner } from "./features/trips/TripPlanner";
import { getDestinations, type Destination } from "./lib/destinations";
import { useAppNavigation } from "./lib/navigation";

const principles = [
  {
    number: "01",
    title: "Context with a source",
    description:
      "Public information and local observations carry their source, time and trust status with them.",
  },
  {
    number: "02",
    title: "A place is more than a pin",
    description:
      "Meet the people, experiences and changing conditions that give every destination its character.",
  },
  {
    number: "03",
    title: "Travel that gives back",
    description:
      "Join community-led actions designed with local stewards, clear permissions and visible outcomes.",
  },
];

export default function App() {
  const [destinations, setDestinations] = useState<Destination[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const { pathname, navigate } = useAppNavigation();

  const loadDestinations = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);

    try {
      const items = await getDestinations(signal);
      setDestinations(items);
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === "AbortError") return;
      setError(cause instanceof Error ? cause.message : "The destination service is unavailable.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadDestinations(controller.signal);
    return () => controller.abort();
  }, [loadDestinations]);

  if (pathname === "/review") {
    return <ReviewQueue onHome={() => navigate("/")} />;
  }

  if (pathname === "/review/missions/evidence") {
    return <MissionEvidenceReviewQueue onHome={() => navigate("/")} />;
  }

  if (pathname === "/review/sources") {
    return <SourceNoteReviewQueue onHome={() => navigate("/")} />;
  }

  if (pathname === "/review/missions") {
    return <MissionReviewQueue onHome={() => navigate("/")} />;
  }

  if (pathname === "/rewards") {
    return <RewardsWallet />;
  }

  if (pathname === "/demo-partner") {
    return <DemoVoucherPartnerConsole />;
  }

  if (pathname === "/trips") {
    return <TripPlanner />;
  }

  const missionCaptureRoute = pathname.match(/^\/missions\/([^/]+)\/capture\/?$/);
  if (missionCaptureRoute) {
    return <MissionCapture missionId={decodeURIComponent(missionCaptureRoute[1])} />;
  }

  if (pathname === "/steward") {
    if (loading) return <main className="route-message" role="status">Loading steward workspace…</main>;
    if (error) return <main className="route-message" role="alert"><p>{error}</p><button onClick={() => void loadDestinations()} type="button">Try again</button></main>;
    return <StewardWorkspace destinations={destinations} onHome={() => navigate("/")} />;
  }

  if (pathname === "/steward/sources") {
    if (loading) return <main className="route-message" role="status">Loading source catalogue…</main>;
    if (error) return <main className="route-message" role="alert"><p>{error}</p><button onClick={() => void loadDestinations()} type="button">Try again</button></main>;
    return <SourceObservationConsole destinations={destinations} />;
  }

  const destinationRoute = pathname.match(/^\/destinations\/([^/]+)\/?$/);
  const destinationId = destinationRoute ? decodeURIComponent(destinationRoute[1]) : null;
  if (destinationId) {
    if (loading) {
      return <main className="route-message" role="status">Loading destination guide…</main>;
    }
    if (error) {
      return (
        <main className="route-message" role="alert">
          <p>{error}</p>
          <button onClick={() => void loadDestinations()} type="button">Try again</button>
        </main>
      );
    }
    const destination = destinations.find((item) => item.id === destinationId);
    if (destination) return <DestinationHub destination={destination} onHome={() => navigate("/")} />;
    return (
      <main className="route-message">
        <p className="eyebrow">Destination guide</p>
        <h1>We couldn’t find that place.</h1>
        <button className="button button--dark" onClick={() => navigate("/")} type="button">
          Back to destinations
        </button>
      </main>
    );
  }

  if (pathname !== "/" && pathname !== "/index.html") {
    return (
      <main className="route-message">
        <p className="eyebrow">Page not found</p>
        <h1>Let’s find another way.</h1>
        <button className="button button--dark" onClick={() => navigate("/")} type="button">
          Back to VAAYA
        </button>
      </main>
    );
  }

  return (
    <main>
      <header className="site-header">
        <a aria-label="VAAYA home" className="brand" href="#top">
          <span className="brand__mark" aria-hidden="true">v</span>
          <span>vaaya</span>
        </a>
        <nav aria-label="Main navigation" className="site-nav">
          <a href="#destinations">Destinations</a>
          <a href="#approach">Our approach</a>
          <a href="/trips">Trip planner</a>
          <a className="site-nav__wallet" href="/rewards">Rewards wallet</a>
          <a className="site-nav__cta" href="#destinations">
            Find your place <span aria-hidden="true">↗</span>
          </a>
        </nav>
      </header>

      <section aria-labelledby="hero-title" className="hero" id="top">
        <div className="hero__copy">
          <p className="eyebrow"><span /> A more thoughtful way to travel</p>
          <h1 id="hero-title">Go farther.<br /><em>Arrive with context.</em></h1>
          <p className="hero__intro">
            Find the local stories, useful context and community experiences that make a place
            feel like more than a stop on the map.
          </p>
          <div className="hero__actions">
            <a className="button button--dark" href="#destinations">
              Explore destinations <span aria-hidden="true">→</span>
            </a>
            <a className="button button--quiet" href="#approach">How VAAYA works</a>
          </div>
          <div className="hero__proof">
            <div className="avatar-stack" aria-hidden="true"><i>G</i><i>G</i><i>R</i><i>K</i></div>
            <span>One shared platform.<br /><strong>Four distinct places.</strong></span>
          </div>
        </div>

        <div className="hero-art" aria-label="Illustration of a connected destination map" role="img">
          <div className="hero-art__topline"><span>VAAYA FIELD NOTES</span><span>01 — 04</span></div>
          <div className="hero-art__map">
            <svg aria-hidden="true" className="route-lines" viewBox="0 0 520 430">
              <path d="M63 345C130 307 125 224 207 236s84 72 151 31 58-137 126-167" />
              <path d="M64 345c49-91 8-143 93-188s116 68 180 25 68-96 147-83" />
              <path d="M114 108c45 40 38 105 112 128s101-22 123 38" />
            </svg>
            <span className="map-pin map-pin--one"><b>G</b><small>Gulmarg</small></span>
            <span className="map-pin map-pin--two"><b>G</b><small>Goa</small></span>
            <span className="map-pin map-pin--three"><b>R</b><small>Rann</small></span>
            <span className="map-pin map-pin--four"><b>K</b><small>Kaziranga</small></span>
            <div className="map-note"><span className="map-note__dot" /> Local context, in the right place</div>
          </div>
          <div className="hero-art__bottomline"><span>See the place through local eyes.</span><span>IN · INDIA</span></div>
        </div>
      </section>

      <div aria-label="Four VAAYA destinations" className="destination-ribbon">
        <span>GULMARG</span><b>✳</b><span>GOA</span><b>✳</b><span>RANN OF KUTCH</span><b>✳</b><span>KAZIRANGA</span>
      </div>

      <section aria-labelledby="destinations-title" className="section destinations-section" id="destinations">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Four places, one point of view</p>
            <h2 id="destinations-title">Where will the road<br /><em>take you?</em></h2>
          </div>
          <p className="section-heading__aside">
            Every destination has its own rhythm. Start with a place and explore it through
            people who know it best.
          </p>
        </div>

        {loading && <p className="service-message" role="status">Loading destination guides…</p>}
        {error && (
          <div className="service-message service-message--error" role="alert">
            <span>{error}</span>
            <button onClick={() => void loadDestinations()} type="button">Try again</button>
          </div>
        )}
        {!loading && !error && destinations.length > 0 && (
          <DestinationGrid destinations={destinations} onOpen={(destination) => navigate(`/destinations/${destination.id}`)} />
        )}
      </section>

      <section aria-labelledby="approach-title" className="approach-section" id="approach">
        <div className="approach-section__intro">
          <p className="eyebrow">A little more meaning in every mile</p>
          <h2 id="approach-title">Better journeys<br />begin with <em>better context.</em></h2>
          <p>VAAYA brings destination information and community action into one thoughtful travel experience.</p>
        </div>
        <div className="principle-list">
          {principles.map((principle) => (
            <article className="principle" key={principle.number}>
              <span className="principle__number">{principle.number}</span>
              <div><h3>{principle.title}</h3><p>{principle.description}</p></div>
              <span aria-hidden="true" className="principle__arrow">↗</span>
            </article>
          ))}
        </div>
      </section>

      <footer className="site-footer">
        <a aria-label="VAAYA home" className="brand brand--footer" href="#top">
          <span className="brand__mark" aria-hidden="true">v</span><span>vaaya</span>
        </a>
        <p>See destinations as they are. Join the people making them better.</p>
        <span>BUILT AROUND PLACE & PEOPLE</span>
      </footer>
    </main>
  );
}
