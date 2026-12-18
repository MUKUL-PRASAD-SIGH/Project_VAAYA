# BUILD.md — VAAYA: Four-Destination Technical Build Specification

## 1. Product and engineering objective

Build a clean-room implementation of **VAAYA**, a four-destination community intelligence and local-impact platform. The hackathon MVP supports Gulmarg, Goa, Rann of Kutch and Kaziranga. Goa is the primary end-to-end video demonstration location, but all four destinations must be represented in the deployed product and use the same community, mission, trust, rewards and impact architecture.

The system must ingest a small number of permitted public sources, accept first-party local/visitor submissions, preserve evidence and freshness, moderate content, manage community missions, verify authorised handovers and issue auditable rewards. It must not pretend that every data category is live.

## 2. MVP boundaries

### Destination boundary

All four destinations are in the MVP:

| Destination ID | Cluster | Initial zones / seed coverage | Source and feature emphasis |
|---|---|---|---|
| `gulmarg` | Gulmarg, Jammu & Kashmir | Gulmarg town/resort, Gondola visitor area, Tangmarg approach and public visitor areas | Weather, official Cable Car notices, access information, snow/adventure activities, local observations and safe community missions |
| `goa` | Goa | North beach belt (Candolim/Calangute/Baga), Anjuna–Vagator, Panaji–Miramar–Caranzalem, Colva–Benaulim, Palolem–Agonda | Beach/coastal context, events, GTFS schedules, local reports, community cleanups and local businesses; primary video walkthrough |
| `rann_of_kutch` | Rann of Kutch, Gujarat | Dhordo/Rann Utsav area, White Rann public visitor access, nearby craft/cultural villages | Seasonal event information, weather, access notices, local crafts and responsible tourism missions |
| `kaziranga` | Kaziranga, Assam | Kohora/Central, Bagori/Western and Agaratoli/Eastern public visitor ranges | Park/visitor guidance, safari booking links, weather, guide/operator information and conservation-aware activities |

Every destination must have a page, source registry, checked place/activity records, community feed, mission entry point and shared rewards/impact components. Goa receives the deepest narrative in the demo video, not exclusive implementation status. Seed around 5–10 checked public visitor places/activities per destination initially; Goa can have 15–25 across its five zones. Store source ID/URL and last-reviewed time for every record. Never expose exact contributor coordinates publicly. Do not publish sensitive wildlife locations or restricted access information.

### Product priority

1. Community feed and first-party contribution.
2. Community mission lifecycle and proof/handover review.
3. Destination source/verification hub across all four clusters.
4. Gamification and local voucher ledger.
5. Trip planning and Trip Impact Engine across the four destination catalogues.

### Not in MVP

- Additional destinations beyond Gulmarg, Goa, Rann of Kutch and Kaziranga.
- Guaranteed live hotel rooms, bus seats or train seats.
- Real-time GPS fleet tracking unless an authorised source exists.
- Unrestricted crawling of social media, booking portals or government apps.
- Continuous live streaming; upload short clips instead.
- Automated government subsidy claims or real merchant payouts.
- AI claiming 100% certainty about safety or garbage collection.

## 3. New repository and structure

Create a new repository, for example `vaaya-destination-intelligence`. Do not copy old VAAYA source code into a hackathon submission if the event rules prohibit prior work. Keep dependencies, licence notices, public source attribution and original commit history transparent.

```text
vaaya-destination-intelligence/
├── README.md
├── BUILD.md
├── PLAN.md
├── SOURCES.md
├── DEMO_SCRIPT.md
├── DATA_MODEL.md
├── .env.example
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── landing/
│   │   │   ├── destination-selector/
│   │   │   ├── destination-hub/
│   │   │   ├── zones/
│   │   │   ├── community-feed/
│   │   │   ├── reels/
│   │   │   ├── missions/
│   │   │   ├── rewards/
│   │   │   ├── impact/
│   │   │   └── trip-planner/
│   │   └── lib/
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── schemas/
│   │   ├── connectors/
│   │   │   ├── base.py
│   │   │   ├── open_meteo.py
│   │   │   ├── goa_gtfs.py
│   │   │   └── official_page_monitor.py
│   │   ├── services/
│   │   │   ├── source_registry.py
│   │   │   ├── freshness.py
│   │   │   ├── trust.py
│   │   │   ├── community_reports.py
│   │   │   ├── media_processing.py
│   │   │   ├── mission_verification.py
│   │   │   ├── rewards_ledger.py
│   │   │   └── trip_impact.py
│   │   └── workers/
│   └── tests/
├── data/
│   ├── destinations/
│   │   ├── gulmarg.json
│   │   ├── goa.json
│   │   ├── rann_of_kutch.json
│   │   └── kaziranga.json
│   ├── zones.json
│   ├── places.json
│   ├── events-curated.json
│   └── demo-events/
├── infra/
│   ├── aws/
│   └── policies/
└── docs/
    ├── privacy-safety.md
    ├── source-policy.md
    └── mission-operations.md
```

