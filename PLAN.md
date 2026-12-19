# PLAN.md — VAAYA Four-Destination Hackathon Execution Plan

## 1. Strategic decision

**Build VAAYA for all four destination clusters: Gulmarg, Goa, Rann of Kutch and Kaziranga.** Do not rename the product to a destination. Goa is the primary end-to-end video demonstration location because the community/coastal mission story is visually clear and has a useful mix of public sources. All four destination pages, data packs and shared community features must be present in the deployed MVP.

The central product is **community-led destination intelligence and verified local-impact missions**. Travel planning supports this central loop; it is not the main differentiator.

## 2. What the judges should understand

VAAYA connects:

1. Four destination packs with checked places, activities and source registries.
2. Public, source-attributed information such as weather, geography, public schedules and official notices.
3. First-party geotagged observations and short videos from people at those destinations.
4. Local stewards who review reports and organise missions.
5. Visitors who join community activities.
6. Verification evidence, including authorised waste handover where relevant.
7. XP, badges, Impact Points and demo local-shop voucher mechanics.
8. Destination impact dashboards that report evidence-backed outcomes.

Core promise: **See destinations as they are now. Join the people making them better.**

## 3. MVP feature cut

### P0 — must be deployed and working

- Premium responsive VAAYA landing page showing all four destinations.
- Four populated destination packs: Gulmarg, Goa, Rann of Kutch and Kaziranga.
- Destination page for each, with zones, 5–10 checked visitor places/activities (Goa: 15–25 across five zones), source links and coverage/freshness states.
- Shared Open-Meteo weather connector configured for checked coordinates in all four destination clusters, with attribution and observed time.
- Shared OSM-backed map/place model with attribution.
- Source trust/freshness labels and explicit unavailable/stale states.
- Community report form with in-app short video/photo upload to private S3, destination and zone association.
- Shared moderation/review queue and destination-filtered community feed.
- Destination-scoped community mission lifecycle: create → steward approve → join → evidence → handover record where cleanup applies → independent reviewer approve/reject.
- XP/badge + immutable Impact Points ledger; demo voucher clearly labelled non-cash/demo.
- Shared impact dashboard with destination filter; Goa seeded with the full demo mission.

### P1 — add if P0 works

- Goa GTFS import with published feed date and explicit static-schedule label.
- Official-page monitor for selected permitted public pages: Goa Tourism events, Gulmarg operator notices, Rann Utsav/Gujarat Tourism and Kaziranga official visitor/safari information.
- Saved trip and one Trip Impact workflow using a real source change or explicitly simulated test event.
- Video moderation/label assistance using Rekognition; Bedrock-grounded summary with source context.
- Merchant voucher redemption replay and local partner console.

**P1 status:** the saved trip workflow is implemented with an explicitly simulated source-change event. Optional Rekognition content-label assistance is implemented for separately opted-in JPEG/PNG and MP4 uploads; it is reviewer-only and does not make moderation decisions. An optional Bedrock trip explanation uses server-validated curated place/source context after deterministic impact selection and is disabled by default. Official-page polling remains off because permitted access for the selected sites could not be confirmed; a steward-reviewed manual observation workflow is available instead.

### P2 — future work

- Deeper government/operator integrations if public documentation and access are available.
- Live hotel rooms, bus seats, train seats, safari seats or activity inventory through authorised partners.
- Real merchant settlement and government/CSR funding agreements.
- Wider authority/NGO/collector integrations and deeper media intelligence.
- Expansion beyond the four selected destination clusters.

## 4. Four-person work allocation

| Person | Ownership | Concrete deliverables |
|---|---|---|
| A — AWS/backend lead | API Gateway, Lambda, DynamoDB, S3, EventBridge/SQS, deployment and security | Shared APIs and destination-scoped data model, source ingestion, media upload, review workflow and logs |
| B — Data/source lead | Four destination packs, Open-Meteo, OSM, GTFS and official source registry | Four populated packs, Goa five zones, 5–10 places per other destination, one common weather connector and permitted source monitoring |
| C — Frontend/UI lead | Design system, React pages, maps, destination switcher, feed and mission screens | Premium VAAYA landing page, all four destination cards/pages, responsive Goa demo journey and destination-aware community views |
| D — Community/verification lead | Roles, mission state machine, evidence, review, reward ledger and impact metrics | Shared mission flow for all destination IDs, anti-staging checks, reviewer console, XP/Impact Points and impact dashboard |

Everyone agrees on destination IDs, zone IDs, report schema, mission states and API contracts in the first hour. If team size differs, combine workstreams but retain clear ownership.

