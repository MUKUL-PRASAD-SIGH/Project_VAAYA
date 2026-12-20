# Automated verification

These checks implement section 2 of the code-owner handoff. Local checks do not
prove that AWS permissions, persistence, hosted UI, source freshness or real-world
permission/consent are correct. No script provisions AWS resources.

## Install and run local checks

From the repository root, using macOS/Linux shell syntax:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/validate_source_data.py
```

On Windows, substitute `.venv\Scripts\python.exe` for `.venv/bin/python`.
Dependency installation downloads packages. After installation, the unit tests
and catalog validator run offline without AWS credentials. Local tests replace
the environment with test-only settings and block network connections and AWS
client/resource creation. Do not provide real tokens to local tests.

Frontend evidence-upload regression check: run `cd frontend && npm test && npm run build`
with the Node engine required by `frontend/package.json`. It checks both a
configured cross-origin API and the development-relative API path without any
network calls. Use `python scripts/check_release_artifact.py dist/vaaya-api.zip`
after packaging to inspect Linux native architecture, required public CA bundles,
excluded private/environment files and the artifact digest. This does not execute
the Linux runtime or constitute a comprehensive secret scan.

Expected results: unittest exits 0 with all tests passing; the data validator
exits 0 with four destinations, 40 places, 39 unmatched references and one place
with two unverified OSM candidates. A nonzero exit is a failed gate. You can set
an explicit historical validation date with `--as-of 2026-12-19`; the default
is the local date. The validator checks declared dates and referential integrity,
not whether an external source is currently correct or accessible.

### Coverage and contract maintenance

- `tests/api_contract.json` records every OpenAPI method/path, parameter schema
  and required flag, request body, response schema, and component schema. Tests
  compare it to generated OpenAPI and independently reconcile the endpoint
  inventory in the integration runbook. The framework's `/openapi.json` route
  is exercised separately because it is not listed inside its own `paths`.
- Model/schema and runtime checks cover destination/zone scope, required query
  fields, absent/invalid headers on every protected GET/POST route, public mission
  privacy, checksums, MIME/size limits, uploaded S3 metadata and file signatures,
  consent, replay rejection and rejection reasons.
- Mocked unit tests cover fresh/stale/unavailable weather, shared weather cache
  fallback and TTL writes, mission submission and start rules, atomic prior-state
  checks, organiser/reviewer separation, evidence stages, per-member check-ins,
  complete cleanup handover, reward caps, idempotency (including a concurrent
  winner) and destination-impact counter seeding/increments, per-source
  rate-limit matching/allowed/exceeded/429/503 fail-closed behavior, and
  simulated-only Trip Impact. Template tests also assert S3 lifecycle retention
  rules, rate-limit/weather-cache tables and least-privilege IAM splits.
- Optional AI tests prove disabled/unconsented flows do not construct a model
  client, opted-in reports can still complete with assistance disabled, and
  enabled mocked suggestions are private to the reviewer view. A mocked Bedrock
  check inspects the simulated curated context. These are not real-model quality,
  moderation-accuracy, IAM or regional-availability tests.
- Tool tests exercise the read-only smoke against the local API with mocked
  storage/provider boundaries, both staging workflow drivers with synthetic
  responses, bad-host/write gates, unsafe upload URLs/headers, bounded read
  retries, PNG fixture structure and log redaction. They are not deployed tests.

Review any API contract change and its consumers before changing the snapshot.
Do not regenerate the snapshot merely to make a failing test pass. FastAPI and
Pydantic dependency changes can also change generated schemas. The snapshot is
plain JSON and can be reviewed without executing it.

The source validator never updates the catalogs or promotes a candidate. A new
verified geography state requires human evidence and a reviewed validator change.
Expired/unavailable transit must expose zero loaded routes and no realtime feed.

## Read-only deployed smoke

Only use the exact API URL and frontend origin supplied by the AWS owner:

```sh
.venv/bin/python scripts/smoke_api.py \
  --base-url "$VAAYA_STAGING_API_URL" \
  --origin "$VAAYA_STAGING_FRONTEND_ORIGIN"
