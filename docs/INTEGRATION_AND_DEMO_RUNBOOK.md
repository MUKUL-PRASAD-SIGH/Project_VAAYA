# Integration, endpoint validation and demo runbook

- **Driver:** code owner coordinates the sequence; AWS owner reports deployment state, operates AWS and drives the human browser walkthrough. With two-person staffing, these are the two owners; a contributor or local authority/collector may still need to provide their own consent or permission directly.
- **Code tasks:** [`CODE_OWNER_HANDOFF.md`](CODE_OWNER_HANDOFF.md)
- **Manual AWS tasks:** [`AWS_OWNER_RUNBOOK.md`](AWS_OWNER_RUNBOOK.md)
- **Feature plan and current status:** [`PLAN.md`](../PLAN.md)

## Purpose and order

This runbook takes VAAYA from a pushed code commit to a validated hosted walkthrough. Keep the order below:

1. Code owner runs automated local build, contract and safety checks.
2. AWS owner deploys that exact commit to the protected staging environment.
3. Code owner runs read-only deployed smoke tests, then the gated API integration workflow.
4. Both owners reconcile API responses, private S3 objects, DynamoDB records and UI state.
5. Human demo operator performs the live UI walkthrough using consented content and an authorized mission.
6. The code owner records results and updates the acceptance checklist in `PLAN.md`.

Do not start the live walkthrough while automated or endpoint checks are failing. Do not treat local mocks or a successful build as evidence that live AWS integrations work.

## Roles and sign-off

| Work | Code owner / coding agent | AWS owner / human operator |
|---|---|---|
| Application code, API schemas, scripts and frontend | Owns implementation, tests and fixes | Reviews deployed behavior and supplies sanitized errors |
| Build, contract checks and endpoint smoke | Runs and records results | Provides base URL and deployment SHA; does not provide token contents |
| AWS account, IAM, CloudFormation, Secrets Manager, Amplify | Prepares reviewed templates and commands; analyzes sanitized events | Performs every console/credential/secret/resource action manually |
| Data verification | Prepares OSM/GTFS review worksheet and validators | Human confirms real-world place identity, source terms, permission and partner details |
| Media and demo records | Provides safe test fixture workflow and UI | Obtains contributor consent and approved mission/collector details |
| Final demo | Helps fix UI/integration defects and maintains script | Drives browser, camera/location permission, operator accounts and recording |

The AWS owner keeps credentials and all operator token values private. The agent can work from a token-presence confirmation, not the token value. Never commit live participant credentials, original media or signed S3 URLs.

## Gate 0 — Freeze inputs and protect staging

Before testing, both owners record:

- code commit SHA and clean/dirty state;
- AWS Region and stack names;
- Amplify branch URL and its access-control state;
- API base URL;
- whether tests are read-only, synthetic staging writes, or real consented demo actions;
- a unique run ID, e.g. `TEST-ONLY-20261219-01`.

Use a dedicated staging stack and test data. Keep staging protected from public visitors. Never run write automation against an unknown host or production data. The API has an accountless participant profile design; do not create many test profiles to work around a failed test. The community bucket has S3 lifecycle rules (unfinished uploads after 1 day, rejected tagged report media after default 7 days, promoted report media after default 180 days, mission evidence after default 365 days), but expiry is asynchronous, applies only to S3 objects and retains DynamoDB metadata; this script performs no cleanup DELETEs and CloudFormation retains the community bucket/tables.

**API exposure warning:** Amplify branch password protection only protects the website. The API Gateway URL is publicly callable; CORS does not stop non-browser clients, and the shared throttle does not enforce per-person limits. The repository adds a fail-closed per-source rate limiter and S3 lifecycle retention, but both still need deployed validation and owner-approved public abuse/consent-withdrawal policy. Do not expose real demo data or invite public writes before that review. Keep automated writes limited to isolated staging data.

## Gate 1 — Automated local checks

