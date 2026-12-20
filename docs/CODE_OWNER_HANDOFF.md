# Code owner handoff — VAAYA

- **Owner:** Person 1 — code owner / coding agent
- **Source plan:** [`PLAN.md`](../PLAN.md)
- **Partner runbook:** [`AWS_OWNER_RUNBOOK.md`](AWS_OWNER_RUNBOOK.md)
- **Integration and demo runbook:** [`INTEGRATION_AND_DEMO_RUNBOOK.md`](INTEGRATION_AND_DEMO_RUNBOOK.md)

## Mission

Finish the repository-side work needed for a repeatable deployed demo. The code owner owns application code, deployment templates, automated checks and technical documentation. The AWS owner performs account, console, IAM, secret and resource operations by hand. Coordinate through commit SHAs, endpoint URLs and sanitized logs.

The implementation is already substantial. Freeze feature scope while completing the deployment and verification path. Do not add new product features unless a test or live integration reveals a concrete blocker.

## Starting state

- Start from the latest pushed `main`; check `git status` before changing files.
- Read [`PLAN.md`](../PLAN.md), [`deployment.md`](deployment.md), [`community-reports.md`](community-reports.md), [`mission-operations.md`](mission-operations.md), [`privacy-safety.md`](privacy-safety.md), and [`source-policy.md`](source-policy.md).
- The app contains four destination packs, zones and 40 source-linked visitor place references. Thirty-nine references have no OSM object match; two Gulmarg Gondola way IDs remain unverified candidates. The UI must not turn candidates into pins.
- The checked Goa GTFS feed is expired. Do not create current route predictions from it.
- Community, mission and reward persistence requires the AWS stacks; no consented demo posts, mission evidence or media are seeded.
- Bedrock and Rekognition are opt-in and disabled by default. Automated official-page polling is off; use the steward-reviewed manual observation feature.

## Work plan

### 1. Establish a clean technical baseline

1. Record the starting commit and verify the working tree is clean.
2. Install frontend dependencies from `frontend/package-lock.json` and run the frontend production build/typecheck.
3. Install backend dependencies in a disposable virtual environment and check Python imports/compilation for `backend/app` and `backend/handler.py`.
4. Build `dist/vaaya-api.zip` with `python scripts/package_lambda.py`. Confirm the artifact contains `handler.py`, `app/`, `data/`, and Linux-compatible Python 3.12 x86_64 wheels; confirm it excludes credentials, `.env` files, caches and unrelated repo content.
5. Run `sam validate --lint --template-file infra/aws/api.yaml` and validate `infra/aws/community-reports.yaml` with the available CloudFormation/SAM tooling. Fix template issues before the AWS owner deploys.
6. Record each command, tool version, result and any environment limitation in the handoff report. Do not call a source build a deployed acceptance pass.

### 2. Build automated verification

Create a small, repeatable verification layer in the repository. Keep these checks separate:

1. **Local contract checks:** use FastAPI's generated OpenAPI document to assert every expected path and method in the integration runbook exists. Validate response schemas and required parameters/headers. Keep catalog checks independent of AWS.
2. **Local behavior checks:** cover destination/zone validation, stale/unavailable weather states, report checksum and media rules, mission state transitions, reviewer/organiser separation, cleanup handover requirements, idempotent rewards and simulated Trip Impact labeling. Mock AWS clients at unit-test boundaries; do not contact a real account during local tests.
3. **Read-only deployed smoke:** add a script such as `scripts/smoke_api.py` that accepts a base URL, checks `/health`, `/openapi.json`, all four destinations and public read endpoints, and verifies CORS from the configured Amplify origin. It must not write records or print credentials.
4. **Gated deployed workflow check:** add an opt-in script or test command for the report and mission write paths. Require an explicit staging target and an explicit write-enable flag; use unique `TEST ONLY` run IDs and synthetic fixture media. Refuse unknown hosts and production targets by default. Do not delete tables, buckets or user records as cleanup.
5. **Optional AI checks:** when disabled, verify the status endpoint reports disabled and the flow completes without invoking a model. When separately enabled in an approved staging account, test the opt-in and reviewer-only visibility. Never assert that AI labels prove safety or determine moderation.
6. **Source-data checks:** add validation for destination IDs, zone IDs, referenced source IDs, OSM object-ID syntax, geography status and freshness fields. The validator may report unmatched entries; it must not auto-promote a name search or candidate ID to a verified match.

Document exact invocation commands, environment variables, expected statuses and whether each check is read-only or writes data. Keep credentials out of command history where possible and never print request headers in logs.

### 3. Verify destination data without inventing facts