## 4. High-level AWS architecture

```mermaid
flowchart TD
  subgraph WEB[VAAYA website]
    UI[React / TypeScript / Tailwind]
    MAP[Four destination hubs and zone maps]
    FEED[Community feed and missions]
  end
  UI --> API[API Gateway HTTP API]
  API --> APP[Lambda / FastAPI handlers]
  APP --> DB[(DynamoDB)]
  APP --> LOC[Curated OSM points / map provider]
  APP --> AI[Bedrock grounded summaries]
  APP --> S3URL[S3 pre-signed upload URLs]
  S3URL --> S3[(Private S3 media bucket)]
  S3 --> EV[S3 event / EventBridge]
  EV --> Q[SQS media queue]
  Q --> WORK[Media worker Lambda]
  WORK --> REK[Rekognition moderation / labels]
  WORK --> DB
  subgraph SOURCES[Permitted public sources]
    WX[Open-Meteo for all four destinations]
    OSM[OpenStreetMap place/geography data]
    GTFS[Goa/Kadamba GTFS schedule]
    TOUR[Destination-specific official tourism/operator pages]
    SAFETY[Published safety, park and waste guidance]
  end
  EB[EventBridge Scheduler] --> CON[Connector Lambda]
  WX --> CON
  GTFS --> CON
  TOUR --> CON
  SAFETY --> CON
  CON --> SQ[SQS ingestion queue]
  SQ --> NORM[Normalize, validate, deduplicate]
  NORM --> DB
  NORM --> EVID[S3 source snapshots]
  DB --> CHG[Change detector]
  CHG --> SF[Step Functions / Trip Impact]
  SF --> DB
  SF --> NOTE[SNS / in-app notification]
  NOTE --> UI
  DB --> UI
```

AWS should do real work: scheduled ingestion, asynchronous processing, private evidence storage, durable state, workflow orchestration and notifications. Bedrock is an assistant to the evidence system, not the source of truth.

## 5. Source acquisition rules and connector plan

### 5.1 Open-Meteo — primary working live API

- Endpoint: `https://api.open-meteo.com/v1/forecast`.
- No API key required for the free non-commercial endpoint.
- Use checked representative coordinates for zones in all four destination packs; cache responses and preserve the exact coordinate/geographic scope used.
- Select variables appropriate to the product: temperature, apparent temperature, precipitation probability, precipitation, wind speed/gusts, cloud cover and UV where supported.
- Optional marine endpoint can provide modelled wave variables; label these as model estimates, not official beach-safety status.
- Respect published free-use limits: fewer than 10,000 calls/day, plus hourly/minute limits. Non-commercial only; display Open-Meteo attribution and link to CC BY 4.0.
- Weather forecasts are not proof that a beach is safe to swim or an activity is operational.

### 5.2 OpenStreetMap — places and geography

- Use OSM attribution and comply with ODbL.
- Seed curated places using a one-time, appropriately scoped extract or carefully limited, end-user-triggered queries.
- Do not use public Nominatim for periodic bulk POI collection, autocomplete or systematic grid queries. Its public service policy limits usage to one request/second and discourages repeated bulk lookups.
- Do not bulk-download public map tiles. Use a compliant tile provider or standard user-facing map requests with attribution and caching rules.
- Keep the provider abstracted so it can be changed.

### 5.3 Goa public transport GTFS — Goa-specific schedule, not real-time tracking

