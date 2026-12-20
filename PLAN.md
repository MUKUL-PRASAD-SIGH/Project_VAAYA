# PLAN.md — VAAYA Four-Destination Hackathon Execution Plan

## Delivery status — 2026-12-19

This section is the current source of truth for what is implemented and what still needs live data, infrastructure, or acceptance work.

**Status key:** **DONE** means implemented in the repository. **READY · NOT LIVE** means implementation or deployment files exist but have not been deployed and exercised against live AWS resources. **BLOCKED ON INPUT** means completion depends on an external source, permission, or consented material. **OPEN** means work remains.

### At a glance

| Workstream | Status | What is in the repository / what remains |
|---|---|---|
| Foundation and frontend | **DONE** | Responsive VAAYA landing page, four selectable destination hubs, shared destination-aware sections and route handling. |
| Destination packs and source registry | **DONE · DATA REVIEW OPEN** | Four destination packs, zones and 40 source-linked visitor place references. Exact OSM place matches are still pending. |
| Weather and source status | **DONE · LIVE RESPONSES NEED ACCEPTANCE PASS** | Shared Open-Meteo connector with source attribution, scope, fetch time, stale and unavailable states. Runtime responses still need a four-destination acceptance pass. |
| OSM maps | **PARTIAL** | OSM context map is shown for each destination using its disclosed representative coordinate. No attraction pins are shown; exact feature matching remains open. |
| Community reports and media | **READY · NOT LIVE** | Report form, checksums, private S3 presigned-upload flow, review queue and destination feed are implemented. AWS resources are not deployed; no consented demo reports or media are seeded. |
| Missions, verification and rewards | **READY · NOT LIVE** | Steward and reviewer flows, private evidence, check-ins, batch/QR records, handover, idempotent capped ledger, wallet and impact dashboard are implemented. Live resources and a repeatable Goa mission are not configured. |
| Saved trip and Trip Impact | **DONE · SIMULATED EVENT** | Browser-saved itinerary and deterministic impact workflow use an explicitly labelled simulated source change. Optional grounded Bedrock explanation is implemented and disabled by default. |
| Optional media assistance | **DONE · DISABLED BY DEFAULT** | Opt-in Rekognition suggestions are reviewer-only. Infrastructure attaches optional AI permissions only when explicitly enabled. |
| Official-page monitoring | **BLOCKED ON ACCESS TERMS** | Automated polling remains off. A steward-submitted, independently reviewed source observation workflow is available. |
| Goa GTFS | **BLOCKED ON FRESH FEED** | Validator and expired-feed status are implemented. The checked feed is too old for route predictions; a refreshed operator feed is required. |
| Deployment | **READY · NOT LIVE** | Lambda/API Gateway template, cross-platform package script, Amplify build config and deployment guide are in the repo. No AWS resources or Amplify site have been provisioned. |
| QA and video | **OPEN** | Four-destination and Goa end-to-end acceptance pass, seeded consented demo journey and three-minute recording remain outstanding. |

### Implemented feature inventory

- **Destination experience:** four destination cards and hubs; zone, place and source APIs; shared weather panel; representative OSM context maps; Goa transit-feed status; saved trip planner.
- **Community:** destination/zone-scoped report submission, media upload intents, private object storage design, duplicate and file checks, moderation status, reviewer queue and approved destination feed.
- **Missions:** destination-scoped templates and steward creation/review; participant profiles and roster; geofenced check-ins; in-app evidence uploads; unique batch labels and scan records; authorised-handover records; independent evidence review.
- **Impact and rewards:** capped and idempotent XP/Impact Points ledger, participant wallet and badges, destination-filtered evidence dashboard, demo vouchers and partner replay console. Demo vouchers have no cash value or real merchant benefit.
- **Source and AI features:** reviewed manual source observations; deterministic simulated Trip Impact; optional context-grounded Bedrock explanation; consent-based, reviewer-only Rekognition labels. AI features are disabled unless configured.
- **Operations:** Lambda packaging and handler, API Gateway/SAM template, least-scope community access policy, separately attachable optional AI policies, Amplify monorepo build configuration and deployment instructions.

### Remaining work, in dependency order