1. Check all four destination/zone/place/source API payloads against the checked-in catalogs.
2. Check representative coordinate source, scope note and attribution for each weather point.
3. Prepare an OSM review worksheet for all 40 places: VAAYA ID/name, candidate OSM type/ID, direct OSM object URL, geometry/extent reviewed, evidence/source, review date and reviewer. Mark “unmatched” when a unique geometry cannot be confirmed.
4. Have a human review the candidate-to-place relationship before changing `osm_feature_id`, `osm_feature_ids` or `geography_status` to a verified state. Keep context maps unpinned while that review is incomplete.
5. Check the Goa GTFS status page and validator behavior. Import only an operator-published feed whose service dates pass the existing validator; otherwise retain the explicit expired/unavailable display and operator link.
6. Preserve source limitations: tourism links establish reference names, not live safety/access/availability. Do not build polling against pages until a human confirms access terms and rate limits.

### 4. Close code issues exposed by deployment checks

- Fix only reproducible issues found by local checks or sanitized AWS/Amplify logs.
- Keep API CORS origins aligned with the browser origin and S3 PUT CORS rules.
- Keep secrets in Secrets Manager or local ignored environment files. Do not add real tokens, AWS keys, consented media, private bucket URLs or participant credentials to Git.
- Keep sensitive media private and signed URLs short lived. Never print signed URLs in test logs.
- Keep accountless public-submission limits, lifecycle-retention limits (S3 object expiry is asynchronous; DynamoDB report/mission/reward metadata is retained and no contributor withdrawal/deletion workflow exists) and anonymous-profile limitations visible in deployment/security documentation.
- Before any public demo, validate the repository's abuse controls for unauthenticated write routes in deployed staging: fixed-window per-source rate limiting on report upload/completion, profile creation, mission join/check-in/evidence/batch-scan, subscription registration and Bedrock explanation. CORS, an Amplify branch password and the shared API throttle are not authentication. Confirm the trusted API Gateway client-IP source is used and caller-supplied forwarding headers are ignored, and that missing-table/Boto failures fail closed (503) and exceeded limits return 429. If the controls cannot be validated or broader public traffic requires account/session identity, keep writes on an isolated short-lived staging environment and do not advertise the API as public-ready.
- Review the implemented S3 retention/deletion lifecycle (incoming uploads 1 day; rejected tagged report media default 7 days; promoted report media default 180 days; mission evidence default 365 days; raw evidence default 90 days) with the project owner before public submissions. The owner must still approve retention periods, legal holds, deletion/withdrawal responsibilities, stale media references and contributor notices; keep public writes restricted until then.
- Add bounded CloudWatch log retention only if the template can manage it without replacing or deleting an existing log group; flag any destructive change for AWS-owner review first.
- Keep optional Bedrock/Rekognition IAM policies unattached when their feature flags are false.

### 5. Commit and hand off

1. Use a feature branch or a clearly scoped commit series. Commit source changes separately from documentation and test harness work, using conventional labels such as `test(api): add deployment smoke checks`.
2. Run the automated checks in the integration runbook and attach a sanitized result summary.
3. Push the code branch and give the AWS owner the commit SHA to deploy. Do not ask the AWS owner to deploy an uncommitted working tree.
4. Provide the AWS owner with package path, artifact SHA-256, expected Lambda handler/runtime, required parameter names and exact API-origin requirements. Do not include secret values.
5. After deployment, run read-only smoke checks first. Run write checks only on the approved staging stack with the AWS owner present.
6. Update [`PLAN.md`](../PLAN.md) with evidence-backed results. Mark “deployed” only after a hosted browser and API acceptance pass.

## AI agent responsibilities and limits

The coding agent can inspect and edit the repo, run approved local builds/tests, author test scripts, validate schemas and prepare OSM/GTFS review candidates. The agent can analyze sanitized stack events and logs supplied by the AWS owner.

The agent does not need AWS credentials, reviewer/steward/partner token values, original contributor media, personal data, or unrestricted AWS console access. A human must confirm real-world permission, contributor consent, collector identity, source terms and whether an OSM geometry is the intended visitor place. A human must perform the manual AWS account and secret-management steps.

## Code owner exit criteria

Current local evidence is in [`CODE_RELEASE_HANDOFF.md`](CODE_RELEASE_HANDOFF.md).
Checked items below indicate repository preparation only, not hosted acceptance;
the final pushed SHA and remaining human/AWS gates are still outstanding.

- [ ] Frontend production build and backend import/compile checks pass on the recorded commit.
- [x] Both CloudFormation/SAM templates validate.
- [ ] Lambda archive is packaged for the declared runtime and contains no secrets or unrelated repo material.
- [x] Automated contract coverage accounts for every current API path/method.
- [x] Read-only deployed smoke script and gated staging write-flow check are documented.
- [ ] Public-write abuse controls and completed-media retention are validated in deployed staging and owner-approved for public traffic; until then public writes remain restricted to isolated staging.
- [ ] All four catalog responses, source links and weather response states have been checked.
- [x] OSM candidate worksheet clearly separates verified, candidate and unmatched places (zero verified; human review pending).
- [ ] Sanitized result summary and exact code SHA are handed to the AWS owner.