- The Department of Transport, Government of Goa invites travel-planning apps to use its GTFS file and labels it CC BY 4.0.
- The page reports the file was last updated on 31 January 2025. Kadamba's separate GTFS page reports 20 January 2025.
- Download and inspect the archive. Validate `agency.txt`, `routes.txt`, `trips.txt`, `stop_times.txt`, `stops.txt`, `calendar.txt` and `calendar_dates.txt` where present.
- Display the feed's publication date; do not call it live bus tracking and do not infer current service if the feed is stale or missing.

### 5.4 Goa Tourism event calendar — Goa-specific connector

- Monitor the public Domestic Events, International Events and Goa State Festivals calendar.
- Use low-frequency checks, page snapshots and change diffs; manually verify event date/location before promoting an event.
- If the page's terms or robots rules prohibit automated access, keep a manually maintained source-backed event record and link to the official page.

### 5.5 Beach Vigil — Goa-specific reference only until documented access is known

- `https://touapi.goa.gov.in/` is an official Department of Tourism page titled “Beach Vigil App APIs” and says the APIs communicate with the Beach Vigil app to populate data.
- The public landing page alone does not give enough information to treat those endpoints as open external read APIs.
- Do not depend on this integration for the hackathon. Link to it as an official source/reference and use publicly available Goa Tourism safety guidance plus VAAYA first-party reports.
- The Beach Vigil app listing says it is used by Goa Tourism to monitor beach-cleaning agency activities such as periodic compliance, complaint redressal and beach-equipment inventory. This suggests a possible future operational complement, not permission to read the department's backend.

### 5.6 Destination-specific official and operator sources

Use an allowlisted source registry for each of the four destinations:

- **Gulmarg:** J&K Cable Car Corporation notifications and J&K Tourism public information. Monitor official notices only where access terms permit; do not assume a public API or infer Gondola status from weather.
- **Goa:** Goa Tourism event calendar, Goa Transport GTFS, public safety guidance, GWMC pages and Beach Vigil as a public reference only.
- **Rann of Kutch:** Gujarat Tourism and Rann Utsav official pages, event/booking announcements and public visitor guidance. Verify event windows and source timestamps.
- **Kaziranga:** Assam Tourism, relevant district/park pages and official safari-booking information. Do not claim live vehicle/seat availability without an authorised feed and never expose sensitive wildlife locations.

### 5.7 GWMC and official safety pages (Goa-specific)

- Use Goa Waste Management Corporation's public pages to explain institutional waste-management roles and provide referral context.
- Use Goa Tourism/GTDC and Goa Police published tourist and beach-safety guidance. Keep safety advice static/source-backed and direct users to lifeguards and authorities; never infer live safe-to-swim conditions from weather or community posts.
- Tourism helpline 1364 is published on the Goa Department of Tourism contact page; display it with its source and verify before recording the demo.
- For the other three destinations, use the destination-specific public visitor, park, operator and safety sources listed in `SOURCES.md`; do not display Goa-specific helplines or safety guidance as if they applied nationally.

### 5.8 Official-page monitor implementation

A small allowlist only. For each URL store `source_id`, `allowed_method`, `terms_checked_at`, `robots_checked_at`, `poll_interval`, `last_success_at`, `etag`, `last_modified`, `content_hash`, `parser_version` and `status`.

Fetch using an identified user agent, sensible request rate, conditional requests and caching. Prefer RSS/JSON/CSV/downloads when available. Store a minimal snapshot or extracted fields, not an unnecessary full-site mirror. On layout change, parser failure or ambiguous change, flag for manual review. Never bypass login, CAPTCHA, paywall, bot protection or access controls. Never scrape social platforms without official API/permission.

## 6. Trust, provenance and freshness model

Every fact and community report across all four destinations includes:

- `source_id`, `source_url`, `source_type`;
- `published_at` if the source supplies it;
- `observed_at` / server `received_at`;
- `valid_from`, `valid_until` or an expiry policy;
- `geo_scope` and `geo_precision`;
- `verification_status`;
- `evidence_refs` and `reviewer_id` where applicable;
- `content_hash` / idempotency key.

Suggested trust labels:

1. `official_source` — official public data or notice.
2. `partner_confirmed` — confirmed by an onboarded business/organisation.
3. `steward_verified` — reviewed by a trusted local steward.
4. `community_corroborated` — multiple sufficiently independent reports.
5. `community_reported` — one report, not independently verified.
6. `unverified` — insufficient evidence or pending moderation.
7. `stale` — expired or outside its source-specific freshness window.

