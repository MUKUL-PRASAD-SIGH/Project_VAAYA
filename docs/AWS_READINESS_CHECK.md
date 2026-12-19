# AWS readiness check — 2026-12-19

This is a non-destructive, repository-local readiness report for `main` at
`e73e0d2`. No CloudFormation stacks, Lambda functions, Amplify apps, secrets,
or production/staging writes were accessed or provisioned.

## Checks completed

| Check | Result |
|---|---|
| Git state | Clean; `main` matches `origin/main` at `e73e0d2` |
| Frontend regression | PASS: `npm --prefix frontend test` (1 test) |
| Frontend production build | PASS: TypeScript + Vite build; existing large-bundle warning remains |
| Source/catalog validation | PASS: 4 destinations, 40 places; 39 OSM references pending and 1 candidate link needing direct map review |
| Python compilation | PASS: backend, scripts and tests compile under Python 3.10 |
| Lambda package | PASS: Linux `python3.12-x86_64` wheels packaged after approved PyPI access |
| Artifact inspection | PASS: 5,776 entries, 12 Linux x86_64 native modules, 32,018,316 ZIP bytes; SHA-256 `5e3f1d4a4a50247846f4f333590bb04e8761cfbd00683013bc6c650926dff716` |
| AWS CLI/SAM/cfn-lint | NOT AVAILABLE on this workstation; run the commands in the AWS owner runbook in an AWS-enabled release environment |
| Full Python unittest suite | NOT REPRODUCED here: the intentional socket-deny fixture blocks Starlette TestClient's local socket pair on Windows before assertions. The supported-environment result remains recorded as 68 passing tests in the release handoff. |

## What is still required in AWS

1. Have the AWS owner authenticate and record the account/region, then deploy
   the community resources and `infra/aws/api.yaml` from the exact `main` SHA.
2. Configure Secrets Manager, exact frontend CORS, `WriteAccessMode=disabled`,
   and the stack output table names. Keep optional Bedrock/Rekognition/logging
   permissions disabled unless separately approved.
3. Connect Amplify using the root `amplify.yml`, set `VITE_API_BASE_URL`, and
   verify the hosted `/health` plus all four destination hubs.
4. Run the read-only smoke and then the explicitly approved isolated staging
   workflow. Do not enable public writes until abuse controls, retention,
   consented media, OSM review and deployed acceptance are complete.

The detailed manual sequence and rollback/verification gates are in
[`AWS_OWNER_RUNBOOK.md`](AWS_OWNER_RUNBOOK.md). The API/template and frontend
automation limits are in [`VERIFICATION.md`](VERIFICATION.md).