1. **Deploy and configure:** create the community AWS stack, package and deploy the API, configure operator secrets and exact CORS origins, connect Amplify, and set `VITE_API_BASE_URL`. Deployment is not complete until `/health` and all four hubs work on the hosted site.
2. **Finish place geography:** directly review all 40 place references against OSM object geometry and extent. The two Gulmarg Gondola way IDs remain candidates only. Add verified IDs only after the review; keep unresolved entries unpinned.
3. **Refresh transit data:** wait for a new Kadamba feed with a current published service period, validate it with `scripts/validate_ktcl_gtfs.py`, then import and label it as static schedule data.
4. **Prepare an honest demo:** collect original media with contributor consent; configure authorized steward, reviewer and (if applicable) collector details; create a reproducible Goa mission and records. Do not invent participants, permissions, handover, measurements or impact.
5. **Run acceptance and security review:** verify all four destinations and the full Goa report → review → mission → evidence/handover → independent review → reward/dashboard journey against deployed resources. Check privacy, CORS, permissions, failure states and retention before public traffic.
6. **Record the demo:** record the three-minute walkthrough and a fallback only after the deployed demo journey can be repeated from a clean session.

**Launch blockers:** AWS account access and an approved deployment window; reviewed OSM matches; a renewed GTFS feed if transit predictions are in scope; consented demo media and authorized mission/collector details; completion of deployed acceptance checks; and deployed validation plus owner approval of abuse controls and retention/withdrawal policy before broad public write access. The code repository alone does not satisfy the plan's “deployed and working” P0 gate.

**Latest pushed feature commits:** `11cae5b` (destination context maps), `bd9d548` (Lambda and Amplify deployment setup). Earlier feature history includes reviewed source observations and grounded Trip Impact explanations.

### Execution handoffs

- [`docs/CODE_OWNER_HANDOFF.md`](docs/CODE_OWNER_HANDOFF.md) — agent/code tasks, automated checks, data review and safe handoff to AWS.
- [`docs/AWS_OWNER_RUNBOOK.md`](docs/AWS_OWNER_RUNBOOK.md) — detailed manual Amplify, CloudFormation, Secrets Manager and SAM deployment procedure.
- [`docs/INTEGRATION_AND_DEMO_RUNBOOK.md`](docs/INTEGRATION_AND_DEMO_RUNBOOK.md) — automation-first integration, complete endpoint inventory, AWS/UI data-sync checks and the live demo walkthrough.
- [`docs/PENDING_WORK_SEQUENCE.md`](docs/PENDING_WORK_SEQUENCE.md) — ordered remaining work, ownership and explicit manual-versus-automated gates.

### Local verification layer — 2026-12-19

Code-owner handoff section 2 now has repeatable OpenAPI contract and mocked
behavior tests, an offline source-data validator, a read-only deployed smoke
script and an explicitly gated synthetic staging workflow (observation or
cleanup). See [`docs/VERIFICATION.md`](docs/VERIFICATION.md) for commands, coverage
and limits. The readiness work is merged and pushed on `main`; the deployed
scripts have only been exercised with mocked responses, not against AWS. OSM
candidates remain unverified. Public-write abuse/retention blockers and
runtime/deployed acceptance remain open. This does not change deployment or
live acceptance status.

### Remaining-local-work checkpoint — 2026-12-19

The code-owner preparation now includes the 40-row human OSM worksheet, a
recorded four-point upstream weather check and an actual published GTFS archive
rejection. A staging-only server write gate defaults deployed writes to disabled
and requires an exact approved API ID/IP list with a 24-hour expiry. Optional
bounded logs use a new group only. Frontend cross-origin evidence completion,
future GTFS validation and dependency CA-bundle packaging regressions are fixed.
The recorded supported-environment run passes 68 tests; this Windows runner
passes the frontend, source, compile and artifact checks, but the full unittest
suite is blocked by its intentional socket-deny patch colliding with
Starlette's local TestClient socket pair. See [`docs/AWS_READINESS_CHECK.md`](docs/AWS_READINESS_CHECK.md)
and [`docs/CODE_RELEASE_HANDOFF.md`](docs/CODE_RELEASE_HANDOFF.md) for evidence
and limits. The readiness changes are merged and pushed on `main` (`e73e0d2`).
No AWS resources were accessed or deployed. Human OSM/permission/consent review,
completed-media retention/public abuse policy, Git handoff and live acceptance
remain gates. Do not interpret this local checkpoint as a deployed completion.

## Final demo execution plan — AWS owner + demo operator

The goal is a polished, honest and repeatable final video. The AWS owner has
the account; the demo operator owns rehearsal, evidence and recording.

