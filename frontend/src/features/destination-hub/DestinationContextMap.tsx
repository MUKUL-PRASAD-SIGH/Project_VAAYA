import { useState } from "react";
import type { Destination } from "../../lib/destinations";
import type { DestinationSource } from "../../lib/places";

interface DestinationContextMapProps {
  destination: Destination;
  coordinateSource?: DestinationSource;
}

export function DestinationContextMap({ destination, coordinateSource }: DestinationContextMapProps) {
  const [loadedGuide, setLoadedGuide] = useState<string>();
  const { latitude, longitude, label } = destination.weather_location;
  const latitudeDelta = 0.055;
  const longitudeDelta = 0.11;
  const bounds = [
    longitude - longitudeDelta,
    latitude - latitudeDelta,
    longitude + longitudeDelta,
    latitude + latitudeDelta,
  ].map((coordinate) => coordinate.toFixed(5)).join(",");
  const embedUrl = new URL("https://www.openstreetmap.org/export/embed.html");
  embedUrl.searchParams.set("bbox", bounds);
  embedUrl.searchParams.set("layer", "mapnik");
  const mapUrl = `https://www.openstreetmap.org/#map=11/${latitude}/${longitude}`;

  return (
    <section aria-labelledby="context-map-title" className="destination-map section">
      <div className="destination-map__heading">
        <div>
          
          <h2 id="context-map-title">Find your <em>bearings.</em></h2>
        </div>
        <p>Explore the area around {label}.</p>
      </div>
      <div className="destination-map__frame">
        {loadedGuide !== destination.id && <div className="map-loading" role="status">
          <strong>Loading map around {label}…</strong>
          <a href={mapUrl} rel="noreferrer" target="_blank">Open in OpenStreetMap ↗</a>
        </div>}
        <iframe
          key={destination.id}
          onLoad={() => setLoadedGuide(destination.id)}
          loading="lazy"
          referrerPolicy="no-referrer"
          src={embedUrl.toString()}
          title={`${destination.name} OpenStreetMap context around ${label}`}
        />
      </div>
      <div className="destination-map__footnote">
        
        <p><a href={mapUrl} rel="noreferrer" target="_blank">Open larger map ↗</a> · Map data © <a href="https://www.openstreetmap.org/copyright" rel="noreferrer" target="_blank">OpenStreetMap contributors</a></p>
      </div>
    </section>
  );
}
