# VAAYA pending work sequence — 2026-12-19

This is the execution order after the repository-local readiness pass. Items are
split between work that can be completed in the repository and work that needs
an AWS owner, a human reviewer, an external source or consented material.

## Completed in this pass

- Re-ran the frontend regression test and production build.
- Re-ran source/catalog validation and Python compilation.
- Rebuilt the Linux Python 3.12 x86_64 Lambda ZIP after approved PyPI access.
- Re-ran the release-artifact integrity check and recorded its current digest.
- Reconciled deployment documentation so the canonical path is the AWS owner
  runbook, `infra/aws/api.yaml` and the root `amplify.yml`.
- Confirmed the repository is clean and `main` is synchronized with GitHub.

## Ordered remaining sequence

### 1. AWS account and staging setup — manual AWS owner

Authenticate to the approved account and region, record the account/region
privately, pull the exact reviewed `main` SHA, create or confirm the community
stack, and keep Amplify protected. Deploy the API template with
`WriteAccessMode=disabled`, exact CORS, operator secret ARN, the community
stack output values (including `RateLimitsTableName` and
`WeatherCacheTableName`) and, if status routes are in scope, the ingestion
stack outputs. Do not enable Bedrock, Rekognition, public writes or optional
logs in the first deployment.

### 2. Hosted smoke and infrastructure reconciliation — code owner + AWS owner

Run `/health`, `/openapi.json`, all four destination reads, source/weather
reads, and direct Amplify refresh/asset checks. Inspect CloudWatch for import,
environment, IAM, DynamoDB, S3-signature and CORS errors. Rebuild the package
if the checked-out SHA changes.

### 3. Human OSM review — human data reviewer

Review all 40 rows in `docs/OSM_REVIEW_WORKSHEET.csv` against object geometry and
extent. Mark only directly verified IDs; leave unresolved rows unpinned. Do not
turn the two Gulmarg candidate ways into confirmed attractions without evidence.

### 4. Source and transit decisions — project owner / source steward

Confirm official-page access terms before enabling monitoring. Obtain a current
Kadamba GTFS archive, validate its published service period and stop times, and
import only a fresh feed. Until then, keep the expired/static status visible and
withhold route predictions.

### 5. Consented demo preparation — human demo operator

Collect original media with written consent, configure authorized steward,
reviewer and collector identities, document mission permission and safety
details, and create one repeatable Goa mission. Never seed fictional people,
permissions, handovers, measurements or impact.

### 6. Staging write workflow — code owner, explicitly approved

Run the gated synthetic workflow only in isolated staging with the exact API ID,
approved source IPs and an unexpired 24-hour approval. Reconcile report/upload,
review, mission, evidence, handover, rewards and dashboard records across API,
S3, DynamoDB and UI. Do not run it against production.

### 7. Security and policy gate — project owner + code owner

Validate the implemented controls in deployed staging: per-source fixed-window
rate limiting on anonymous write routes (including 429 and fail-closed 503
behavior), S3 lifecycle rules for incoming uploads, rejected/promoted report
media, mission evidence and raw evidence, and the dedicated TTL weather cache.
The owner must still approve retention periods, deletion/legal-hold and
consent-withdrawal behavior, stale metadata handling, rate/cost limits and
contributor notices. Keep public writes disabled until these controls are
accepted in staging and the owner approves public policy.

### 8. Four-destination acceptance — code owner

Validate all four hosted hubs, weather/source labels, OSM scope disclosure,
community/mission sections, destination switching, privacy, role headers,
failure states and exact CORS from a clean browser session.

### 9. Demo recording and release decision — human demo operator

Record the three-minute walkthrough only after the Goa flow is repeatable and
all records reconcile. Include all four destinations, then the Goa journey.
Keep simulated Trip Impact and demo vouchers visibly labelled. Publish only
after the owner signs off the launch blockers in `PLAN.md`.

## Not an AWS blocker

The Python test suite passes locally on the review branch on this Windows
workstation, alongside the frontend tests/build, source-data validation and
compilation checks. That is local mocked evidence only; it is not proof that
the deployed application or AWS resources behave the same way.
