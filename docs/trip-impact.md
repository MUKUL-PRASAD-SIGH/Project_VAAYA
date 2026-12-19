# Saved trips and Trip Impact demo

Open `/trips` from the landing page or a destination hub. The planner uses the shared place catalogue for all four destinations. A trip stores an ordered list of place IDs, the source IDs/names linked when each stop was added, a trip title and optional travel date in this browser's `localStorage`.

The planner can run one explicit test scenario against a stop. It labels the event `DEMO / SIMULATED`, names the source reference attached to the stop, marks the stop as affected, and suggests an alternative already curated for the same destination. The user can apply that alternative to the itinerary. The event does not modify public destination data or assert that a real source changed.

The itinerary is local to the browser and is not synchronized across devices or tied to an account. Place records do not currently contain checked travel times, opening hours, booking availability or route dependencies. The planner does not infer these facts. Automatic monitoring of official pages is a separate future connector; only a real, permission-checked source change can be presented as detected.