## 5. Build sequence (approximately 36–42 focused team-hours)

### Phase 0 — Lock the contract (Hour 0–1)

- Create a new clean-room repository named `vaaya-destination-intelligence` or similar.
- Fix four canonical destination IDs: `gulmarg`, `goa`, `rann_of_kutch`, `kaziranga`.
- Agree on a shared destination/zone/place/report/mission/evidence/reward schema.
- Set `demo_focus=true` only for Goa; do not use this flag to hide other destinations.
- Add `.env.example`, source attribution notices and demo-data labels.
- Deploy a blank health endpoint and frontend shell.

**Gate:** deployed frontend calls deployed backend; four destination IDs are returned from the API.

### Phase 1 — Build the visual skeleton (Hour 1–4)

- Create premium VAAYA hero and destination-selector section with all four places.
- Build a destination hub template shared by all four destination IDs.
- Create destination/zone detail, community feed, mission board and impact layouts.
- Add a prominent community-action CTA on every destination page.
- Make desktop/mobile layouts and nav flow work before full data population.

**Gate:** all four destination cards open distinct pages; all shared components render for any destination ID.

### Phase 2 — Seed four destination packs and source data (Hour 3–9)

- Create Gulmarg, Goa, Rann of Kutch and Kaziranga destination JSON packs.
- Curate 5–10 checked public places/activities for each; Goa has five zones and 15–25 places.
- Import/seed OSM geography with attribution and source IDs.
- Implement one Open-Meteo connector parameterised by destination coordinates; retrieve actual forecast data for each pack where supported.
- Store value, units, coordinates/geographic scope, source URL, fetched time and freshness.
- Add official source links for each destination; don't treat pages as APIs.
- Optionally import Goa GTFS and label the feed's publication date/static nature.

**OSM matching status:** the place schema now supports multiple OSM objects and cross-reference links. Gulmarg Gondola has two unverified candidate way IDs; the other seeded visitor places remain pending direct geometry checks. Do not render candidate IDs as verified pins.

**Goa GTFS data check (2026-12-19):** Kadamba's [official feed page](https://ktclgoa.com/gtfs/) reports its file was last updated 2025-01-20. The [feed registry](https://mobilitydatabase.org/feeds/gtfs/mdb-3630) lists service through 2025-08-01. The checked-in implementation displays this expired status, links the operator page and withholds old route predictions. Import only after the operator publishes a refreshed service period and the archive passes `scripts/validate_ktcl_gtfs.py`.

**Gate:** all four destination pages show populated place/experience cards and source-backed weather/context; source status is visible.

### Phase 3 — Community reports and media (Hour 8–14)

- Implement report categories shared across all destinations: crowd, cleanliness, access, facility issue, local event, activity update, local recommendation.
- Add capture session, pre-signed S3 upload, server receipt timestamp and destination/zone association.
- Add basic duplicate hash, file/type/size checks and moderation state.
- Add reviewer queue and feed cards with trust label and timestamps.
- Submit one original sample contribution in Goa and one smoke-test report in another destination.

**Gate:** report submitted in browser → private S3 object → destination-scoped DynamoDB record → review queue → approved feed on selected destination page.

### Phase 4 — Community mission lifecycle (Hour 13–21)

- Local steward creates a mission in any supported destination using destination-specific mission templates.
- Add steward approval with permission/safety fields.
- User joins; record roster and check-in.
- Mission evidence uses in-app capture and server nonce; capture baseline/during/after.
- Create unique bag QR IDs only after baseline capture where cleanup applies.
- Add handover record fields for authorised collector/partner and receipt/weight where available.
- Reviewer (not organiser) approves/rejects.
- Use Goa as the fully prepared video mission; ensure same APIs accept the other three destination IDs.

**Gate:** mission state transitions work; completion is blocked when required evidence/reviewer approval is missing.

### Phase 5 — Gamification, rewards and impact (Hour 19–25)

- Award XP for participation and accepted contributions under caps.
- Award Impact Points only after approved mission evidence/handover.
- Store credits/debits in an append-only ledger with idempotency keys.
- Create demo local-shop vouchers with zero real-world cash value, visibly labelled DEMO.
- Build shared dashboard with destination filter: participants, approved missions, accepted handovers, evidence-backed quantity and voucher redemptions.

**Gate:** duplicate review events cannot duplicate points; rejected missions earn no Impact Points; dashboard filters by all four destination IDs.

### Phase 6 — Trip impact and intelligence polish (Hour 23–30)