The repository now provides the checks and smoke tools described in
[`VERIFICATION.md`](VERIFICATION.md), including exact commands, dependencies,
expected results, credential handling and staging write gates. Run the local
suite with `.venv/bin/python -m unittest discover -s tests -v` and the offline
catalog check with `.venv/bin/python scripts/validate_source_data.py` after
installing `backend/requirements-dev.txt`.

The code owner runs these checks on the commit that will be deployed:

1. `cd frontend`; install from the lockfile with `npm ci`; run `npm run build` (which includes TypeScript checking).
2. In a fresh backend virtual environment, install `backend/requirements.txt`; compile/import the FastAPI app and Lambda handler.
3. Run the backend unit and API contract tests. Include every method/path in the endpoint inventory below; assert request schemas, required query fields, response models and role headers from generated OpenAPI.
4. Run the static data validator for destination IDs, zones, source references, geography status and dates. Keep pending OSM references pending.
5. Run `python scripts/package_lambda.py`; verify `dist/vaaya-api.zip` targets Python 3.12 x86_64, includes `handler.handler`, app modules and `data/`, and contains no secrets/caches.
6. Run `sam validate --lint --template-file infra/aws/api.yaml` and validate the community template. Attach the validation output to the release note.
7. Ensure AI features remain disabled in the default staging parameters and confirm the optional policies are not attached when disabled.
8. Commit any fixes, push, record the final SHA and give that SHA to the AWS owner. Do not deploy uncommitted local changes.

**Pass condition:** all automated checks are green on one commit SHA and the code owner identifies the exact Lambda archive created from that SHA.

## Gate 2 — Deployment handoff

