# Deployment guide

This repository contains deployment templates and packaging instructions for AWS Lambda, API Gateway HTTP API, DynamoDB, private S3 uploads, and Amplify Hosting. The templates do not create resources until an operator deploys them. AWS usage can incur charges.

**Release gate:** the API template now defaults all deployed writes to disabled.
Initial health/read-only checks still work. Before synthetic write tests, the
AWS owner must approve the exact API ID, operator egress IPs and a 24-hour window
as described in [STAGING_SECURITY.md](STAGING_SECURITY.md) and section E.1 of the
[AWS owner runbook](AWS_OWNER_RUNBOOK.md). Anonymous write routes also require
the community stack's `RateLimitsTableName` so the DynamoDB per-source limiter
can enforce limits; deployed writes fail closed with 503 if the limiter is
required and its table is missing. This staging fallback, the rate limiter and
the S3 lifecycle retention rules are repository implementations, not deployed
acceptance evidence or a complete public abuse/consent-withdrawal policy.

## 1. Prepare the browser origin

Create or select an Amplify Hosting app connected to this repository and the `main` branch. Because this is a monorepo, set `AMPLIFY_MONOREPO_APP_ROOT=frontend` in Amplify's build environment to match `appRoot` in the root `amplify.yml`. Record the default branch URL, for example `https://main.APP_ID.amplifyapp.com` (replace `APP_ID` with the assigned id). In Amplify, configure the build environment variable `VITE_API_BASE_URL` with the API URL produced in step 4. Rebuild the branch after setting it.

Add an Amplify rewrite rule so browser navigation to a client-side route serves `index.html`. Use a `200 (Rewrite)` rule for the SPA and preserve static asset requests. Amplify Hosting's [SPA rewrite examples](https://docs.aws.amazon.com/amplify/latest/userguide/redirect-rewrite-examples.html) include a regular expression that avoids rewriting asset paths.

## 2. Create the community data stack

Deploy the resource stack with the exact Amplify branch origin. Keep `BedrockModelResourceArns` empty unless the optional model is configured and its access has been reviewed.

```powershell
aws cloudformation deploy `
  --template-file infra/aws/community-reports.yaml `
  --stack-name vaaya-community-reports `
  --capabilities CAPABILITY_IAM `
  --parameter-overrides `
    AllowedFrontendOrigin=https://main.APP_ID.amplifyapp.com
```

Retrieve the table, bucket and policy values from this stack's Outputs. Keep the Amplify origin exact and without a trailing slash; the same origin is used for the API CORS setting in step 4. The API access policy permits only the configured VAAYA S3 prefixes and DynamoDB tables. The stack also creates `RateLimitsTableName` and `WeatherCacheTableName` outputs and configures S3 lifecycle expiration for unfinished uploads (1 day), rejected tagged report media (default 7 days), promoted report media (default 180 days) and private mission evidence (default 365 days); override the retention parameters only after owner review.

## 3. Package the Lambda application

From the repository root, run:

```powershell
python scripts/package_lambda.py
```

This creates the ignored artifact `dist/vaaya-api.zip`. Dependencies are selected for the configured Lambda runtime (`python3.12`, `x86_64`) rather than the local Windows Python platform. The archive contains the API code and checked-in data packs.

## 4. Deploy the API

Deploy `infra/aws/api.yaml` with the community stack's output values. Example PowerShell pattern:

```powershell
$stack = aws cloudformation describe-stacks `
  --stack-name vaaya-community-reports `
  --query "Stacks[0].Outputs" | ConvertFrom-Json
$outputs = @{}
foreach ($item in $stack) { $outputs[$item.OutputKey] = $item.OutputValue }
$secretArn = "arn:aws:secretsmanager:REGION:ACCOUNT_ID:secret:vaaya/operator-tokens-SECRET_ID"

sam deploy `
  --template-file infra/aws/api.yaml `
  --stack-name vaaya-api `
  --capabilities CAPABILITY_IAM `
  --resolve-s3 `
  --parameter-overrides `
    "AllowedOrigins=https://main.APP_ID.amplifyapp.com" `
    "ApiAccessPolicyArn=$($outputs.ApiAccessPolicyArn)" `
    "MediaBucketName=$($outputs.MediaBucketName)" `
    "ReportsTableName=$($outputs.ReportsTableName)" `
    "UploadSessionsTableName=$($outputs.UploadSessionsTableName)" `
    "SourceNotesTableName=$($outputs.SourceNotesTableName)" `
    "MissionsTableName=$($outputs.MissionsTableName)" `
    "MissionMembersTableName=$($outputs.MissionMembersTableName)" `
    "MissionRecordsTableName=$($outputs.MissionRecordsTableName)" `
    "ParticipantProfilesTableName=$($outputs.ParticipantProfilesTableName)" `
    "RewardLedgerTableName=$($outputs.RewardLedgerTableName)" `
    "RewardMonthlyCapsTableName=$($outputs.RewardMonthlyCapsTableName)" `
    "DemoVoucherRecordsTableName=$($outputs.DemoVoucherRecordsTableName)" `
    "RateLimitsTableName=$($outputs.RateLimitsTableName)" `
    "WeatherCacheTableName=$($outputs.WeatherCacheTableName)" `
    "RekognitionAccessPolicyArn=$($outputs.RekognitionModerationAccessPolicyArn)" `
    "OperatorSecretsArn=$secretArn"