### 1. Deploy the protected demo environment

Pull the latest `main` SHA, choose the approved region (`ap-south-1` unless
another is recorded), deploy `infra/aws/community-reports.yaml`, build/check
`dist/vaaya-api.zip`, and deploy `infra/aws/api.yaml`. Start with
`WriteAccessMode=disabled`, exact Amplify CORS, correct table outputs and the
operator secret ARN. Keep Bedrock, Rekognition, optional logs and public writes
disabled unless separately approved. Connect the private repository to Amplify
using `main`, root `amplify.yml`, `AMPLIFY_MONOREPO_APP_ROOT=frontend` and
`VITE_API_BASE_URL=<deployed API URL>`. Keep Amplify password-protected during
setup.

### 2. Pass hosted smoke checks before rehearsal

Confirm `/health`, `/openapi.json`, all four destination hubs, weather/source
cards, direct refreshes, exact-origin CORS and CloudWatch health. Stop on any
Lambda import, missing environment, IAM, DynamoDB, S3 or browser CORS error.

### 3. Prepare honest demo data

Use isolated staging. Prepare one original consented Goa photo/video, an
authorized steward, a separate reviewer, an authorized collector when required,
one permitted Goa mission, one pseudonymous participant and a valid schedule.
Never invent permissions, people, weights, receipts or impact. Keep `Pending
review`, `Verified`, `DEMO / SIMULATED`, `DEMO — NO CASH VALUE`, expired/static
transit and AI-disabled labels visible where applicable.

### 4. Rehearse the complete Goa journey

From a clean browser, show the landing page and four destinations; open Goa;
show zones, sources, weather, OSM context and honest transit status; submit the
consented report; approve it from a separate reviewer; create and independently
approve a mission; join as participant; capture check-in/evidence; record
authorized handover; approve evidence; show wallet, impact dashboard and
demo-only voucher; then show saved trip and the labelled simulated source-change
alternative. Repeat this run once without errors before filming.

### 5. Record the three-minute video

1. **0:00–0:20:** landing page and four-destination promise.
2. **0:20–0:45:** Gulmarg, Goa, Rann of Kutch and Kaziranga.
3. **0:45–1:15:** Goa sources, weather, OSM scope and expired/static transit.
4. **1:15–2:25:** report → review → mission → check-in → evidence → handover → independent approval → rewards/dashboard.
5. **2:25–2:50:** saved trip and clearly labelled simulated Trip Impact change.
6. **2:50–3:00:** return to all four destinations and distinguish live, verified and simulated information.

### 6. Final release gate

Do not publish until AWS is stable, all four destinations load, the Goa flow is
repeatable, API/UI/S3/DynamoDB records reconcile, consent is documented,
steward and reviewer identities are separate, no fabricated evidence is shown,
public writes remain disabled or isolated, and a fallback recording exists.
The remaining external gates are AWS deployment, hosted validation, consented
Goa data, one complete staging run and the recording.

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

**P1 status:** saved trips and Trip Impact are implemented with a clearly labelled simulated source-change event. Optional Rekognition label assistance is implemented for separately opted-in JPEG/PNG and MP4 uploads; it is reviewer-only and makes no moderation decisions. Optional Bedrock explanations use server-validated curated place/source context after deterministic impact selection and remain disabled by default. Merchant voucher replay is implemented as a zero-cash demo flow. Automated official-page polling remains off because permitted access for selected sites could not be confirmed; stewards can submit observations for independent review. Goa GTFS import remains open until the operator publishes a refreshed service period.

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
**Status: IMPLEMENTED · deployment gate open.** Canonical IDs, shared schemas, `.env.example`, source/data labels and the health endpoint are present. A deployed frontend-to-API health check remains outstanding.

- Create a new clean-room repository named `vaaya-destination-intelligence` or similar.
- Fix four canonical destination IDs: `gulmarg`, `goa`, `rann_of_kutch`, `kaziranga`.
- Agree on a shared destination/zone/place/report/mission/evidence/reward schema.
- Set `demo_focus=true` only for Goa; do not use this flag to hide other destinations.
- Add `.env.example`, source attribution notices and demo-data labels.
- Deploy a blank health endpoint and frontend shell.

**Gate:** deployed frontend calls deployed backend; four destination IDs are returned from the API.

