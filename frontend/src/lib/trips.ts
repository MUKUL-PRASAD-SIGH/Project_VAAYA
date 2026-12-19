export interface TripStop {
  stop_id: string;
  place_id: string;
  source_ids: string[];
  source_names: string[];
}

export interface TripImpactEvent {
  stop_id: string;
  impacted_place_id: string;
  source_id: string | null;
  source_name: string;
  alternative_place_id: string | null;
  created_at: string;
  applied: boolean;
  label: "DEMO / SIMULATED";
}

export interface SavedTrip {
  version: 1;
  trip_id: string;
  title: string;
  destination_id: string;
  travel_date: string;
  updated_at: string;
  stops: TripStop[];
  last_impact: TripImpactEvent | null;
}

const savedTripStorageKey = "vaaya:saved-trip";

function newId(): string {
  return typeof crypto.randomUUID === "function" ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function readSavedTrip(): SavedTrip | null {
  try {
    const stored = localStorage.getItem(savedTripStorageKey);
    if (!stored) return null;
    const parsed = JSON.parse(stored) as SavedTrip;
    if (parsed.version !== 1 || typeof parsed.trip_id !== "string" || typeof parsed.destination_id !== "string" || !Array.isArray(parsed.stops)) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function persistSavedTrip(trip: SavedTrip): SavedTrip {
  const saved = { ...trip, updated_at: new Date().toISOString() };
  localStorage.setItem(savedTripStorageKey, JSON.stringify(saved));
  return saved;
}

export function createSavedTrip(destinationId = "goa"): SavedTrip {
  return {
    version: 1,
    trip_id: newId(),
    title: "My VAAYA trip",
    destination_id: destinationId,
    travel_date: "",
    updated_at: new Date().toISOString(),
    stops: [],
    last_impact: null,
  };
}
