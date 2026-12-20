# AWS Deployment Guide (Windows PowerShell)

This is a historical deployment scaffold, not the complete release procedure.
The canonical path is [`AWS_OWNER_RUNBOOK.md`](AWS_OWNER_RUNBOOK.md) plus
[`deployment.md`](deployment.md): deploy `infra/aws/community-reports.yaml`,
then `infra/aws/api.yaml` with SAM, then connect the root `amplify.yml` build
spec. `scripts/deploy-aws.ps1` deploys the community and ingestion stacks only;
it does **not** deploy the API template or Amplify site.
`scripts/aws-deploy-phase1.ps1` packages and deploys the community stack, then
the SAM API with the community outputs and read-only/disabled-write default; it
deploys `infra/aws/ingestion-pipeline.yaml` and wires its outputs only when run
with `-EnableStatusIngestion`. Neither script deploys Amplify, and the API
template defaults writes to disabled. Do not treat this file as proof that AWS
is provisioned.

## 1. Prerequisites on Windows

1. Install **AWS CLI v2** and sign in (`aws configure` or `aws sso login`).
2. Verify access:
   ```powershell
   aws sts get-caller-identity
   ```

## 2. Deploy Both AWS CloudFormation Stacks

Run the PowerShell script from the repository root (`c:\aws\Project_VAAYA`):

```powershell
.\scripts\deploy-aws.ps1 -Region ap-south-1 -AllowedFrontendOrigin http://localhost:5173
```

This deploys only:
- [infra/aws/community-reports.yaml](../infra/aws/community-reports.yaml): private media S3 bucket with lifecycle expiration for unfinished uploads (1 day), rejected tagged report media (default 7 days), promoted report media (default 180 days) and private mission evidence (default 365 days); DynamoDB tables for reports, uploads, source notes, missions, rosters, profiles, mission records, rewards, vouchers, time-limited rate-limit counters (`RateLimitsTable`) and the shared TTL weather cache (`WeatherCacheTable`); and `ApiAccessPolicyArn`.
- [infra/aws/ingestion-pipeline.yaml](../infra/aws/ingestion-pipeline.yaml): raw-evidence S3 bucket with lifecycle expiry (default 90 days), 4 DynamoDB tables (`DestinationStatusTable`, `StatusEventsTable`, `AlertSubscriptionsTable`, `SourceMonitorStateTable`), SQS `IngestionQueue` + `IngestionDLQ`, SNS `StatusAlertsTopic`, `IngestionAccessPolicyArn` for ingestion workers (with S3 read/write, DynamoDB, SQS, SNS, and Textract permissions), and `StatusApiAccessPolicyArn` for the status API role (raw-evidence read, status/event read, alert-subscription write only).

The ingestion stack now backs the `/api/v1/destinations/{id}/status`,
`/api/v1/routes/{id}/status`, `/api/v1/alerts`, `/api/v1/evidence/{id}` and
`POST /api/v1/subscriptions` routes when their tables and policy are wired into
`infra/aws/api.yaml`. Keep `EnableStatusIngestion=false` for status reads only;
enable it only when the scheduled poller and SQS worker Lambdas should run.
Follow the AWS owner runbook for the actual API deployment and
secret/CORS/write-gate/ingestion-output configuration.

## 3. Deploy the Backend (`backend/`)

Choose either compute option and attach **`ApiAccessPolicyArn`** to its IAM execution role. If the operational-status routes are configured, attach **`StatusApiAccessPolicyArn`** (status/event reads, raw-evidence read for presigned URLs and alert-subscription writes). Do **not** attach `IngestionAccessPolicyArn` to the public API role: it grants raw-evidence writes, operational-table writes/scans, SQS receive/delete, SNS publish and Textract access and belongs only to the `StatusPollerFunction` and `StatusWorkerFunction` Lambdas deployed conditionally by `api.yaml` when `EnableStatusIngestion=true`.

- **Option A — Container (AWS App Runner / ECS Fargate):**
  Use [backend/Dockerfile](../backend/Dockerfile) to build and run `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- **Option B — AWS Lambda + API Gateway:**
  - API handler: `handler.handler` (the checked-in `backend/handler.py` Mangum entry point used by `infra/aws/api.yaml`).
  - Package inside a Linux container (`sam build --use-container` or `docker build`) so compiled wheels match AWS Lambda Linux.

Configure all environment variables from [.env.example](../.env.example) using the CloudFormation outputs plus your operator tokens (`VAAYA_STEWARD_TOKEN`, `VAAYA_REVIEWER_TOKEN`, `VAAYA_DEMO_PARTNER_TOKEN`). Set `VAAYA_RATE_LIMITS_TABLE` from `RateLimitsTableName` (anonymous write routes fail closed with 503 in deployed environments when it is missing) and `VAAYA_WEATHER_CACHE_TABLE` from `WeatherCacheTableName`. Status routes also need the ingestion stack's bucket/table outputs; do not set the worker monitor-state/queue/topic variables on the public API unless needed.

## 4. Deploy the Frontend (`frontend/`)

1. Connect the repo to **AWS Amplify Hosting** (which uses the root
   [`amplify.yml`](../amplify.yml) monorepo build spec and SPA fallback rules) or
   upload `frontend/dist` to S3 + CloudFront.
2. Set `VITE_API_BASE_URL` to your deployed backend HTTPS URL.

## 5. Final CORS Update

Re-run the deploy script with your live frontend HTTPS origin so S3 pre-signed uploads work from the browser, and set `VAAYA_ALLOWED_ORIGINS` on the backend to match:

```powershell
.\scripts\deploy-aws.ps1 -Region ap-south-1 -AllowedFrontendOrigin https://your-frontend-domain
```
