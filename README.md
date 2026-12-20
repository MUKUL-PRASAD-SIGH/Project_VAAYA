# VAAYA — Community-Led Destination Intelligence & Impact Network

> **See destinations as they are now. Join the people making them better.**

VAAYA is a community-first destination intelligence platform for travellers, residents, local guides, participating businesses and community stewards. The hackathon implementation supports **four Indian winter destination clusters: Gulmarg, Goa, Rann of Kutch and Kaziranga**. Goa is the **primary end-to-end video demonstration location** because it offers a useful combination of coastal experiences, public information sources, transport data and community/environmental mission scenarios. Goa is not the product name and is not the only supported destination.

The central value is the **community intelligence and action loop**, not generic AI itinerary generation:

1. A person at a destination contributes a fresh, location-associated observation, photo or short video.
2. VAAYA stores capture context, server receipt time, source evidence and a trust state.
3. Official sources, partner-confirmed information, steward-reviewed reports and community observations remain visibly distinct.
4. Local stewards can organise approved community missions, and residents and visitors can join them.
5. Cleanup missions use a chain of evidence and, where waste is collected, a documented authorised handover.
6. Participants earn XP, badges and capped Impact Points after the appropriate review.
7. A destination dashboard shows useful information and measurable community outcomes without inventing live data or impact.

A shared platform and data model serve all four destination clusters. Each cluster has its own data pack, zones, activities, official source registry and relevant public information. Community reports, missions, moderation, rewards and impact features work across the supported destinations. The video should show the four-destination product and then tell one complete story in Goa.

## 1. Hackathon scope: four destinations, one shared platform

| Destination cluster | Winter travel identity | Initial zones / places | Information and community focus |
|---|---|---|---|
| **Gulmarg, Jammu & Kashmir** | Snow, mountain and adventure experiences | Gulmarg town/resort, Gondola access areas, Tangmarg approach and public visitor areas | Weather, operator notices, access updates, activity reports, local guides and safe mountain/community missions |
| **Goa** | Coastal, beach, culture, events and lifestyle | North beach belt; Anjuna–Vagator; Panaji–Miramar–Caranzalem; Colva–Benaulim; Palolem–Agonda | Beach and weather context, events, public transport schedules, community observations, beach/public-space missions and local businesses |
| **Rann of Kutch, Gujarat** | Desert, cultural and seasonal festival experiences | Dhordo/Rann Utsav area, White Rann visitor access and nearby cultural/handicraft villages | Event schedules, access notices, weather, local crafts, community experiences and responsible visitor missions |
| **Kaziranga, Assam** | Wildlife, nature and ecotourism | Kohora/Central, Bagori/Western and Agaratoli/Eastern public visitor ranges | Park/booking guidance, seasonal access, weather, registered guides/operators, conservation awareness and safe community missions |

These are destination clusters, not a claim that every activity has an open live feed. Use public visitor-facing geography only. Do not publish sensitive wildlife locations, restricted routes or protected-area information that could disturb wildlife.

### Required destination coverage

All four destinations must appear in the deployed MVP and be selectable. Each must have:

- A destination landing/detail page and a small curated set of real places/activities.
- Coordinates/boundaries from a checked source, with map attribution.
- A destination-specific source registry and visible source links.
- Current weather/model data from the shared weather connector where coordinates are supported.
- Source timestamps, freshness and trust labels.
- Community reports and short-video contribution flow.
- Mission board and the shared mission state machine, with mission safety/permission rules appropriate to the location.
- XP/reward ledger and impact metrics scoped to the destination.

**Goa gets the deepest video walkthrough**, with its five zones and a complete community mission/review/reward story. This is a demonstration emphasis, not an implementation exclusion. The same reusable components and data contracts must serve Gulmarg, Rann of Kutch and Kaziranga.

## 2. The core product loops

### A. Community intelligence loop — a central feature across all four destinations

- Residents, visitors, guides and participating businesses submit short, location-associated observations.
- Reports can describe crowd conditions, cleanliness, access/facility issues, event changes, local services, activity availability or useful local experiences.
- Users upload short in-app videos/photos; the post stores server receipt time, capture-session context, destination and zone.
- Reports carry explicit trust states: **official source**, **partner-confirmed**, **steward-reviewed**, **community-corroborated**, **single community report**, **stale** or **unverified**.
- A single user report is never silently promoted to an official safety, closure or operational fact.
- Public feeds show coarse zone/location; precise contributor coordinates are private and access-controlled.