### Phase 1 — Build the visual skeleton (Hour 1–4)
**Status: IMPLEMENTED · acceptance pass open.** The responsive landing page, destination hubs and shared feature screens are in place; verify route and viewport behavior during Phase 7.

- Create premium VAAYA hero and destination-selector section with all four places.
- Build a destination hub template shared by all four destination IDs.
- Create destination/zone detail, community feed, mission board and impact layouts.
- Add a prominent community-action CTA on every destination page.
- Make desktop/mobile layouts and nav flow work before full data population.

**Gate:** all four destination cards open distinct pages; all shared components render for any destination ID.

### Phase 2 — Seed four destination packs and source data (Hour 3–9)
**Status: PARTIAL.** Four packs, zones, source-linked places, weather integration, source status and OSM context maps are implemented. Direct OSM matching and a current Goa GTFS archive remain open.

- Create Gulmarg, Goa, Rann of Kutch and Kaziranga destination JSON packs.
- Curate 5–10 checked public places/activities for each; Goa has five zones and 15–25 places.
- Import/seed OSM geography with attribution and source IDs.
- Implement one Open-Meteo connector parameterised by destination coordinates; retrieve actual forecast data for each pack where supported.
- Store value, units, coordinates/geographic scope, source URL, fetched time and freshness.
- Add official source links for each destination; don't treat pages as APIs.
- Optionally import Goa GTFS and label the feed's publication date/static nature.

**OSM matching status:** the place schema supports multiple OSM objects and cross-reference links. Each destination now shows an OSM context map centered on its representative forecast coordinate, with source and scope disclosure. Of 40 visitor place references, 39 remain unmatched and Gulmarg Gondola has two unverified candidate way IDs. Do not render candidate IDs as verified pins. See [`docs/osm-place-matches.md`](docs/osm-place-matches.md).

**Goa GTFS data check (2026-12-19):** Kadamba's [official feed page](https://ktclgoa.com/gtfs/) reports its file was last updated 2025-01-20. The [feed registry](https://mobilitydatabase.org/feeds/gtfs/mdb-3630) lists service through 2025-08-01. The checked-in implementation displays this expired status, links the operator page and withholds old route predictions. Import only after the operator publishes a refreshed service period and the archive passes `scripts/validate_ktcl_gtfs.py`.

**Gate:** all four destination pages show populated place/experience cards and source-backed weather/context; source status is visible.

### Phase 3 — Community reports and media (Hour 8–14)
**Status: IMPLEMENTED · NOT LIVE.** UI, API, private-upload design, validation, moderation and review/feed flows are in the repository. Deploy AWS resources and use consented media for the end-to-end gate.

- Implement report categories shared across all destinations: crowd, cleanliness, access, facility issue, local event, activity update, local recommendation.
- Add capture session, pre-signed S3 upload, server receipt timestamp and destination/zone association.
- Add basic duplicate hash, file/type/size checks and moderation state.
- Add reviewer queue and feed cards with trust label and timestamps.
- Submit one original sample contribution in Goa and one smoke-test report in another destination.

**Gate:** report submitted in browser → private S3 object → destination-scoped DynamoDB record → review queue → approved feed on selected destination page.

### Phase 4 — Community mission lifecycle (Hour 13–21)
**Status: IMPLEMENTED · DEMO INPUTS OPEN.** The shared steward, participant, evidence, handover and independent-review workflows are implemented. A permitted, repeatable Goa mission and live resources are not configured.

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
**Status: IMPLEMENTED · LIVE DATA OPEN.** Capped idempotent rewards, wallet, demo vouchers and destination dashboard are implemented. Deployed persistence and real reviewed records are needed for acceptance.

- Award XP for participation and accepted contributions under caps.
- Award Impact Points only after approved mission evidence/handover.
- Store credits/debits in an append-only ledger with idempotency keys.
- Create demo local-shop vouchers with zero real-world cash value, visibly labelled DEMO.
- Build shared dashboard with destination filter: participants, approved missions, accepted handovers, evidence-backed quantity and voucher redemptions.

**Gate:** duplicate review events cannot duplicate points; rejected missions earn no Impact Points; dashboard filters by all four destination IDs.

### Phase 6 — Trip impact and intelligence polish (Hour 23–30)
**Status: IMPLEMENTED WITH A SIMULATED EVENT.** Saved itineraries and deterministic impact results are browser-local and the source-change example is labelled simulated. Optional grounded Bedrock explanation is implemented but disabled by default.