The AWS owner deploys the code SHA and reports the items listed in [`AWS_OWNER_RUNBOOK.md`](AWS_OWNER_RUNBOOK.md#handoff-to-integration-testing). The code owner then checks:

1. API `/health` returns HTTP 200 and the expected service name.
2. `/openapi.json` returns valid JSON and its paths/methods match the checked-in contract.
3. Amplify's deployment log shows the same code SHA, `frontend` app root and successful build.
4. The API and S3 both allow the exact Amplify origin. Browser requests must not be tested from `localhost` unless it was deliberately allow-listed.
5. `/destinations/goa` can be opened and refreshed directly; a missing JS/CSS asset must return 404, not the SPA HTML shell.
6. CloudWatch shows no Lambda import error, missing environment variable, DynamoDB access denial or S3 signature/CORS failure.

Do not move beyond this gate if a required table/index is not active or API environment variables are missing. AWS owner checks only environment variable names, not their values.

## Gate 3 — Automated deployed endpoint validation

The code owner runs the read-only smoke script against the API URL supplied by the AWS owner. The script must print method, sanitized path, HTTP status, elapsed time and pass/fail. It must redact auth headers, query values that are credentials, object URLs and response media URLs.

### Public endpoint inventory

Call each path with a valid destination/query. Expect HTTP 200 and schema-valid JSON unless the endpoint's documented status is intentionally unavailable. A stale or unavailable **weather status in a valid response** is acceptable; a malformed response, wrong destination or fabricated live fact is not.

| Method and path | Validation |
|---|---|
| `GET /health` | 200; `status=ok`; expected service name |
| `GET /openapi.json` | valid OpenAPI; inventory matches this table |
| `GET /api/v1/destinations` | exactly the four canonical IDs; all include weather-location scope/source |
| `GET /api/v1/destinations/{destination_id}` | each of four IDs returns the matching record |
| `GET /api/v1/destinations/{destination_id}/zones` | every zone points to the requested destination |
| `GET /api/v1/destinations/{destination_id}/places` | valid source IDs and geography states; candidate OSM IDs remain unverified |
| `GET /api/v1/destinations/{destination_id}/sources` | source registry resolves for each destination |
| `GET /api/v1/destinations/{destination_id}/weather` | response reports source, fetched/observed time, coordinate scope and freshness/status |
| `GET /api/v1/destinations/{destination_id}/impact` | configured aggregate response; empty initial values are valid, missing-table failure is not |
| `GET /api/v1/destinations/goa/transit-feed` | explicitly reports expired/unavailable feed and withholds stale predictions |
| `GET /api/v1/destinations/{destination_id}/source-notes` | returns reviewed notes only; an empty list is valid |
| `GET /api/v1/mission-templates?destination_id={id}` | templates are destination-scoped |
| `GET /api/v1/missions?destination_id={id}` | public response excludes private organiser, safety plan and meeting coordinates |
| `GET /api/v1/missions/{mission_id}` | public fields only; valid mission ID from staging |
| `GET /api/v1/reports?destination_id={id}` | approved reports only; an empty list is valid |
| `GET /api/v1/trip-impact/explanation/status` | explicit disabled status in default deployment |
| `GET /api/v1/destinations/{destination_id}/status` | destination operational status (`unknown_stale` until verified/ingested evidence exists) |
| `GET /api/v1/routes/{route_id}/status` | catalogued corridor or zone operational status |
| `GET /api/v1/alerts?destination_id={id}` | active non-expired destination or corridor status alerts |
| `GET /api/v1/evidence/{status_event_id}` | evidence metadata and short-lived snapshot URL for an ingested event |
| `GET /api/v1/demo-vouchers` | clearly demo/non-cash offer catalog |

Run the destination routes for `gulmarg`, `goa`, `rann_of_kutch` and `kaziranga`, not just Goa. For Goa, also check the five zone IDs and `transit-feed` response.

### Protected and participant endpoint inventory

All paths must exist in OpenAPI. For positive checks use staging data and the correct role. First call role-protected paths without a token and with a deliberately invalid token; once tokens are configured, the expected result is rejection (normally 403). A 503 may indicate a missing operator configuration and is a failed readiness gate, not a successful auth test.

| Method and path | Access / positive check |
|---|---|
| `POST /api/v1/media/upload-url` | public contribution; valid staging media metadata returns upload intent |
| `POST /api/v1/reports` | public contribution; completes only a valid pending upload intent |
| `GET /api/v1/review/reports` | `X-VAAYA-Reviewer-Token`; returns pending staging report |
| `POST /api/v1/review/reports/{report_id}` | reviewer token; approve/reject with required rejection reason |
| `POST /api/v1/review/reports/{report_id}/moderation-assist/refresh` | reviewer token; verify explicit disabled/unavailable state when AI is off; no model call |
| `POST /api/v1/participants/profile` | creates a pseudonymous staging profile; store returned credential only in the test process/browser |
| `GET /api/v1/participants/profile` | `X-VAAYA-Participant-ID` + `X-VAAYA-Participant-Profile-Token` |
| `GET /api/v1/participants/profile` | `X-VAAYA-Participant-ID` + `X-VAAYA-Participant-Profile-Token` |
| `POST /api/v1/missions` | `X-VAAYA-Steward-Token`; creates a staging draft in the correct destination/zone |
| `GET /api/v1/steward/missions` | steward token; only that steward's private mission records |
| `POST /api/v1/missions/{mission_id}/submit` | steward token; valid confirmed permission/safety/schedule draft only |
| `GET /api/v1/review/missions` | `X-VAAYA-Reviewer-Token`; pending mission proposal appears |
| `POST /api/v1/review/missions/{mission_id}` | reviewer token; separate identity approves/rejects proposal |
| `POST /api/v1/missions/{mission_id}/start` | steward token; only approved, in-window mission starts |
| `POST /api/v1/missions/{mission_id}/join` | staging participant profile credentials in body; returns one roster membership |
| `GET /api/v1/missions/{mission_id}/roster` | steward token; only organiser can see roster |
| `POST /api/v1/missions/{mission_id}/checkins` | staging participant credentials and approved meeting geofence; arrival/departure recorded |
| `POST /api/v1/missions/{mission_id}/evidence/upload-url` | participant staging evidence; returns private signed upload intent |
| `POST /api/v1/missions/{mission_id}/evidence` | participant; accepts only a matching upload intent and verified file |
| `POST /api/v1/missions/{mission_id}/batches` | steward token; creates a unique test batch after baseline evidence |
| `POST /api/v1/missions/{mission_id}/batch-scans` | participant; records one scan per participant/batch; replay is idempotent/rejected |
| `POST /api/v1/missions/{mission_id}/handover` | steward token; records manifest handover only for a test mission with approved partner field |
| `POST /api/v1/missions/{mission_id}/evidence/submit` | steward token; only evidence-complete mission can be submitted |
| `GET /api/v1/steward/missions/{mission_id}/records` | steward token; private media URLs available only to authorised operator |
| `GET /api/v1/missions/{mission_id}/participant-records` | participant and member credentials; returns only that participant's records |
| `GET /api/v1/review/missions/evidence` | reviewer token; evidence queue includes staging mission |
| `GET /api/v1/review/missions/{mission_id}/evidence` | reviewer token; signed private evidence while mission awaits review |
| `POST /api/v1/review/missions/{mission_id}/evidence` | independent reviewer; approves or requests changes; only approval triggers rewards |
| `GET /api/v1/rewards/me` | participant headers; ledger reflects approved test mission once |
| `POST /api/v1/steward/missions/{mission_id}/rewards/reconcile` | steward token; retry is safe/idempotent and organiser-scoped |
| `GET /api/v1/demo-vouchers/me` | participant headers; issued demo-only voucher records |
| `POST /api/v1/demo-vouchers/{offer_id}/claim` | participant headers; one claim for the eligible destination/offer |
| `GET /api/v1/demo-voucher-partner/vouchers?destination_id={id}` | `X-VAAYA-Demo-Partner-Token`; private partner console only |
| `POST /api/v1/demo-voucher-partner/redeem` | partner token; replay redemption once and confirm idempotent result |
| `POST /api/v1/steward/source-notes` | `X-VAAYA-Source-Curator-Token`; adds a paraphrased test observation for a listed official source |
| `GET /api/v1/review/source-notes` | reviewer token; pending source observation appears |
| `POST /api/v1/review/source-notes/{note_id}` | independent reviewer; review action moves it to the destination source-note response |
| `POST /api/v1/subscriptions` | public destination/corridor alert subscription registration (rate-limited, duplicate-safe) |
| `POST /api/v1/trip-impact/explanation` | only call when Bedrock is intentionally enabled; with default config, verify the frontend's disabled state and make no model request |

For the complete mission order and privacy rules, follow [`mission-operations.md`](mission-operations.md). OpenAPI is the authoritative request/response schema; do not make up payload fields in the test script.

### CORS and upload contract

1. Send an API preflight with `Origin: FRONTEND_ORIGIN`, `Access-Control-Request-Method: GET`, and the expected custom header. Confirm the API returns the exact allowed origin and method.
2. From the protected Amplify browser, create a staging report upload intent. Use the returned signed URL and the exact `Content-Type` and `x-amz-checksum-sha256` headers generated by the app.
3. Confirm the S3 preflight and signed `PUT` succeed from the browser origin. Do not print the presigned URL.
4. Complete the report through the API. Confirm the upload intent cannot be replayed and a mismatched checksum/file type is rejected.
5. A CORS failure in browser devtools is a failed integration check even if the same request succeeds from PowerShell.

### Automated writes are staging-only

The code owner creates a gated E2E script that:

- refuses to write unless a dedicated `VAAYA_SMOKE_WRITE_ENABLED` value is explicitly set;
- checks the target hostname against an explicit staging allowlist and rejects production/unknown hosts;
- creates unique IDs with a `TEST ONLY` prefix in visible test text;
- uses generated synthetic PNG fixtures, not a real contributor's image/video;
- keeps credentials in environment variables or an ephemeral process, never in logs;
- does not delete S3 buckets, DynamoDB tables, or records; it reports created IDs for the AWS owner to review;
- covers the happy path and key negative cases without bypassing auth, permission, checksum, reviewer-separation or handover requirements.

Run read-only smoke before gated writes. Keep the resulting staging stack protected and use a clearly marked test mission; never present synthetic evidence or handover as an actual cleanup.

## Gate 4 — Sync and data-integrity reconciliation

For every test write, compare the returned ID/state, authoritative read endpoint, AWS record/object and visible UI. Allow a short retry for DynamoDB index propagation, then fail and inspect logs if the data remains out of sync.

| Flow | API/UI evidence | AWS persistence evidence | Failure to catch |
|---|---|---|---|
| Catalog/weather | Four destination responses and hub panels agree on IDs, sources, scopes and freshness | No VAAYA DB write expected for catalog; weather provider timestamp appears in response | UI showing forecast for the wrong point or describing it as safety clearance |
| Community report | Upload intent → `PUT` → report completion returns same report ID; pending item appears in reviewer queue; approval makes only that report appear in destination feed | Private object under expected report prefix; report, checksum lock and consumed upload session in configured tables; bucket remains private | Public/unapproved media, duplicate feed item, stale upload replay, missing checksum |
| Manual source observation | Curator submission returns pending ID; reviewer queue sees it; approval appears in destination source notes with original link and review time | Source-note row changes from pending to approved in the configured table | Curator self-review, automated-change wording, stale note called current |
| Mission proposal | Steward draft → submit → independent reviewer approval; approved mission appears on correct destination board | Mission and membership rows share same mission ID and destination/zone | Organiser self-approval, private meeting/safety details in public response |
| Participation/evidence | Join returns member ID; check-ins and evidence appear in participant and reviewer views with same mission/member IDs | Mission records and private objects use the expected mission prefix; raw participant GPS is not retained | UI reports completion before evidence review, private evidence exposed publicly |
| Cleanup handover | Baseline/during/after, required check-ins, registered batch, scan and steward handover all attach to same mission; reviewer sees complete manifest | Evidence, batch, scan and handover records reference the same mission/manifest; no weight-based rewards | QR scan treated as custody, missing batch in handover, fake measured result |
| Reward/dashboard | Independent approval updates wallet once; dashboard aggregate matches approved mission, records and demo voucher redemption | One idempotent ledger entry per participant/mission; monthly cap row and voucher row match response | Duplicate points after retry, points from rejected mission, cash-value claim |
| Trip Impact | Saved itinerary stays in browser; simulated event changes only the impacted stop and offers same-destination alternative | No server persistence expected for saved trip/local simulated event; optional Bedrock call occurs only after explicit Generate | Simulated event presented as official/live or unrelated stop changed |

The AWS owner can inspect table/index records through the console or read-only CLI. Use only test IDs; never copy participant tokens, media contents or presigned URLs into the evidence report.

## Gate 5 — Live UI walkthrough

Use a fresh browser profile after automated checks pass. Keep operator credentials in their intended browser session and do not record token entry or credential storage. The AWS owner remains available for logs, but the demo operator drives the UI.

### Act 1 — Four destinations and current context

1. Open the Amplify root URL. Confirm the deployed commit/build and landing page.
2. Select Gulmarg, Goa, Rann of Kutch and Kaziranga one at a time. Confirm each has its own zones, source-linked place references, source registry, weather state and community/mission sections.
3. For each weather card, show source, representative coordinate/scope, fetched/observed time and fresh/stale/unavailable label. Do not state that weather confirms safety or access.
4. Show each OSM context map and its scope text. Explain that visitor-place pins are withheld pending direct geometry checks; do not open unverified way IDs as confirmed attractions.
5. On Goa, open the transit status. Show the official operator link and expired/static-feed explanation; do not show old route predictions.

### Act 2 — Goa community and mission loop

Only run a real public demonstration when the media is consented and the mission/permission/collector details are authorized. Otherwise keep it in the protected staging stack and call every record `TEST ONLY`.

1. In the Goa community form, select a zone/category, add a concise source-aware description and upload an original consented photo/video. Explicitly choose public-after-review consent. Avoid faces, license plates, personal details and precise personal GPS.
2. Submit. Show the receipt time and `pending review` state. Do not present the pending contribution as verified or public.
3. Open the reviewer queue in a separate reviewer session. Confirm the same report ID, destination, zone and moderation state. If AI is disabled, show disabled/unavailable assistance; do not fabricate a completed model run.
4. Approve the report only after human review. Return to the Goa feed; confirm the approved record and short-lived media appear with the expected trust label.
5. In the steward workspace, create a destination-appropriate Goa mission with actual permission reference, safe public instructions, private safety plan, schedule, private meeting point and authorised partner when handover is required. Do not approve a fictional real-world cleanup.
6. Submit the proposal. In a separate reviewer session, review and approve it. Confirm the steward cannot approve their own mission and private fields are absent from its public board card.
7. In a participant session, create/validate the pseudonymous profile, acknowledge public safety text and join once. Show the roster only in the steward workspace.
8. Start the mission in its approved window. Capture arrival and departure check-ins in the permitted area. Capture baseline, during and after evidence in the app. Explain that geofence/device capture time is a review signal, not proof by itself.
9. For a cleanup mission only: create a unique batch label after baseline capture, scan/enter the label, record authorized handover against the mission partner and include every batch. Use a receipt/weight only when it actually exists. Never claim environmental impact from a QR scan alone.
10. Submit the evidence bundle. In a distinct reviewer session, review the full private record bundle and approve or request changes. Only independent approval can trigger rewards.
11. Open the participant wallet and destination impact dashboard. Confirm the mission/evidence/handovers and rewards match the API/AWS records, and a retry does not duplicate ledger entries.
12. If showing the partner console, label it simulated voucher replay. State visibly that the code is `DEMO — NO CASH VALUE` and has no real merchant benefit.

### Act 3 — Trip Impact and close

1. Open the trip planner and save a short itinerary for one destination.
2. Trigger the built-in source-change scenario. Keep the `DEMO / SIMULATED` label visible. Confirm only the affected stop is marked and the alternative comes from the same destination.
3. If Bedrock remains disabled, show its status as disabled and skip generation. If a separately approved deployment enables it, request an explanation only after the deterministic result exists and check its source list.
4. End on the destination impact dashboard, then return to all four destination cards.

## Evidence and result record

The code owner creates a sanitized run report in an approved location with:

- deployed SHA, Amplify build ID and UTC test window;
- checks passed/failed by gate and API route;
- non-sensitive IDs for the synthetic staging report/mission;
- API status codes and request IDs with credentials, signed URLs and user data removed;
- confirmation of record synchronization for report, source note, mission, evidence, handover, rewards and dashboard;
- browser/viewport notes and screenshots that contain no tokens, personal data or private evidence;
- remaining issues with severity, owner and next action.

Do not record reviewer/steward token entry, participant profile tokens, AWS account IDs, secret ARNs, private S3 URLs, faces, license plates or any contributor media without consent.

## Final acceptance gate

- [ ] Automated frontend build/typecheck, backend tests, OpenAPI contract coverage, template validation and Lambda package checks pass on the deployed SHA.
- [ ] Read-only smoke checks pass for all public endpoints and all four destinations.
- [ ] Every protected endpoint rejects missing/wrong credentials and succeeds for its intended staging role.
- [ ] API CORS and browser-to-S3 upload CORS pass from the exact Amplify origin.
- [ ] Gated staging report and mission workflows complete; state and IDs synchronize across API, S3, DynamoDB, review queues, wallet and dashboard.
- [ ] Live UI walkthrough is repeatable from a fresh browser profile and uses consented/authorized demo inputs.
- [ ] Weather/source/GTFS/OSM labels accurately describe their evidence and limits.
- [ ] No unresolved security, data privacy or cross-role access defect remains for the demo scope; public writes have deployed-validated abuse controls and owner-approved retention/withdrawal policy, or remain restricted to isolated staging.
- [ ] Results are recorded; `PLAN.md` shows code status separately from deployed/accepted status.