### B. Community mission loop — the heart of VAAYA

Local stewards can create approved missions appropriate to each destination: beach/public-space cleanups in Goa, visitor-area stewardship in Gulmarg, approved public-space/cultural-area improvement around Rann Utsav, and authorised visitor-area conservation/cleanliness activities around Kaziranga. Protected habitats, dunes, nesting areas and restricted wildlife zones are off-limits unless the relevant authority has explicitly approved the activity.

A safe cleanup mission follows this evidence chain:

1. Report an existing issue and capture the baseline before work starts.
2. Have a local steward verify the location, permission, safety class and collection/handover pathway.
3. Register participants and capture time-bounded, geofenced check-ins.
4. Record before/during/after evidence from multiple views of the same bounded area.
5. Label collected bags/batches with unique mission QR IDs after baseline capture.
6. Record handover to an authorised collector/MRF/municipal partner; attach receipt or measured weight where available.
7. An independent reviewer approves/rejects the evidence.
8. Only after approval issue Impact Points and update the destination impact dashboard.

**Anti-staging principle:** never pay points per kilogram. Do not reward simply picking up an item or moving waste to another location. Require evidence of a pre-existing issue, mission-specific capture, team participation, unique bag IDs and documented handover. Use audits and human review. This reduces fraud risk; it cannot promise zero cheating.

VAAYA must complement existing sanitation workers and authorised contractors, not replace paid work. Volunteers must not handle sharps, biomedical, chemical, e-waste, sewage or unknown hazardous material. Every mission needs permission from the relevant authority, owner or steward.

### C. Live destination intelligence loop

A common connector and trust layer combines:

- Weather/model forecasts from Open-Meteo, with attribution and model/forecast limitations.
- Places, roads and public geography from OpenStreetMap, with attribution/licence compliance.
- Public datasets such as Goa GTFS where relevant; scheduled data is not live vehicle tracking.
- Official destination/tourism/operator pages for event dates, access notices, timings and published advisories, monitored only where terms/robots rules permit.
- First-party VAAYA community observations, photos/videos and mission evidence.

Destination-specific sources include J&K Cable Car Corporation and J&K Tourism for Gulmarg; Goa Tourism, Goa Transport GTFS, public safety/waste pages and Beach Vigil public information for Goa; Gujarat Tourism/Rann Utsav for Rann of Kutch; and Assam Tourism, district/park and safari-booking information for Kaziranga. A public webpage is not automatically an API. Beach Vigil is a public reference, not an assumed open developer feed.

Every fact stores source URL, published time (if supplied), fetched/observed time, geographic scope, verification state and freshness policy. If information is missing, stale, conflicting or inaccessible, VAAYA says so.

### D. Traveller planning and Trip Impact loop

Travellers choose an origin, one of the four supported destination clusters, date, interests, budget and duration. VAAYA returns source-backed places and activities plus recent community observations. Users can save an itinerary. When a trusted source update affects a saved stop, the Trip Impact Engine marks the affected item, explains the evidence and suggests an alternative from that destination's curated catalogue.

No claim of live hotel-room inventory, bus-seat inventory, train-seat inventory, lifeguard dispatch, safari-seat availability or attraction operating status is made unless an authorised source actually supplies it.

## 3. What makes VAAYA different

A general AI can search pages and draft a trip. A static travel website can list attractions. VAAYA's intended differentiation is an operational, multi-destination community network with persistent, geotagged, timestamped local evidence and a mission lifecycle:

- The same community and verification system works across four destination clusters.
- Original local observations and short videos are attached to specific places/zones and time windows.
- Source provenance and freshness are visible for every material external claim.
- Stewards review and corroborate reports instead of relying on AI-only truth claims.
- Community missions run from hotspot reporting through team participation to authorised handover.
- A reward ledger issues points only after the required review and prevents duplicate credits.
- Impact reporting separates independently verified measures from estimates and demo data.
- Saved trips are linked to their place/activity dependencies so a material change can become a concrete action.

This is a **potential compounding moat**, not something a weekend prototype already owns: contributor density, trusted local stewards, evidence history, merchant relationships and repeatable mission verification improve with real usage.

## 4. Website experience and visual direction

Build one excellent, responsive VAAYA website. The experience should feel like a premium travel/editorial platform combined with a live community dashboard—not an admin panel or generic chatbot.