```

Both arguments must use HTTPS. The API base may contain its deployed stage path;
the origin must be scheme + host only, with no trailing slash. Neither argument
may contain credentials, query strings or fragments. No auth tokens are needed.

The script uses only GET and one OPTIONS preflight, validates the reviewed API
contract and response schemas, and checks all four destinations, zones, places,
sources, weather, source notes, impact, templates, mission lists, approved reports,
demo voucher catalogs and Goa's expired transit state. Public mission detail is
checked if a list contains a mission; on an empty staging environment that detail
check is skipped, not counted as a positive deployed workflow check. It verifies
exact CORS origin, weather scope/timestamps, private-field exclusion and demo
labels. Weather status `stale`/`unavailable` is acceptable; malformed responses,
missing-table 503s, redirects and CORS/schema mismatches fail.

The default expects Bedrock status `enabled=false`. Only after a separately
approved AI deployment, use `--expect-ai-enabled` to check `enabled=true`. This
flag still does not invoke Bedrock or Rekognition. Real enabled AI testing needs
separate human approval, an opt-in staging contribution and reviewer-only review;
never infer that a model label proves safety or decides moderation.

Requests log method, route template, status, elapsed time and pass/fail; private
headers, query values, response bodies and media URLs are not printed. Exit 0
means the selected read-only checks passed; exit 1 means stop and inspect
sanitized operator logs. GETs may invoke the weather provider and incur normal
API/storage read charges; “read-only” does not mean cost-free.

## Explicitly gated synthetic staging writes

**Do not run this on production, shared contributor data, or an unknown target.**
The AWS owner must first approve a dedicated isolated staging API and S3 bucket,
confirm that no real records are mixed in, and be present for the run. Branch
password protection and CORS do not protect the public API. The script's
allowlist is an operator-approved configuration, not proof that an AWS account
or API is isolated. Production API IDs cannot be inferred from their hostnames;
the owner must identify them and keep them out of the allowlist.

The deployed API additionally defaults to read-only. The owner must enable the
server-side window in [STAGING_SECURITY.md](STAGING_SECURITY.md) with the exact
API ID, operator egress IPs and fresh approval time before this workflow can run.
Script flags cannot bypass that gate. If the script or browser uses an unapproved
network, expect 403; expired/disabled/malformed server approval returns 503.
Requests are paced at no more than approximately four per second to stay below
the configured shared Gateway throttle; other concurrent traffic can still cause
a readiness failure, and ambiguous writes are not replayed automatically.

1. Copy `docs/staging-verification.example.json` to the ignored root file
   `staging-verification.local.json`.
2. Replace the API URL/origin, add the exact staging API hostname to
   `allowed_api_hosts` and the exact private staging S3 virtual-host hostname to
   `allowed_media_hosts`. Include all known production API hostnames in
   `production_api_hosts`; never add them to the allowlist. Custom API domains,
   HTTP, custom ports, redirects and unknown media hosts are not supported.
3. Supply a nonsecret HTTPS `test_permission_reference` documenting approval of
   this synthetic staging scenario. Do not invent real-world activity permission.
   No reference URL is fetched by the script.
4. Choose `goa-community-observation` (no handover), or
   `goa-public-space-cleanup` with a `TEST ONLY` synthetic partner label. The
   cleanup scenario tests a fictional handover with no weight or real receipt.
5. The human operator supplies distinct `VAAYA_REVIEWER_TOKEN` and
   `VAAYA_STEWARD_TOKEN` through a local secret injection process. Do not paste
   them into chat, command arguments, committed files, shell history or logs.
   The script does not print these values or retain profile credentials.

After those steps, with operator credentials already available in the process:

```sh
export VAAYA_SMOKE_WRITE_ENABLED=true
.venv/bin/python scripts/staging_workflow.py \
  --config staging-verification.local.json \
  --base-url "$VAAYA_STAGING_API_URL" \
  --enable-writes
unset VAAYA_SMOKE_WRITE_ENABLED
```

PowerShell equivalent for the gate is `$env:VAAYA_SMOKE_WRITE_ENABLED = "true"`;
remove it afterward with `Remove-Item Env:VAAYA_SMOKE_WRITE_ENABLED`. The flag
and exact environment value `true` are both required. Without them the script
exits before network use. API URL must exactly match the reviewed config, its
host must be allowlisted, and the environment must be `isolated-staging`.

### Workflow and expected outcomes

- Runs the complete read-only smoke first, then verifies missing/invalid operator
  tokens produce 403 (a configuration 503 fails, rather than counting as auth
  rejection). Positive reviewer/steward reads must succeed before writes begin.
- Creates one uniquely labelled `TEST ONLY` report using a generated one-pixel
  PNG, private incoming S3 PUT, completion, reviewer approval and feed read-back.
  Invalid checksum gives 422; replaying completion gives 409.
- Creates one pseudonymous profile and a scheduled synthetic mission, submits it,
  approves it with the separate reviewer, joins and checks idempotent join replay.
  A steward token cannot approve the proposal (403); missing safety consent gives
  422. Waits up to approximately 60 seconds for the real approved schedule.
- Uses synthetic `(0, 0)` coordinates, never a person's GPS. Starts the mission,
  records arrival/departure and five unique generated PNGs (two baseline, one
  during, two after). Incomplete evidence submission gives 409. For cleanup, also
  creates one test batch, checks scan replay, confirms missing handover blocks
  review, and records the complete synthetic manifest.
- Submits evidence for independent approval, waits for one wallet ledger entry,
  reconciles rewards and checks that its ID/points/XP do not change or duplicate.
  Does not claim that synthetic evidence proves presence or real impact.
- Successes use the API's documented 200/201 statuses. Read-after-write/index
  checks retry at most eight times, two seconds apart. Writes are never retried
  automatically after a transport failure or ambiguous outcome.

No model inference is requested: report AI consent is false, the reviewer queue
must show `not_requested`, and Bedrock must be disabled. Disabled opted-in AI
behavior is verified in offline tests, not by risking an accidentally enabled
paid inference on the deployed API.

The script logs only validated synthetic UUIDs, run labels, route templates and
status information. Signed PUT URLs and profile tokens are kept in process only.
It performs no cleanup DELETEs. It leaves a report, participant, mission, evidence,
upload records, optional batch/handover and rewards in staging; repeated invocations
create additional records. Review the printed IDs with the AWS owner. If it fails,
stop and reconcile those IDs and sanitized logs before choosing to rerun. A
timeout does not prove that a preceding write failed. The AWS owner's retention
and teardown procedure remains separate; this script never deletes user records,
tables or buckets.

## Recorded local result — 2026-12-19

The original section-2 run passed 49 local tests on Python 3.14.7; subsequent
staging/security, packaging and data checks are recorded in `CODE_RELEASE_HANDOFF.md`.
The contract snapshot covers 53 method/path operations and 53 component schemas.
These additions have not been run against deployed AWS or Lambda Python 3.12.
The earlier baseline artifact hash is superseded. The verification additions are
merged on `main` (`e73e0d2`). On the current Windows runner, the full unittest
suite cannot complete because `OfflineTest` deliberately rejects every socket
connect, including the local socket pair Starlette's TestClient uses; this is a
test-harness/platform limitation, not a deployed AWS result. Use
`CODE_RELEASE_HANDOFF.md` and `AWS_READINESS_CHECK.md` and recheck the final
reviewed revision at handoff.