- Save an itinerary referencing destination/zone/place IDs.
- Connect itinerary stops to source facts and activity dependencies.
- Implement one source-change flow: actual detected source change or labelled simulated event.
- Mark impacted stop and suggest a curated alternative from the same destination.
- Add Bedrock explanation only after deterministic logic produces facts/options.

**Gate:** changing a fact produces a visible, explainable trip consequence without modifying unrelated destinations.

### Phase 7 — QA, security, polish and recording (Hour 29–36/42)

- Run four-destination acceptance tests.
- Test Goa's full community mission journey.
- Test destination switching, source links, timestamps, media privacy and role permissions.
- Verify no mock fact is shown as live.
- Reset demo accounts and seed reproducible records.
- Record a three-minute video that first shows all four, then demonstrates Goa deeply.
- Prepare a fallback recording with clearly labelled demo events if external source availability changes.

**Gate:** all four destination pages work, and the Goa demo story can be repeated from a clean browser session.

## 6. Critical path

`New repo → shared destination schema → four destination packs → reusable hub UI → live/public source connector → local report/media upload → steward review → mission evidence/handover → points ledger → destination impact dashboard → Goa demo recording`.

Do not delay the working community loop while trying to perfect a generic AI chatbot or hotel/transport booking integration.

## 7. Demo data strategy

- Use actual Open-Meteo responses for all four destination coordinates where available; display attribution, geographic scope and fetched time.
- Use public OSM information with attribution and source IDs.
- Use Goa GTFS only as a static schedule with its feed date, after validating the downloaded file.
- Use official source links and manually curated records for Gulmarg, Rann and Kaziranga; do not invent official changes.
- Use real in-app captured sample media from consenting team members; label it demo/team content if it is not from a real local contributor.
- Use a simulated source-change event only with an on-screen `DEMO / SIMULATED` label.
- Use a simulated merchant voucher labelled `DEMO — NO CASH VALUE`.
- Never fabricate official closures, lifeguard status, safari availability, cleanup amount, waste handover or government subsidy.

## 8. Acceptance checklist

### Four-destination coverage
- [ ] Four destination cards are shown and selectable.
- [ ] Each destination page has a populated data pack, zones, checked places/activities and source registry.
- [ ] Each page uses the same community feed and mission components.
- [ ] Weather connector returns actual responses for checked coordinates where available and shows attribution/time/scope.
- [ ] Destination/source states show stale, unavailable and conflicting information honestly.

### Community
- [ ] User submits a report with in-app media and destination/zone selection.
- [ ] Upload goes to private S3 through a pre-signed URL.
- [ ] Feed shows destination, zone, timestamp, trust/moderation state and attribution.
- [ ] A steward can approve/reject; a user cannot self-verify a high-trust claim.

### Missions and rewards
- [ ] Steward can create/approve a safe destination-appropriate mission.
- [ ] Participant roster and capture session are recorded.
- [ ] Cleanup mission requires handover evidence before environmental-impact completion.
- [ ] Reviewer is independent from organiser.
- [ ] Duplicate evidence/events do not create repeated points.
- [ ] Rejected/incomplete mission earns no Impact Points.
- [ ] Voucher is clearly demo-only unless there is a real partner agreement.

### Demo/operations
- [ ] All four destination pages and the full Goa walkthrough are deployed.
- [ ] Logs and failure states are visible.
- [ ] Test events and seeded records are labelled.
- [ ] No secrets are committed.
- [ ] Three-minute recording has a working fallback.

## 9. Three-minute video plan

See [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md). Start by showing all four destination cards/pages. Then use Goa for the complete community journey: live hub, local report/video, steward review, community mission, evidence/handover, rewards and impact dashboard.

## 10. Risks and stop rules

- If Open-Meteo is unavailable for a location, use the last successful response with a stale label; never invent current weather.
- If GTFS fails validation or appears too old, omit route predictions and show the official link.
- If official page monitoring is blocked or terms are unclear, use manually curated source records and original links.
- If no authorised collector can be represented in the demo, label handover flow as a test scenario and do not publish it as a real completed cleanup.
- If video AI is slow, keep moderation status pending and show reviewer action; do not fake processing success.
- If time is short, deliver four selectable destination packs and the Goa report→mission→review→rewards flow before Bedrock or Trip Impact polish.

## 11. Clean-room competition reminder

Create new code in a new repository. Old VAAYA is a requirements reference only; do not reuse its source files, commit history, UI or model weights in the submission if the event rules prohibit prior project work. Record the real start date and keep commit history authentic.
