# AWS Deployment Guide (Windows PowerShell)

This is a historical deployment scaffold, not the complete release procedure.
The canonical path is [`AWS_OWNER_RUNBOOK.md`](AWS_OWNER_RUNBOOK.md) plus
[`deployment.md`](deployment.md): deploy `infra/aws/community-reports.yaml`,
then `infra/aws/api.yaml` with SAM, then connect the root `amplify.yml` build
spec. `scripts/deploy-aws.ps1` currently deploys the community and optional
ingestion stacks only; it does **not** deploy the API template or Amplify site.
Do not treat this file as proof that AWS is provisioned.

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
- [infra/aws/community-reports.yaml](../infra/aws/community-reports.yaml): private media S3 bucket, 9 DynamoDB tables for reports/missions/rewards/vouchers, and `ApiAccessPolicyArn`.
- [infra/aws/ingestion-pipeline.yaml](../infra/aws/ingestion-pipeline.yaml): raw-evidence S3 bucket, 4 DynamoDB tables (`DestinationStatusTable`, `StatusEventsTable`, `AlertSubscriptionsTable`, `SourceMonitorStateTable`), SQS `IngestionQueue` + `IngestionDLQ`, SNS `StatusAlertsTopic`, and `IngestionAccessPolicyArn` (with S3, DynamoDB, SQS, SNS, and Textract permissions).

The ingestion stack is an optional operational scaffold and is not wired into
the core VAAYA API routes. Follow the AWS owner runbook for the actual API
deployment and secret/CORS/write-gate configuration.

## 3. Deploy the Backend (`backend/`)

Choose either compute option and attach **both** `ApiAccessPolicyArn` and `IngestionAccessPolicyArn` to its IAM execution role:

- **Option A — Container (AWS App Runner / ECS Fargate):**
  Use [backend/Dockerfile](../backend/Dockerfile) to build and run `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- **Option B — AWS Lambda + API Gateway:**
  - API handler: `app.lambda_handler.handler` (via `mangum`).
  - Package inside a Linux container (`sam build --use-container` or `docker build`) so compiled wheels match AWS Lambda Linux.

Configure all environment variables from [.env.example](../.env.example) using the CloudFormation outputs plus your operator tokens (`VAAYA_STEWARD_TOKEN`, `VAAYA_REVIEWER_TOKEN`, `VAAYA_DEMO_PARTNER_TOKEN`).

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
