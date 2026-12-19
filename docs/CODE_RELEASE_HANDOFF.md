# Code-owner release preparation — 2026-12-19

## Revision and release state

Base commit: `b9fb89964e3679712380b1a9b7b6630ff318b75f`.
Branch: `codex/code-owner-readiness`. Source fixes are committed as
`aa75d6bb72242751ffc5fb29c3b34a6d8cfdaac6`; verification is committed as
`5fa5ab2ae2506bda7f6ecc3a7b02bf0e58f47820`. Documentation is committed after
those changes; use `git rev-parse HEAD` for the final local branch head. The branch
has not been pushed. Do not deploy the base SHA expecting these fixes to exist
there. After authorizing the push, supply the actual pushed branch head to the
AWS owner rather than an uncommitted tree.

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
| `python scripts/package_lambda.py` | PASS; native wheels selected for Linux Python 3.12 x86_64 |
| `python scripts/check_release_artifact.py dist/vaaya-api.zip` | PASS; fingerprint below |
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
| SHA-256 | `edbdaa0f92ee3f5deccc3ecbda0fe5e563ef3ed75516b22d390291dca8a34d6c` |
| ZIP bytes | 35,737,264 |
| Uncompressed bytes | 82,670,870 |
| Entries | 5,809 |
| Native Linux x86_64 shared modules | 13 |
| Handler | `handler.handler` |
| Runtime / architecture | `python3.12` / `x86_64` |
| Timeout / memory | 28 seconds / 1024 MB |

This artifact was built before committing and checked against the branch's
tracked application/data files after the source commit. No pushed release SHA
exists yet. Recheck against the final handoff revision and record the delivered
archive's actual hash. Rebuild after any runtime/data changes. ZIP timestamps and unpinned
transitive dependency resolutions can change future hashes; do not assume a
rebuild has this same digest.

## AWS owner configuration checklist

For the initial API deployment, use the community outputs as documented in
`AWS_OWNER_RUNBOOK.md`: `ApiAccessPolicyArn`, `MediaBucketName`,
`ReportsTableName`, `UploadSessionsTableName`, `SourceNotesTableName`,
`MissionsTableName`, `MissionMembersTableName`, `MissionRecordsTableName`,
`ParticipantProfilesTableName`, `RewardLedgerTableName`,
`RewardMonthlyCapsTableName`, and `DemoVoucherRecordsTableName`.

- Set API `AllowedOrigins` and community `AllowedFrontendOrigin` to the exact
  Amplify browser origin: scheme + host, no trailing slash/path.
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

1. **Remote Git handoff:** source, verification and documentation are separated
   into local commits on `codex/code-owner-readiness`. Authorize/push that branch,
   supply the final pushed SHA and deliver its checked archive fingerprint. No
   push was performed as part of the branch-and-commit request.
2. **Human data review:** finish geometry/extent review in the OSM worksheet and
   confirm source terms, real mission permission, consent and collector identity.
3. **Transit:** a valid in-date operator archive is still missing. The retrieved
   archive is expired and also fails the strict stop-time validator; no import.
4. **Public policy:** choose and implement completed-media/record retention and
   robust public abuse controls before adding any public-write mode. None of the
   new controls silently deletes completed media.
5. **Manual AWS:** approved account/IAM/Secrets Manager/CloudFormation/Amplify work,
   followed by read-only deployed smoke and gated synthetic staging tests with
   the AWS owner. Do not share credentials to unblock these checks.
6. **Acceptance/demo:** hosted four-destination and Goa end-to-end browser/API/AWS
   reconciliation, consented demo content and recording. Deployment stays marked
   not live until those checks actually pass.

See `DATA_REVIEW_REPORT.md`, `VERIFICATION.md`, `STAGING_SECURITY.md` and the
integration runbook for evidence, exact commands and operator responsibilities.
