import type { Destination } from "../../lib/destinations";

interface DestinationGridProps {
  destinations: Destination[];
  onSelect: (destination: Destination) => void;
}

export function DestinationGrid({ destinations, onSelect }: DestinationGridProps) {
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
            <button className="text-link" onClick={() => onSelect(destination)} type="button">
              Explore {destination.name} <span aria-hidden="true">→</span>
            </button>
          </div>
        </article>
      ))}
    </div>
  );
}