- Save an itinerary referencing destination/zone/place IDs.
- Connect itinerary stops to source facts and activity dependencies.
- Implement one source-change flow: actual detected source change or labelled simulated event.
- Mark impacted stop and suggest a curated alternative from the same destination.
- Add Bedrock explanation only after deterministic logic produces facts/options.

**Gate:** changing a fact produces a visible, explainable trip consequence without modifying unrelated destinations.

### Phase 7 — QA, security, polish and recording (Hour 29–36/42)
**Status: OPEN.** No deployed acceptance run, repeatable seeded demo journey or video recording is recorded yet.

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

The checklist below tracks repository implementation separately from live deployment. **DONE** items still need the Phase 7 acceptance pass before they count as accepted in a deployed MVP.

Checklist key: `[x]` implemented in code; `[~]` partially complete or awaiting live verification/input; `[ ]` open.

### Four-destination coverage
- [x] Four destination cards are shown and selectable in the implemented frontend.
- [~] Each destination page has a populated data pack, zones and source-linked visitor references. **Open:** direct OSM geometry matching for all 40 references; source names do not establish current access or operating status.
- [x] Each page uses the shared community feed and mission components.
- [~] The shared weather connector fetches runtime data and shows attribution, time and scope. **Open:** record a live acceptance result for each destination after deployment.
- [x] Weather and source workflows expose stale, unavailable and review states. **Open:** validate these states against live sources during acceptance.

### Community
- [x] The frontend and API implement report submission with in-app media and destination/zone selection.
- [~] Private S3 upload uses presigned URLs in the implementation and is defined in CloudFormation. **Open:** deploy and verify the browser → S3 → DynamoDB path.
- [x] Feed and review views carry destination, zone, server time and moderation/trust status.
- [~] Token-gated review actions are implemented. **Open:** configure distinct operator secrets and confirm reviewer permissions in the deployed environment.

### Missions and rewards
- [~] Steward mission creation, safety/permission fields and approval are implemented. **Open:** configure an authorized steward and demonstrate a real permitted mission.
- [x] Participant roster, geofenced check-ins and capture/evidence records are implemented.
- [x] Cleanup completion requires recorded handover evidence and independent review.
- [x] Independent reviewer workflow is implemented separately from mission organisation.
- [x] Reward issuance uses idempotency keys and monthly caps.
- [x] Rejected/incomplete missions do not earn Impact Points.
- [x] Vouchers are clearly demo-only and carry no cash value or real merchant benefit.

### Demo/operations
- [ ] All four destination pages and the full Goa walkthrough are deployed. **Open:** AWS and Amplify resources have not been provisioned.
- [~] Logging policy, health endpoint and frontend/API failure states are implemented. **Open:** inspect deployed logs and exercise failures.
- [~] Simulated Trip Impact is visibly labelled. **Open:** no consented sample reports, mission evidence or repeatable seeded Goa records are present.
- [x] Secrets are excluded from Git; operator credentials are supplied through deployment configuration.
- [ ] Three-minute recording and fallback recording are not yet produced.

## 9. Three-minute video plan

See [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md). Start by showing all four destination cards/pages. Then use Goa for the complete community journey: live hub, local report/video, steward review, community mission, evidence/handover, rewards and impact dashboard.

## 10. Risks and stop rules

- If Open-Meteo is unavailable for a location, use the last successful response with a stale label; never invent current weather.
- If GTFS fails validation or appears too old, omit route predictions and show the official link.
- If official page monitoring is blocked or terms are unclear, use manually curated source records and original links.
- If no authorised collector can be represented in the demo, label handover flow as a test scenario and do not publish it as a real completed cleanup.
- If video AI is slow, keep moderation status pending and show reviewer action; do not fake processing success.
- If time is short, deliver four selectable destination packs and the Goa report→mission→review→rewards flow before Bedrock or Trip Impact polish.
- AWS deployment may create billable resources; deploy only in an approved account and review the stack parameters before creating resources.
- Do not mark the MVP “complete” from code status alone. The deployed four-destination and Goa end-to-end gates must pass, and all demo records must have truthful consent, permission, source and evidence labels.

## 11. Clean-room competition reminder

Create new code in a new repository. Old VAAYA is a requirements reference only; do not reuse its source files, commit history, UI or model weights in the submission if the event rules prohibit prior project work. Record the real start date and keep commit history authentic.