Do not collapse these labels into one unexplained confidence score. Display source, scope and last-checked time. When data conflicts, show conflict state and prefer the authoritative source for the relevant claim; do not average an official closure with user reports.

## 7. Core website design

### 7.1 Visual direction

- Premium destination editorial style: deep Atlantic/navy, tropical teal, warm sand/ivory and coral accents.
- Strong destination imagery for snow/mountains, coastal Goa, Rann desert/culture and Kaziranga wildlife.
- Large confident typography, generous whitespace, map-first destination hubs and strong photo/video cards.
- Landing page shows all four destinations; each destination has its own zones, source freshness and community activity.
- Goa is the highlighted demo journey, but visual identity and navigation remain VAAYA-wide.
- Trust labels must be legible and consistent; do not use decorative green “verified” badges for unverified data.
- Mobile-first mission capture; desktop-first operations/steward dashboard.
- Accessibility: high contrast, keyboard controls, alt text, captions, visible focus, reduced-motion support.

### 7.2 Pages and primary components

| Page | Main components | Primary action |
|---|---|---|
| Landing | Full-width hero, four destination cards, community impact strip, live activity preview | Explore destinations / Join a Mission |
| Destination selector | Gulmarg, Goa, Rann of Kutch and Kaziranga cards | Open destination |
| Destination Live Hub | Zone map, zone cards, weather/source status, events, mission ticker | Open zone |
| Zone detail | Official info, weather context, recent reports, reels, places, missions | Report / Join |
| Community feed | Video-first cards, filters, timestamps, trust labels, report action | Contribute |
| Mission board | Open missions, organiser/steward, safety, participants, evidence state | Join mission |
| Mission room | Check-in, nonce capture, team list, evidence sequence, bag QR and handover | Submit proof |
| Rewards | XP, badges, point ledger, vouchers and redemption history | Redeem demo voucher |
| Steward console | Review queue, mission approvals, report corroboration, handover review | Approve / reject |
| Impact dashboard | Participation, approved issues, accepted handovers, partner activity | View impact |
| Trip planner | Dates, interests, budget, saved stops, source-backed itinerary | Save trip |

### 7.3 UI quality bar

The home page must immediately explain that the community is the product's centre. Suggested hero copy: “Places are alive. See what locals see. Join what matters.” On destination pages, use destination-specific copy; Goa is the featured demo path. Show live evidence cards with timestamps and source labels; show community missions as a primary CTA; do not bury missions under a travel-planner tab.

## 8. Community content and video pipeline

MVP uses short in-app videos (for example, 10–30 seconds), not continuous live streaming.

1. Client requests a capture session and a short-lived, server-generated nonce.
2. Backend creates a pre-signed S3 upload URL for a private object key.
3. App records selected zone/place, capture time, approximate GPS and GPS accuracy; for mission evidence use in-app capture, not gallery selection.
4. Upload media to private S3; store metadata in DynamoDB.
5. S3/EventBridge sends a job to SQS; worker checks file size/type, hashes media, checks duplicates and invokes supported moderation/label processing.
6. Rekognition can assist with moderation and general labels; Bedrock can summarise extracted frames and user text. Do not claim it verifies exact location, safety or cleanup completion.
7. Community content gets a moderation state and trust level.
8. Public feed displays coarse zone, not exact uploader coordinates; retain precise coordinates only for the permitted evidence workflow and with a defined access/retention policy.
9. Provide consent, deletion/reporting route and restrictions on filming identifiable people, children, private property or restricted areas.

Use S3 lifecycle policies to delete raw media after the selected retention period unless the user has consented to longer retention or an approved mission record requires it. Keep audit metadata separate from public media.

## 9. Community mission and cleanup architecture

### 9.1 Mission state machine

`draft → submitted → steward_review → approved → recruiting → active → evidence_submitted → handover_pending → independent_review → approved_complete / rejected / cancelled`.

A mission cannot move to `approved_complete` solely because a model predicts that the image is clean.

### 9.2 Mission record