Recommended visual language: deep Atlantic/navy, tropical teal, warm sand and coral accents; large destination photography; confident typography; map-first layouts; clear trust badges; compact live timelines; and high-quality cards. Use real source attribution and capture timestamps. Avoid fabricated counters.

Core screens:

1. **VAAYA landing page:** four destination cards, clear product promise, `Explore Destinations` and `Join a Mission` calls to action, community impact highlights.
2. **Destination selector:** Gulmarg, Goa, Rann of Kutch and Kaziranga with winter identity and source coverage indicators.
3. **Destination Live Hub:** zone map, weather/source freshness, community activity, event highlights and open missions.
4. **Zone/place detail:** official guidance, weather context, recent community reports, geotagged reels, local places and upcoming missions.
5. **Community Feed:** short video/photo cards with destination, zone, capture time, contributor trust tier and report status.
6. **Mission Board:** destination-scoped missions, steward, safety rules, participant count, evidence stages and join action.
7. **Mission Capture:** baseline, check-in, team evidence, bag QR, handover record and review status.
8. **Rewards & Local Marketplace:** XP, badges, point ledger and partner-shop vouchers. Demo vouchers are visibly labelled `DEMO — NO CASH VALUE`.
9. **Local Partner/Steward Console:** approve reports, create missions, review evidence and confirm handover.
10. **Impact Dashboard:** destination/community participation, approved issues, accepted handovers, verified quantities where calibrated, merchant redemptions and local referrals.
11. **Trip Planner:** bounded itinerary across the four supported destination catalogues with source-backed information.

### Video demonstration focus

The first part of the video should show that VAAYA supports **all four destinations**. Then use **Goa as the primary end-to-end demonstration journey** because the community/coastal workflow is easy to understand visually. The Goa walkthrough should show the live hub, contributor post, steward review, community cleanup mission, evidence/handover workflow, reward ledger and impact dashboard. Make clear that the same features are available through the shared architecture for the other three destinations.

## 5. Data access strategy: no department API access required for the MVP

The MVP does **not** depend on private credentials or API access from any government department. Use public/accessible sources and first-party submissions:

| Data | MVP source/method | Limitation |
|---|---|---|
| Weather | Open-Meteo public API, configured for all four destination clusters | Free endpoint is non-commercial within published fair-use limits; CC BY 4.0 attribution; forecast is not an official safety clearance. |
| Places/geography | OpenStreetMap and manually checked seed records | ODbL attribution; do not bulk-harvest public Nominatim or scrape tile servers. |
| Public transport | Goa/Kadamba GTFS where useful | Static timetable with a published update date, not live bus tracking or seat availability. |
| Gulmarg operations | J&K Cable Car/J&K Tourism public notices | Public page monitoring only if terms permit; not a confirmed API. |
| Goa events/safety/waste | Goa Tourism calendar, public safety guidance, GWMC pages; Beach Vigil public reference | Public webpages are not necessarily APIs; Beach Vigil external read access is not assumed. |
| Rann events/experiences | Gujarat Tourism/Rann Utsav official pages and booking information | Verify dates and terms; no general public live inventory feed assumed. |
| Kaziranga access/safari | Assam Tourism, district/park and official booking information | Booking information is not live safari-seat inventory. |
| Community intelligence | First-party VAAYA in-app reports, videos and missions | Requires consent, moderation, trust labels, freshness and privacy safeguards. |

Monitor only a small allowlist of publicly accessible pages whose terms/robots rules permit the intended access. Use low request rates, conditional requests and caching. If automated access is not permitted, keep the official link and manually curate a source-backed record. Never bypass login, CAPTCHA, paywall, bot protection or access controls. Never scrape social networks or booking platforms without authorised access.

## 6. Technology and AWS

- Frontend: React + TypeScript + Vite + Tailwind CSS; map via Leaflet/MapLibre and appropriate attribution.
- API: Python FastAPI, packaged for AWS Lambda behind API Gateway; domain logic separate from HTTP handlers.
- Data: DynamoDB for destinations, zones, places, source facts, reports, missions, evidence metadata and reward ledger.
- Media: private S3 bucket with pre-signed uploads; S3 events feed asynchronous processing.
- Ingestion: EventBridge Scheduler → Lambda source connectors → SQS → normalise/validate → DynamoDB + S3 evidence snapshots.
- Workflow: EventBridge change events and Step Functions/Lambda for trip impact and mission review transitions.
- AI/media: Bedrock for grounded report summaries and experience explanations; Rekognition for supported image/video labels and moderation assistance. Neither is the authority for safety, operational status or cleanup completion.
- Notifications: SNS or in-app notification records.
- Hosting: AWS Amplify Hosting or another permitted static host; backend and data services on AWS for the demo.

