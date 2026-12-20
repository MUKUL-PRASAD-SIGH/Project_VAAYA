import { Search, current, names } from "./Explore";
import { Reels } from "./Reels";
import { SiteHeader } from "./SiteHeader";
import { Discover } from "./Discover";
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
  const [signed, sign] = useState(() => sessionStorage.getItem("visitor-demo") === "yes");
  const [ids,filter]=useState<string[]|null>(null);
  const [destinations, setDestinations] = useState<Destination[]>([]);
  const matches=destinations.filter(d=>!ids||ids.includes(d.id));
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

  if (!signed && (pathname === "/" || pathname === "/index.html" || pathname.startsWith("/destinations/"))) {
    return <main className="hero"><section className="hero__copy"><p className="eyebrow">VAAYA</p>
      <h1>Welcome to <em>VAAYA.</em></h1><p className="hero__intro">Choose a destination and meet your local guide.</p>
      <button className="button button--dark" onClick={() => { sessionStorage.setItem("visitor-demo", "yes"); sign(true); }}>Continue as guest →</button>
    </section></main>;
  }
  if (pathname === "/reels") return <Reels id={current()}/>;
  if (pathname === "/missions") {
    const id=current();
    return <main><SiteHeader label="Mission navigation"><a href="/steward">Manage missions</a></SiteHeader>
      <MissionBoard key={id} destinationId={id} destinationName={names[id]}/>
    </main>
  }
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
    if (destination) return <DestinationHub key={destination.id} destination={destination} onHome={() => navigate("/")} />;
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
      <SiteHeader label="Main navigation" homeHref="#top">
        <a href="#destinations">Destinations</a>
        <a href="#approach">Our approach</a>
        <a href="/trips">Trip planner</a>
        <a className="site-nav__wallet" href="/rewards">Rewards wallet</a>
        <a className="site-nav__cta" href="#destinations">
            Find your place <span aria-hidden="true">↗</span>
          </a>
      </SiteHeader>

      <section aria-labelledby="hero-title" className="hero" id="top">
        <div className="hero__copy">
          <p className="eyebrow">Travel intelligence / India</p>
          <h1 id="hero-title">Living destinations.<br /><em>Connected communities.</em></h1>
          <p className="hero__intro">Discover what is happening across India's remarkable destinations. Experience places through local people, participate in community initiatives and leave every place better than you found it.</p>
          <div className="journey"><a href="#destinations">Explore destinations ↓</a><a href={"/destinations/"+current()+"#community"}>Join the community ↗</a></div>
          <Search items={destinations} filter={filter}/>
          <div className="guide-shortcuts">{destinations.map((place) => <a key={place.id} href={`/destinations/${place.id}`}>{place.name}</a>)}</div>
        </div>
      </section>

      <section aria-labelledby="destinations-title" className="section destinations-section" id="destinations">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Destination guides</p>
            <h2 id="destinations-title" tabIndex={-1}>{ids ? "Search results" : "Find your next experience"}</h2>
          </div>
          <a className="button button--quiet" href="/trips">Plan a trip →</a>
        </div>
        {!loading && !error && <div role="status">
          {ids && <button className="pill" onClick={()=>filter(null)}>Show all guides ×</button>}
          {!matches.length && <p className="service-message">No guides found. Try another place or region.</p>}
        </div>}

        {loading && <p className="service-message" role="status">Loading destination guides…</p>}
        {error && (
          <div className="service-message service-message--error" role="alert">
            <span>{error}</span>
            <button onClick={() => void loadDestinations()} type="button">Try again</button>
          </div>
        )}
        {!loading && !error && matches.length > 0 && (
          <DestinationGrid destinations={matches} onOpen={(destination) => navigate(`/destinations/${destination.id}`)} />
        )}
      </section>

      <Discover id={current()} />
      <section aria-labelledby="approach-title" className="approach-section" id="approach">
        <div className="approach-section__intro">
          <p className="eyebrow">A little more meaning in every mile</p>
          <h2 id="approach-title">Travel with curiosity.<br/><em>Contribute with purpose.</em></h2><a href="#destinations">Explore VAAYA ↑</a>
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
          <span className="brand__mark" aria-hidden="true">v</span><span>VAAYA</span>
        </a>
        <p>See destinations as they are. Join the people making them better.</p>
        <span>BUILT AROUND PLACE & PEOPLE</span>
      </footer>
    </main>
  );
}
