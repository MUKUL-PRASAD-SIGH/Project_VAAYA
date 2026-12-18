import type { Destination } from "../../lib/destinations";

interface DestinationGridProps {
  destinations: Destination[];
  onOpen: (destination: Destination) => void;
}

export function DestinationGrid({ destinations, onOpen }: DestinationGridProps) {
  return (
    <div className="destination-grid">
      {destinations.map((destination, index) => (
        <article
          className={`destination-card destination-card--${destination.id}`}
          key={destination.id}
        >
          <div className="destination-card__art" aria-hidden="true">
            <span className="destination-card__number">0{index + 1}</span>
            <span className="destination-card__terrain" />
            <span className="destination-card__sun" />
            <span className="destination-card__map-label">{destination.region}</span>
          </div>
          <div className="destination-card__body">
            <div className="destination-card__eyebrow">
              {destination.demo_focus ? "Featured journey" : "Destination guide"}
              <span aria-hidden="true">↗</span>
            </div>
            <h3>{destination.name}</h3>
            <p className="destination-card__tagline">{destination.tagline}</p>
            <p className="destination-card__summary">{destination.summary}</p>
            <div className="destination-card__topics" aria-label="Destination themes">
              {destination.focus.slice(0, 2).map((topic) => (
                <span key={topic}>{topic}</span>
              ))}
            </div>
            <a
              className="text-link"
              href={`/destinations/${destination.id}`}
              onClick={(event) => {
                if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                onOpen(destination);
              }}
            >
              Explore {destination.name} <span aria-hidden="true">→</span>
            </a>
          </div>
        </article>
      ))}
    </div>
  );
}