```

The resulting `ApiBaseUrl` output is the value for Amplify's `VITE_API_BASE_URL`. Set a new exact API allowlist if you use a custom frontend domain. Set S3 `AllowedFrontendOrigin` and API `AllowedOrigins` to the same browser origin.

`RateLimitsTableName` is the TTL-enabled community-stack table used by the per-source fixed-window limiter on anonymous write routes; if omitted, those routes fail closed with 503 in deployed environments. `WeatherCacheTableName` is the dedicated TTL weather cache table. For the optional operational-status routes, deploy `infra/aws/ingestion-pipeline.yaml` and pass its `RawEvidenceBucketName`, `DestinationStatusTableName`, `StatusEventsTableName`, `AlertSubscriptionsTableName` and `StatusApiAccessPolicyArn` outputs; the API execution role is attached only to `StatusApiAccessPolicyArn` (read raw evidence, read status/events, write alert subscriptions). Keep `EnableStatusIngestion=false` for read-only status serving. To also run the scheduled poller and SQS worker Lambdas, set `EnableStatusIngestion=true` and pass `SourceMonitorStateTableName`, `IngestionQueueUrl`, `IngestionQueueArn`, `StatusAlertsTopicArn` and `IngestionAccessPolicyArn`; that full ingestion policy is attached only to the worker Lambdas via the condition — never attach it to the public API role. The raw-evidence bucket expires snapshots after `RawEvidenceRetentionDays` (default 90 days). See section E.2 of the [AWS owner runbook](AWS_OWNER_RUNBOOK.md) for the complete output wiring and `scripts/aws-deploy-phase1.ps1 -EnableStatusIngestion`.

For operator actions, create a Secrets Manager JSON secret with distinct random values for `reviewer_token`, `steward_token`, `source_curator_token`, and `demo_partner_token`. Pass its ARN as `OperatorSecretsArn`. The CloudFormation deployment identity needs permission to resolve that secret. These values are inserted into Lambda environment configuration during a stack create/update; deploy an update after rotating the secret. Keep reviewer, steward, source-curator, and demo-partner tokens separate and out of Git.

Bedrock explanations and Rekognition assistance default to disabled. Their IAM policies are attached to the API role only when the matching feature is explicitly enabled. Keep both disabled until their model, regional availability, IAM scope, consent flow, and expected usage cost are configured. For Bedrock, deploy the community stack with the approved model resource ARN(s), then pass its `BedrockTripExplanationAccessPolicyArn` output and a supported `BedrockModelId` when enabling explanations.

## 5. Publish the frontend

After the API stack deploys, set Amplify's `VITE_API_BASE_URL` to its `ApiBaseUrl` output and trigger a new frontend build. Check `/health` on the API URL and open all four destination pages on the Amplify branch URL. Verify the report and mission workflows only after the operator tokens and AWS resources are configured. This repository does not contain consented demo reports or media, and deployment does not create any.

## Runtime notes

- The API Gateway HTTP API applies a low shared route throttle and the Lambda has reserved concurrency to limit accidental spikes. Separately, anonymous write routes enforce a fixed-window DynamoDB rate limit per hashed source IP when `RateLimitsTableName` is configured and fail closed with 503 if the limiter is required and its table is missing. These are not authentication or per-person identity, and CORS or Amplify branch protection does not prevent direct calls to the public API URL. Do not open anonymous write routes to broad public traffic until the code owner validates the controls in deployed staging and the owner approves public abuse/retention policy.
- The bucket remains private; browser media uploads use presigned URLs. Its CORS origin must match the deployed frontend origin. S3 lifecycle rules expire unfinished uploads after 1 day, rejected report media tagged by review after `RejectedMediaRetentionDays` (default 7 days), promoted report media after `ApprovedReportMediaRetentionDays` (default 180 days) and private mission evidence after `MissionEvidenceRetentionDays` (default 365 days). Expiry is asynchronous and deletes objects only; DynamoDB report, review, mission and reward metadata is retained and no contributor withdrawal/deletion workflow exists.
- The starter stack has no custom domain, user account system or complete public-submission abuse/consent policy. Review [community reports](community-reports.md), [mission operations](mission-operations.md) and [staging security](STAGING_SECURITY.md) before public use.
- The API stack references resources from the community stack and optionally the ingestion stack, and expects the package artifact at `dist/vaaya-api.zip`; deploy the community stack and create the package first.
