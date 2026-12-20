# Code-owner release preparation — 2026-12-19

## Revision and release state

Base commit: `b9fb89964e3679712380b1a9b7b6630ff318b75f`.
The readiness work is merged and pushed to `main` (current checked-out merge:
`e73e0d2`; always confirm with `git rev-parse HEAD`). Source fixes were
`aa75d6bb72242751ffc5fb29c3b34a6d8cfdaac6`; verification is committed as
`5fa5ab2ae2506bda7f6ecc3a7b02bf0e58f47820`. Documentation is committed after
those changes. Do not deploy the base SHA expecting these fixes to exist there;
the AWS owner must deploy the reviewed `main` SHA and rebuild the artifact from
that exact revision.

No AWS resources were provisioned, account credentials read, operator secret
values requested, deployed API writes performed, or participant media collected.
The current release posture is **read-only by default; isolated synthetic staging
writes only after explicit approval**. It is not a public-submission release.

## Repository deliverables

- Full API contract snapshot (53 operations / 53 component schemas), offline
  behavior/authorization/tool checks and documented read-only/staging scripts.
- Catalog/reference validation, four local live weather-source responses, strict
  GTFS checks and the 40-place human OSM worksheet. Human geometry review remains
  pending; all original candidate/unmatched geography states are unchanged.
- Fail-closed deployed write gate using an exact approved API ID, Gateway source
  IP allowlist and automatic 24-hour approval expiry. No public-write mode.
- Optional new stack-owned CloudWatch group with reviewed retention, without
  adopting or deleting the existing group. Off by default.
- Cross-origin frontend evidence completion URL fix with a regression test.
- Reproduced/fixed GTFS future-service validation and invalid DynamoDB IAM
  action/condition-check permissions.
- Packaging excludes caches/private environment/key files while preserving the
  public botocore/certifi CA bundles needed for HTTPS. The older baseline hash
  is superseded. The artifact checker verifies native Linux x86_64 headers and
  wheel tags, required files, size and digest; it is not a comprehensive secret scan.

## Recorded local validation

| Check | Result |
|---|---|
| `.venv/bin/python -m unittest discover -s tests` | 68 tests PASS on Python 3.14.7 |
| `/tmp/vaaya-venv312/bin/python -m unittest discover -s tests` | Same 68 tests PASS on Python 3.12.13, macOS ARM64 |
| Python 3.12 FastAPI and Lambda handler imports | PASS |
| `npm --prefix frontend test` | 1 frontend regression test PASS (Node 24.15.0) |
| `npm --prefix frontend run build` | TypeScript/production build PASS; existing large-bundle warning |
| `python scripts/validate_source_data.py` | PASS: four destinations, 40 places; candidates remain unverified |
| `python -m compileall -q backend/app backend/handler.py scripts tests` | PASS |
| `python -m pip check` in the existing local venv | PASS |
| `sam validate --lint --region ap-south-1 --template-file infra/aws/api.yaml` | PASS (SAM CLI 1.166.2) |
| `cfn-lint infra/aws/community-reports.yaml` | PASS (cfn-lint 1.57.0), no warnings |
| `python scripts/package_lambda.py` | PASS on 2026-12-19 after approved PyPI access; native wheels selected for Linux Python 3.12 x86_64 |
| `python scripts/check_release_artifact.py dist/vaaya-api.zip` | PASS; current fingerprint is recorded below |
| `git diff --check` | PASS |

`python` in the commands above means the relevant virtual-environment interpreter.
The Python 3.12 venv/runtime was installed in temporary directories for this
check; recreate it if the OS removes those paths. Frontend commands used the
installed Node 24.15.0 via PATH. The Python 3.12 Mangum adapter emitted a
nonblocking event-loop deprecation warning during its simulated invocation test.

**Runtime limit:** the 3.12 execution was on macOS ARM64, not Linux Lambda.
Thirteen packaged shared modules were inspected as Linux x86_64, but the ZIP has
not been executed in a Linux Lambda container or on AWS. Packaging and local
tests are not deployed acceptance. No Docker runtime was available in PATH.

## Current local artifact

