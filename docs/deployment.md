# Deployment guide

This repository contains deployment templates and packaging instructions for AWS Lambda, API Gateway HTTP API, DynamoDB, private S3 uploads, and Amplify Hosting. The templates do not create resources until an operator deploys them. AWS usage can incur charges.

**Release gate:** the API template now defaults all deployed writes to disabled.
Initial health/read-only checks still work. Before synthetic write tests, the
AWS owner must approve the exact API ID, operator egress IPs and a 24-hour window
as described in [STAGING_SECURITY.md](STAGING_SECURITY.md) and section E.1 of the
[AWS owner runbook](AWS_OWNER_RUNBOOK.md). This is an isolated-staging fallback,
not public abuse protection or a completed-media deletion policy.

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

Retrieve the table, bucket and policy values from this stack's Outputs. Keep the Amplify origin exact and without a trailing slash; the same origin is used for the API CORS setting in step 4. The API access policy permits only the configured VAAYA S3 prefixes and DynamoDB tables.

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
    "RekognitionAccessPolicyArn=$($outputs.RekognitionModerationAccessPolicyArn)" `
    "OperatorSecretsArn=$secretArn"
```

The resulting `ApiBaseUrl` output is the value for Amplify's `VITE_API_BASE_URL`. Set a new exact API allowlist if you use a custom frontend domain. Set S3 `AllowedFrontendOrigin` and API `AllowedOrigins` to the same browser origin.

For operator actions, create a Secrets Manager JSON secret with distinct random values for `reviewer_token`, `steward_token`, `source_curator_token`, and `demo_partner_token`. Pass its ARN as `OperatorSecretsArn`. The CloudFormation deployment identity needs permission to resolve that secret. These values are inserted into Lambda environment configuration during a stack create/update; deploy an update after rotating the secret. Keep reviewer, steward, source-curator, and demo-partner tokens separate and out of Git.

Bedrock explanations and Rekognition assistance default to disabled. Their IAM policies are attached to the API role only when the matching feature is explicitly enabled. Keep both disabled until their model, regional availability, IAM scope, consent flow, and expected usage cost are configured. For Bedrock, deploy the community stack with the approved model resource ARN(s), then pass its `BedrockTripExplanationAccessPolicyArn` output and a supported `BedrockModelId` when enabling explanations.

## 5. Publish the frontend

After the API stack deploys, set Amplify's `VITE_API_BASE_URL` to its `ApiBaseUrl` output and trigger a new frontend build. Check `/health` on the API URL and open all four destination pages on the Amplify branch URL. Verify the report and mission workflows only after the operator tokens and AWS resources are configured. This repository does not contain consented demo reports or media, and deployment does not create any.

## Runtime notes

- The API Gateway HTTP API applies a low shared route throttle and the Lambda has reserved concurrency to limit accidental spikes. These are not per-user abuse controls. CORS and Amplify branch protection do not prevent direct calls to the public API URL; do not open anonymous write routes to broad public traffic until abuse controls and completed-media retention are addressed.
- The bucket remains private; browser media uploads use presigned URLs. Its CORS origin must match the deployed frontend origin.
- The starter stack has no custom domain, user account system, public-submission abuse controls, or automated cleanup for completed media. Review [community reports](community-reports.md) and [mission operations](mission-operations.md) before public use.
- The API stack references resources from the community stack and expects the package artifact at `dist/vaaya-api.zip`; deploy the community stack and create the package first.