## 7. Hackathon implementation priorities

**P0 — Must work:** VAAYA landing page with all four destination cards; all four destination pages/data packs; shared zones/places/source schema; weather connector configured for all four; source trust/freshness labels; community report + short-video upload; destination-scoped mission workflow; review and reward ledger; one impact dashboard per destination (shared component); deployed application. The primary demo mission and full walkthrough take place in Goa.

**P1 status:** the saved trip and Trip Impact workflow uses browser-local stops and an explicitly simulated source event. Optional Rekognition content-label suggestions work for separately opted-in JPEG/PNG and MP4 media; they are visible only to reviewers and do not decide moderation. Optional Bedrock trip explanations use server-validated curated context and remain disabled by default. Automated official-page checks remain off because the selected websites' access terms could not be confirmed; stewards can submit notes for independent review instead. A renewed Goa GTFS import remains future work. The current Kadamba feed is expired, so VAAYA shows its dates and links to the operator instead of displaying old trips. The merchant voucher replay is a clearly labelled zero-cash demo flow; real partner integration remains future work.

**P2 — Future work:** documented Beach Vigil external data integration if access is published; live hotel/bus/safari seat inventory via authorised partners; actual merchant settlement and government/CSR funding agreements; deeper authority/NGO/collector integrations; expansion beyond the four selected destination clusters.

## 8. Competition and clean-room rule

The old VAAYA repository is a prior project. Create the hackathon implementation in a new repository and write the judged implementation during the event window if the event rules prohibit old-project submissions. Use the old project only as a requirements/lessons reference; do not copy its source files, commit history, UI, database or models into the submission if disallowed. See the event rules: https://www.wemakedevs.org/aws/winter/rules

## 9. Status and honesty

The current build includes the landing page, four destination hubs and zones; 39 official-source place references; a shared Open-Meteo forecast connector; community reports with private uploads and review; a permission-gated mission lifecycle with private evidence, geofenced check-ins, batch manifests, downloadable QR labels, participant scan records, authorised handover records and independent completion review; anonymous participant profiles; and a capped, idempotent, non-cash reward ledger with shared destination impact dashboards. The wallet includes one illustrative demo voucher per participant and destination, with a private partner replay console; these codes do not spend points and have no cash value or real merchant benefit. A browser-saved trip planner supports a clearly labelled simulated source-change scenario and same-destination alternatives. Goa displays Kadamba's expired static-feed dates, links to the official route search and hides old trips; a validator rejects expired GTFS archives. QR scans are audit signals, not proof of custody or handover. Reward defaults are provisional (10 Impact Points per approved mission, capped at 50 per UTC month; 25 XP per approved mission, capped at 250 per UTC month) and can be changed in backend configuration. Wallets require the participant credential stored in the browser; clearing browser storage loses that anonymous profile. Exact OSM matches for place records remain pending. Weather is fetched at runtime and can be stale or unavailable. Reports, missions, rewards and voucher records require the AWS resources in [docs/community-reports.md](docs/community-reports.md); no sample reports, missions or media are seeded. No official source implies special access, and no local authority, real merchant or collector agreement is claimed. Do not invent live inventory, cleanup impact, government funding or safety status.

## 10. Local development

For a repeatable local recording with emulated storage, follow the [recording desk](recording/README.md). Use port 5180 for that session. The ordinary development setup below uses the configured backend resources.

The frontend and API run as separate processes. The Vite development server proxies `/api` to the local FastAPI service.

### API

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API health endpoint is `/health`; interactive API documentation is available at `/docs`. Destination APIs include `/api/v1/destinations` and `/api/v1/destinations/{destination_id}/{zones,places,sources,weather}`. Community upload, feed and review setup is described in [docs/community-reports.md](docs/community-reports.md).

AWS packaging, Lambda/API Gateway deployment, operator secrets and Amplify Hosting setup are described in [docs/deployment.md](docs/deployment.md).

### Web app

```powershell
cd frontend
npm install
npm run dev
```

Set `VITE_API_BASE_URL` in a local `.env` only when the API is hosted at a different origin. Keep credentials and local environment values out of Git.
"# Project_VAAYA" 