| Field | Value |
|---|---|
| Path | `dist/vaaya-api.zip` (ignored; not pushed in Git) |
| SHA-256 | `5e3f1d4a4a50247846f4f333590bb04e8761cfbd00683013bc6c650926dff716` |
| ZIP bytes | 32,018,316 |
| Uncompressed bytes | 67,814,977 |
| Entries | 5,776 |
| Native Linux x86_64 shared modules | 12 |
| Handler | `handler.handler` |
| Runtime / architecture | `python3.12` / `x86_64` |
| Timeout / memory | 28 seconds / 1024 MB |

This artifact was built from the checked-out `main` tree after the readiness
merge. Rebuild after any runtime/data changes or checkout change. ZIP timestamps and unpinned
transitive dependency resolutions can change future hashes; do not assume a
rebuild has this same digest.

## AWS owner configuration checklist

For the initial API deployment, use the community outputs as documented in
`AWS_OWNER_RUNBOOK.md`: `ApiAccessPolicyArn`, `MediaBucketName`,
`ReportsTableName`, `UploadSessionsTableName`, `SourceNotesTableName`,
`MissionsTableName`, `MissionMembersTableName`, `MissionRecordsTableName`,
`ParticipantProfilesTableName`, `RewardLedgerTableName`,
`RewardMonthlyCapsTableName`, `DemoVoucherRecordsTableName`,
`RateLimitsTableName` and `WeatherCacheTableName`.

- Set API `AllowedOrigins` and community `AllowedFrontendOrigin` to the exact
  Amplify browser origin: scheme + host, no trailing slash/path.
- Pass `RateLimitsTableName` and `WeatherCacheTableName` from the community
  outputs. Deployed anonymous write routes fail closed if the rate limiter is
  required and its table is missing. For status routes, deploy
  `infra/aws/ingestion-pipeline.yaml` and pass its bucket/table outputs plus
  `StatusApiAccessPolicyArn` to the API; keep `IngestionAccessPolicyArn` on the
  conditional worker Lambdas only, not the public API role.
- Pass only the operator secret ARN (`OperatorSecretsArn`), never the four token
  values. Retain separate reviewer, steward, curator and demo-partner tokens and
  distinct reviewer/steward/curator identities.
- Keep both AI flags false. Optional AI policies remain conditionally unattached.
- Leave `WriteAccessMode=disabled` for initial health/read-only checks. Only after
  an isolated staging approval, add `ExpectedHttpApiId`, `StagingWriteSourceIps`,
  `StagingWriteApprovedAt` and `WriteAccessMode=isolated-staging`. Details and
  failure semantics are in `STAGING_SECURITY.md` and AWS runbook section E.1.
- Leave `ManageNewLogGroup=false` unless separately approved. Enabling it or
  reducing `NewLogRetentionDays` can expire logs; review every change set. Read
  `ApiLogGroupName` from outputs for the actual destination.
- Rebuild Amplify with `VITE_API_BASE_URL=ApiBaseUrl` and
  `AMPLIFY_MONOREPO_APP_ROOT=frontend`, keeping branch access control on during
  testing. Exact-origin S3/API CORS and browser reload/asset fallback still need
  hosted verification.

## Gates not completed by this preparation

1. **Remote Git handoff:** source, verification and documentation are merged on
   `main` at `e73e0d2`. The AWS owner must deploy that reviewed SHA (or a later
   reviewed SHA) and deliver the checked archive fingerprint.
2. **Human data review:** finish geometry/extent review in the OSM worksheet and
   confirm source terms, real mission permission, consent and collector identity.
3. **Transit:** a valid in-date operator archive is still missing. The retrieved
   archive is expired and also fails the strict stop-time validator; no import.
4. **Public policy:** validate the repository's per-source rate limiting and S3
   lifecycle retention rules in deployed staging, and choose/approve remaining
   record-retention, deletion/legal-hold and consent-withdrawal policy plus robust
   public abuse controls before adding any public-write mode. None of the new
   controls silently deletes completed media or DynamoDB metadata.
5. **Manual AWS:** approved account/IAM/Secrets Manager/CloudFormation/Amplify work,
   followed by read-only deployed smoke and gated synthetic staging tests with
   the AWS owner. Do not share credentials to unblock these checks.
6. **Acceptance/demo:** hosted four-destination and Goa end-to-end browser/API/AWS
   reconciliation, consented demo content and recording. Deployment stays marked
   not live until those checks actually pass.

See `DATA_REVIEW_REPORT.md`, `VERIFICATION.md`, `STAGING_SECURITY.md` and the
integration runbook for evidence, exact commands and operator responsibilities.