Required fields: mission ID, `destination_id`, zone, geofence, mission type, organiser, steward, approval record, permissions, safety category, scheduled window, baseline evidence, participant roster, capture sessions, unique bag/batch identifiers, handover partner, handover evidence, reviewer, outcome and reward policy. Mission templates must be appropriate to each destination and its access/protected-area rules.

### 9.3 Anti-staging and anti-fraud

- Mission must begin from an existing, independently triaged hotspot or approved community event; no new litter can be introduced for reward.
- Baseline capture occurs before work; server challenge ties media to mission/time/place.
- Multiple views of the same bounded zone; scene matching and duplicate hashing identify suspicious evidence.
- Check participants independently; do not let an organiser award their own points.
- Unique QR/serial bag labels created after baseline; reused labels are rejected.
- Record the handover to an authorised collector/MRF/municipal partner; store receipt, partner signature and measured weight where available.
- No per-kg bounty. Reward safe verified participation and evidence/impact stages under capped rules.
- Random audit, delayed credit for risk flags, appeal and human review.
- GPS is a signal, not proof; location can be spoofed. Model output is a signal, not proof.

### 9.4 Safety and public permissions

- Confirm permission from the relevant landowner, beach/local authority, property manager or mission steward.
- Do not interfere with paid beach-cleaning contractors or sanitation staff; complement existing systems.
- Volunteers handle only safe, pre-approved litter such as ordinary packaging. Hazardous or unknown materials are left to authorised professionals.
- No missions in protected habitats, dune restoration zones, turtle nesting areas, private property or restricted access areas without explicit authorisation.
- Provide gloves, tongs, bags, hydration, first-aid contact and stop-work rules for organiser-led activities.

## 10. Gamification and local value loop

Separate engagement XP from environmental-impact rewards.

- XP: exploration, educational quizzes, useful accepted observations, participation streaks and cultural discovery.
- Badges: Local Helper, Beach Steward, Community Builder, Trusted Reporter, Culture Explorer.
- Team missions: capped team progress, role assignment and local leaderboards.
- Impact Points: issue only after relevant mission evidence is approved. In the hackathon, vouchers are demo-only and have no cash value.
- Redemption: partner shop scans a one-time QR voucher; ledger records debit, merchant and redemption status. Do not let a user mint points or redeem the same voucher twice.
- Real merchant credit requires a separate written partner agreement and sponsor-funded pool. Government/CSR funding is a future proposal subject to eligibility and approval, not a confirmed subsidy.

Do not reward raw post volume, likes, kilograms or unverified claims. Reward accepted contributions, safe participation, confirmed handover and useful local referrals with caps and anti-abuse monitoring.

## 11. Local, tourism and environmental impact metrics

| Pillar | Metric | Evidence requirement |
|---|---|---|
| Tourist benefit | Verified reports that helped visitors; saved-trip updates acted on; source freshness | Report-to-action log and trip change record |
| Local economy | Partner referrals, voucher redemptions, local seller participation | Referral/click or voucher ledger; do not claim income uplift without partner data |
| Community | Unique active contributors, mission attendance, repeat participation | Account/session records and reviewer approval |
| Environment | Accepted waste handovers; measured quantity only where calibrated; issue resolution | Partner/collector handover receipt and audit |
| Government/community coordination | Approved missions, referrals to relevant public bodies, unresolved issue ageing | Approval/reference ID and status history |
| Destination knowledge | Source coverage, stale-data rate, correction turnaround | Connector logs and source registry |

Distinguish measured from estimated outcomes. Never claim a reduction in total litter or tourism emissions without a suitable baseline and measurement design.

## 12. Data model (DynamoDB logical entities)

Every zone, place, report, mission, source fact, trip and impact record is scoped by `destination_id` (`gulmarg`, `goa`, `rann_of_kutch`, `kaziranga`). Use a single-table design only if the team is comfortable; otherwise use clear tables/collections. Logical entities:

- `Destination`: ID, name, region, tags, zone IDs, source registry, coverage status and demo-focus flag.
- `Zone`: zone ID, name, boundary, aliases, parent destination.
- `Place`: place ID, OSM/source ID, type, coordinates, zone, source, last checked.
- `Source`: source ID, URL, method, licence/terms note, polling interval, parser and status.
- `Fact`: subject/place, category, value, source, source timestamps, freshness, geographic scope and status.
- `Report`: author, zone/place, report type, capture session, media, evidence, moderation/trust state, expiry.
- `Mission`: organiser, steward, geofence, permissions, safety, window, state, participants and outcome.
- `Evidence`: mission/report, session nonce hash, time, approximate/public and precise/restricted location, media hash, bag ID, reviewer.
- `Handover`: partner, accepted bag IDs, receipt, measured amount/unit, handover timestamp and reviewer.
- `RewardLedger`: immutable credit/debit, source event, user, amount, merchant, voucher ID and idempotency key.
- `Trip`: owner, dates, budget, stops and dependency references.
- `ImpactEvent`: measured metric, evidence references, time window and status.

Keep exact personal coordinates and raw media private. Public APIs return only coarse locations or zone IDs unless the user explicitly shares a precise point for navigation.

## 13. API contract (MVP)

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/destinations` | All four supported destination cards |
| GET | `/api/destinations/{destination_id}/overview` | Destination summary and source freshness |
| GET | `/api/destinations/{destination_id}/zones` | Zones for selected destination |
| GET | `/api/zones/{zone_id}` | Places, events and recent reports for a zone |
| GET | `/api/feed?destination_id=&zone_id=` | Destination/zone feed with trust labels |
| POST | `/api/reports` | Create report/capture session |
| POST | `/api/media/upload-url` | Get a pre-signed upload URL |
| POST | `/api/media/complete` | Confirm upload and enqueue processing |
| GET | `/api/missions?destination_id=` | List approved/open missions for a destination |
| POST | `/api/missions` | Submit a mission for steward review |
| POST | `/api/missions/{id}/join` | Join mission |
| POST | `/api/missions/{id}/evidence` | Submit mission proof |
| POST | `/api/missions/{id}/handover` | Record collector handover |
| POST | `/api/missions/{id}/review` | Steward/reviewer decision |
| GET | `/api/rewards/ledger` | User reward history |
| GET | `/api/impact?destination_id=` | Aggregated verified impact for a destination |
| POST | `/api/demo/replay-event` | Replay labelled test event; demo-only protected endpoint |

## 14. Reliability, privacy and security

- Source connectors use retries with exponential backoff, timeouts, rate limits, ETag/Last-Modified, content hashes and dead-letter queues.
- Queue consumers are idempotent because event delivery can be at-least-once.
- Apply AWS least-privilege IAM, secrets in Secrets Manager or deployment environment, no keys in the frontend and no secrets in Git.
- Use Cognito or a controlled demo identity setup; never rely on a hard-coded public demo user for real write permissions.
- Private S3 bucket, short-lived pre-signed URLs, upload size/type checks, malware/content moderation and lifecycle deletion.
- Explicit consent for location/video; minimisation and retention policy; protect precise current user location.
- Role-based access: contributor, local steward, merchant, reviewer and admin.
- Demo/test events are visually labelled and separated from observed source data.

## 15. Testing gates

1. Open-Meteo response parses for checked coordinates in all four destinations and displays correct attribution, geographic scope and fetch time.
2. GTFS importer reads a valid feed and reports the feed's published date; stale feed is labelled scheduled/static.
3. Official page monitor stores source URL, hash, checked time and detected content change; parser failure is visible.
4. User report uploads to private S3 and appears in moderation queue.
5. Duplicate media is detected and does not create a second rewardable event.
6. Mission cannot complete without required evidence and authorised handover record.
7. A reviewer other than organiser approves mission; only then points are credited once.
8. Voucher QR cannot be redeemed twice; ledger is append-only/idempotent.
9. Stale/unknown reports never display as live/official.
10. Demo replay updates the saved trip/zone and is labelled simulated.
11. Mobile and desktop critical paths work; map attribution and media consent are visible.

## 16. Definition of demo-ready

The deployed MVP is ready when a user can open VAAYA and see all four destination clusters; open each destination's populated page with places, source links, weather/context, community feed and missions; and use the shared report and mission components across destination IDs. The video then demonstrates the complete path in Goa: view source-backed conditions, submit a geotagged community report and short video, see it move through moderation, join an approved cleanup mission, submit staged evidence and a handover record, receive points only after reviewer approval, and view the impact dashboard. A saved trip reacting to one source/demo event is an additional proof point.
