# AWS owner runbook — manual deployment for VAAYA

- **Owner:** Person 2 — AWS owner / human operator
- **Source plan:** [`PLAN.md`](../PLAN.md)
- **Code handoff:** [`CODE_OWNER_HANDOFF.md`](CODE_OWNER_HANDOFF.md)
- **Integration and demo:** [`INTEGRATION_AND_DEMO_RUNBOOK.md`](INTEGRATION_AND_DEMO_RUNBOOK.md)
- **Repository deployment reference:** [`deployment.md`](deployment.md)

## Mission and division of work

The AWS owner performs the manual AWS account, Amplify, CloudFormation, Secrets Manager and deployment-console work. The code owner prepares and commits templates, the Lambda artifact, smoke scripts and fixes. Deploy only a pushed commit SHA supplied by the code owner. Send the code owner sanitized errors and stack events; never send credentials or token values.

The existing templates create the S3 bucket, DynamoDB tables/indexes, IAM policies, Lambda and API Gateway. **Do not manually create duplicate tables or buckets.** Deploy the templates so resource configuration and outputs stay consistent with the code.

## Guardrails before opening a console

1. Confirm the AWS account belongs to the project owner and the deployment is approved. Record the account alias and Region in your private work notes, not in Git.
2. Choose one Region for both stacks and keep it for Amplify integration. The project default is `ap-south-1`; use another Region only if the owner approves and checks service support.
3. Use the project’s approved IAM Identity Center/SSO role. Do not use root access keys. The role needs permission to create the CloudFormation resources in the templates, manage the SAM artifact bucket, deploy Lambda/API Gateway, inspect CloudWatch logs, and read the operator secret during stack deployment.
4. Sign in to the AWS console with MFA. For PowerShell CLI commands, use a named SSO profile. Avoid putting AWS keys, operator tokens or media in command arguments, screenshots, terminal transcripts or agent chats.
5. Keep Bedrock and Rekognition disabled for the first deployment. The code and templates default to disabled. Enabling them adds usage charges and requires a separate review of model/Region availability, consent and IAM.
6. Keep the Amplify branch behind access control/password protection while its API is unconfigured and while tests use synthetic data. Remove that protection only after the code owner verifies API abuse controls and the project owner approves public access. Branch protection alone does not protect the API.
7. The community stack uses `DeletionPolicy: Retain` for the S3 bucket and DynamoDB tables. Deleting the CloudFormation stack will retain those resources and their data; it will not clean them up or stop their ongoing storage/PITR costs. Do not delete the stacks as a reset shortcut.
8. **The API Gateway URL remains publicly reachable even while Amplify is password protected.** CORS is a browser policy, not API authentication; the current shared throttle is not per-person abuse protection. The repository includes a fail-closed DynamoDB per-source rate limiter on anonymous write routes and S3 lifecycle rules for report and mission media, but these have not been validated in the deployed account and are not a complete public-abuse or consent-withdrawal policy. Use only isolated staging data and avoid broad public write traffic until the code owner validates abuse controls in staging and the project owner approves retention/withdrawal policy. Hiding the frontend does not secure its API.

## A. Prepare the code artifact

1. Pull the latest pushed `main` and record its commit SHA. Confirm it is the SHA handed off by the code owner.
2. Ask the code owner to complete local build, package and SAM template validation. The expected artifact is `dist/vaaya-api.zip`; request only its SHA-256 and package result, never secret values.
3. If the artifact is not present, the AWS owner may run `python scripts/package_lambda.py` from the repository root after confirming the Python/pip environment. The package script downloads dependencies and creates a Linux-compatible Python 3.12 x86_64 package. Do not upload a Windows-wheel package created by an alternate command.
4. Confirm the template paths are present:
   - `infra/aws/community-reports.yaml`
   - `infra/aws/api.yaml`
   - `infra/aws/ingestion-pipeline.yaml` (optional operational-status stack; section E.2)
   - `amplify.yml`
5. Use SAM for `api.yaml`; its Lambda `CodeUri` points to the generated archive, and the SAM command uploads the local package to an artifact bucket. AWS Lambda package limits and packaging requirements are documented in the [Lambda Python package guide](https://docs.aws.amazon.com/lambda/latest/dg/python-package.html).

## B. Create the Amplify Hosting app and capture its origin

Create the Git-connected Amplify Hosting app first so you know the exact browser origin for S3 and API CORS. The Amplify GitHub app can be restricted to the single private `Project_VAAYA` repository. AWS documents GitHub authorization and repository selection in its [Amplify GitHub access guide](https://docs.aws.amazon.com/amplify/hosting/userguide/setting-up-GitHub-access.html).

1. In the AWS console, select the chosen Region and open **AWS Amplify**. Choose the Git-connected **Amplify Hosting** workflow (not a manual S3 upload).
2. Choose **Deploy an app** / **Get started** and select **GitHub**. Authorize the AWS Amplify GitHub App for **Only select repositories**, then select `MUKUL-PRASAD-SIGH/Project_VAAYA`. Do not grant access to all repositories unless the project owner separately approves it.
3. Select the `main` branch. Confirm the repository root is the monorepo root and that the checked-in root `amplify.yml` is used. Its `appRoot` is `frontend`; set the Amplify environment variable `AMPLIFY_MONOREPO_APP_ROOT=frontend` as required by the [monorepo configuration guide](https://docs.aws.amazon.com/amplify/hosting/userguide/monorepo-configuration.html).
4. The checked-in build config runs `npm ci`, `npm run build`, and publishes `frontend/dist`. Do not replace these with a root-level build or a different output directory. The frontend lockfile is checked in.
5. Before the first build, enable branch access control/password protection if available in the setup flow. The API URL is not known yet, so the first frontend build can compile while the site is protected; its API-backed areas are not ready to demo at this point.
   If the console starts the initial build immediately and does not offer access control in the wizard, do not share the branch URL; enable branch access control as soon as the app is created and keep it on through staging tests.
6. Let the initial build finish. Open the build log and check that the monorepo root is `frontend`, Node satisfies the `frontend/package.json` engine range, `npm ci` succeeds, `npm run build` succeeds, and the artifact directory is `dist`.
7. In Amplify, open the `main` branch details and copy the exact default branch URL shown by the console, for example `https://main.APP_ID.amplifyapp.com`. Record its **origin only**: scheme + host, no trailing slash, no path. Call this value `FRONTEND_ORIGIN` below.
8. Keep the branch protected until the API and integration checks pass.

Amplify's Git-connected flow deploys when the connected branch changes. Its `amplify.yml` monorepo syntax and `appRoot` behavior are described in the [AWS monorepo guide](https://docs.aws.amazon.com/amplify/hosting/userguide/monorepo-configuration.html). Amplify environment variables are configured in the Hosting app settings; use `VITE_API_BASE_URL` only for the public API base URL, never for credentials.

### Configure the SPA route fallback

After the app is created, open its Hosting rewrite/redirect settings. Add a `200` rewrite to `/index.html` for client-side routes while leaving real static asset paths intact. For legacy Amplify Hosting, AWS documents an extension-aware SPA expression in [redirect/rewrite examples](https://docs.aws.amazon.com/amplify/hosting/userguide/redirect-rewrite-examples.html). Do not use a blanket rewrite that makes missing JavaScript/CSS requests return the HTML shell. Verify a direct reload at `/destinations/goa` after deployment.

## C. Deploy the community data and access stack

### Console path

1. From the repository, open `infra/aws/community-reports.yaml` and confirm the code owner’s reviewed commit is checked out.
2. In the AWS console, open **CloudFormation** in the chosen Region.
3. Choose **Create stack** → **With new resources (standard)**.
4. Under **Prepare template**, choose **Template is ready**; under **Specify template**, choose **Upload a template file**, select `infra/aws/community-reports.yaml`, and continue.
5. Enter stack name `vaaya-community-reports`.
6. Set `AllowedFrontendOrigin` to the exact `FRONTEND_ORIGIN`. Do not include a trailing slash. Leave `BedrockModelResourceArns` blank for the initial deployment. Leave `RejectedMediaRetentionDays` (default 7), `ApprovedReportMediaRetentionDays` (default 180) and `MissionEvidenceRetentionDays` (default 365) at their defaults unless the project owner has approved different retention values; review the lifecycle effect on any existing objects before changing them.
7. Review the stack options. On the capabilities/permissions step, acknowledge that the template creates IAM resources. Review the change set/summary before submitting.
8. Create the stack. Wait for `CREATE_COMPLETE`. If it fails, inspect the **Events** tab and send the code owner only the sanitized failing logical resource, status reason and event timestamp. Do not guess new permissions or create resources manually to work around a failure.
9. Open the stack’s **Outputs** tab and copy these output key/value pairs into a private deployment worksheet:
   - `MediaBucketName`
   - `ReportsTableName`
   - `UploadSessionsTableName`
   - `SourceNotesTableName`
   - `MissionsTableName`
   - `MissionMembersTableName`
   - `MissionRecordsTableName`
   - `ParticipantProfilesTableName`
   - `RewardLedgerTableName`
   - `RewardMonthlyCapsTableName`
   - `DemoVoucherRecordsTableName`
   - `RateLimitsTableName`
   - `WeatherCacheTableName`
   - `ApiAccessPolicyArn`
   - `RekognitionModerationAccessPolicyArn`
10. `BedrockTripExplanationAccessPolicyArn` is only present when the stack was intentionally configured with model resource ARNs. It should be absent for this initial deployment.

AWS’s console flow for uploading a template and acknowledging IAM resources is documented in [Create a CloudFormation stack](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/cfn-console-create-stack.html).

### Verify the stack before continuing

- Confirm CloudFormation says `CREATE_COMPLETE` and all outputs above are nonempty.
- In S3, confirm the community media bucket has **Block all public access** enabled, bucket-owner-enforced ownership and default encryption. Do not turn on website hosting or public ACLs.
- In DynamoDB, confirm all output tables exist in the chosen Region and are `ACTIVE`; confirm their expected indexes are `ACTIVE` before running API queries.
- Confirm the table billing mode is on-demand and point-in-time recovery is enabled as specified by the template.
- Record the S3 lifecycle configuration. Unfinished objects under `community-reports/incoming/` and `mission-evidence/incoming/` expire after 1 day; rejected report media tagged `vaaya_moderation_status=rejected` expires after `RejectedMediaRetentionDays` (default 7 days); promoted report media under `community-reports/records/` expires after `ApprovedReportMediaRetentionDays` (default 180 days); private mission evidence under `mission-evidence/records/` expires after `MissionEvidenceRetentionDays` (default 365 days). S3 expiry is asynchronous and removes objects only; DynamoDB report/mission/reward metadata remains and there is no contributor-triggered deletion or consent-withdrawal workflow. Do not tell contributors that expiry is immediate or that database records are deleted.

## D. Create the operator secret by hand

Create separate, high-entropy, unique credentials. The secret is one JSON object with four keys; the credential **values** must never enter the repo or a support chat.

1. Generate four unrelated random tokens in an approved password manager (at least 32 random bytes each). Do not reuse a password or participant credential.
2. Open **AWS Secrets Manager** → **Store a new secret** → **Other type of secret**.
3. Enter four key/value pairs in JSON/plaintext secret form:

   ```json
   {
     "reviewer_token": "<unique random value>",
     "steward_token": "<different unique random value>",
     "source_curator_token": "<different unique random value>",
     "demo_partner_token": "<different unique random value>"
   }
   ```

4. Name it `vaaya/operator-tokens`. Add a description stating that it configures VAAYA demo operator access. Do not enable rotation unless a rotation process and Lambda stack update are ready.
5. Store the secret and copy **only its ARN** into the private deployment worksheet as `OPERATOR_SECRETS_ARN`.
6. Confirm the steward, reviewer and source-curator identities configured in the API stack will be different. The template defaults to distinct IDs (`vaaya-steward`, `vaaya-reviewer`, `vaaya-source-curator`). Do not configure identical tokens.
7. The principal that runs `sam deploy` must have `secretsmanager:GetSecretValue` on this secret so CloudFormation can resolve its four JSON keys. The runtime Lambda role does not need direct Secrets Manager read access for these dynamic references.
8. After any token rotation, update/redeploy the API stack so the resolved Lambda environment values refresh. Verify only that the variable **names** exist; never print or screenshot their values.

## E. Deploy the API with SAM

The current template defaults to **read-only**: health/public GETs work, while
deployed POST/write workflows return 503. Keep this default for initial validation.
Enable only a short-lived synthetic staging window using section E.1 below;
there is no approved public-write mode.

Use the exact same Region and `FRONTEND_ORIGIN` as the community stack. Run from the repository root in PowerShell. The code owner should provide a packaged artifact and commit SHA first.

1. Authenticate the named SSO profile and confirm the account/Region:

   ```powershell
   aws sso login --profile vaaya-demo
   aws sts get-caller-identity --profile vaaya-demo
   ```

   Verify the returned account is the intended project account. Do not paste account/session details into the repo or agent chat.

2. Load the community outputs:

   ```powershell
   $communityOutputs = aws cloudformation describe-stacks `
     --profile vaaya-demo `
     --region ap-south-1 `
     --stack-name vaaya-community-reports `
     --query "Stacks[0].Outputs" | ConvertFrom-Json
   $out = @{}
   foreach ($item in $communityOutputs) { $out[$item.OutputKey] = $item.OutputValue }
   ```

3. Set the two local deployment values. Replace these placeholders; the secret **ARN** is safe as a configuration reference, but the secret contents are not:

   ```powershell
   $frontendOrigin = "https://main.APP_ID.amplifyapp.com"
   $operatorSecretsArn = "arn:aws:secretsmanager:ap-south-1:ACCOUNT_ID:secret:vaaya/operator-tokens-SECRET_SUFFIX"
   ```

4. Confirm `dist/vaaya-api.zip` exists and matches the code owner’s artifact SHA-256. If it does not, stop and ask the code owner to rebuild/revalidate it.
5. Deploy the reviewed SAM template and required output parameters:

   ```powershell
   sam deploy `
     --profile vaaya-demo `
     --region ap-south-1 `
     --template-file infra/aws/api.yaml `
     --stack-name vaaya-api `
     --capabilities CAPABILITY_IAM `
     --resolve-s3 `
     --parameter-overrides `
       "AllowedOrigins=$frontendOrigin" `
       "ApiAccessPolicyArn=$($out.ApiAccessPolicyArn)" `
       "MediaBucketName=$($out.MediaBucketName)" `
       "ReportsTableName=$($out.ReportsTableName)" `
       "UploadSessionsTableName=$($out.UploadSessionsTableName)" `
       "SourceNotesTableName=$($out.SourceNotesTableName)" `
       "MissionsTableName=$($out.MissionsTableName)" `
       "MissionMembersTableName=$($out.MissionMembersTableName)" `
       "MissionRecordsTableName=$($out.MissionRecordsTableName)" `
       "ParticipantProfilesTableName=$($out.ParticipantProfilesTableName)" `
       "RewardLedgerTableName=$($out.RewardLedgerTableName)" `
       "RewardMonthlyCapsTableName=$($out.RewardMonthlyCapsTableName)" `
       "DemoVoucherRecordsTableName=$($out.DemoVoucherRecordsTableName)" `
       "RateLimitsTableName=$($out.RateLimitsTableName)" `
       "WeatherCacheTableName=$($out.WeatherCacheTableName)" `
       "OperatorSecretsArn=$operatorSecretsArn"
   ```

   `RateLimitsTableName` must come from the community stack output; deployed write routes fail closed with 503 if the rate limiter is required and this table is missing. `WeatherCacheTableName` enables the shared TTL weather cache without writing into the operational status table.

   The AI feature parameters are intentionally omitted so both features stay disabled. The optional `RekognitionAccessPolicyArn` and `BedrockAccessPolicyArn` inputs are not required while disabled. If a future approved deployment enables AI, follow a separate model/Region/consent/cost review and pass the appropriate policy output and feature flag.

6. Wait for the SAM deployment to finish and for `vaaya-api` to show `CREATE_COMPLETE` or `UPDATE_COMPLETE`. Review the change set before approval. Stop on IAM, secret-resolution, or resource replacement warnings and send sanitized events to the code owner.
7. Read the API stack **Outputs** and copy `ApiBaseUrl` and `ApiFunctionArn`. Call `<ApiBaseUrl>/health`; expect HTTP 200 with `status: ok` and `service: vaaya-api`.
8. Verify the deployed Lambda configuration without disclosing values. In the Lambda console, check runtime `python3.12`, architecture `x86_64`, handler `handler.handler`, 28-second timeout and 1024 MB memory. If inspecting environment configuration, display variable names only; do not reveal token values.
9. Open the Lambda **Monitor** tab and confirm CloudWatch logs appear after the health request. Share sanitized error text only.

`sam deploy --resolve-s3` creates/uses a managed artifact bucket for deployment packages; review the resulting SAM-managed stack and bucket in the account. AWS documents this behavior in the [SAM deploy reference](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-deploy.html).

### E.1 Approve an isolated staging write window

Read [`STAGING_SECURITY.md`](STAGING_SECURITY.md) before enabling any writes.
Confirm dedicated synthetic staging tables/bucket and an operator-controlled
network, then rerun the complete API deploy command with its original required
parameters plus these four overrides:

```powershell
"WriteAccessMode=isolated-staging"
"ExpectedHttpApiId=$expectedHttpApiId"
"StagingWriteSourceIps=$stagingWriteSourceIps"
"StagingWriteApprovedAt=$stagingWriteApprovedAt"
```

Set `$expectedHttpApiId` to the exact API ID from the initial `ApiBaseUrl` host.
Set `$stagingWriteSourceIps` to the approved exact operator/browser egress IPs
(comma-separated, no CIDRs; maximum 20). Keep these private in the deployment
worksheet. Generate `$stagingWriteApprovedAt` at approval time with
`(Get-Date).ToUniversalTime().ToString("o")`. Approval expires automatically after
24 hours. Wrong/missing context or configuration returns 503; an unapproved
source IP returns 403. Forwarding headers cannot authorize a caller.

These lines are additional arguments to the existing deployment, not a standalone
shell command. Review the change set; keep AI disabled. The approved window also
requires `RateLimitsTableName` from the community stack output so the per-source
limiter is active. After the test, redeploy with `WriteAccessMode=disabled`. Old
presigned S3 PUTs can remain usable for their remaining ten-minute lifetime.
Closing the window does not delete media; S3 lifecycle rules expire objects
asynchronously per their configured retention and DynamoDB metadata is retained.

Optional logging changes require separate review. Only if the new log group is
approved, pass `ManageNewLogGroup=true` with an approved `NewLogRetentionDays`.
This creates `/vaaya/<stack-name>/api`, retains it on stack deletion/replacement
and does not adopt/delete the old Lambda group. `ApiLogGroupName` is available
in stack outputs. Shortening retention can permanently expire logs; do not make
that change without owner approval.

### E.2 Optional operational-status ingestion stack

The public status routes (`/api/v1/destinations/{id}/status`,
`/api/v1/routes/{id}/status`, `/api/v1/alerts`, `/api/v1/evidence/{id}` and
`POST /api/v1/subscriptions`) read the ingestion stack's DynamoDB tables and
presign raw evidence from its private bucket. To serve status reads, deploy
`infra/aws/ingestion-pipeline.yaml` and pass its outputs to `api.yaml`:
`RawEvidenceBucketName`, `DestinationStatusTableName`, `StatusEventsTableName`,
`AlertSubscriptionsTableName`, `StatusApiAccessPolicyArn`, plus the worker
inputs (`SourceMonitorStateTableName`, `IngestionQueueUrl`, `IngestionQueueArn`,
`StatusAlertsTopicArn`, `IngestionAccessPolicyArn`). Keep
`EnableStatusIngestion=false` for read-only status serving; set it to `true`
(with `IngestionAccessPolicyArn` and worker inputs) only when the scheduled
poller and SQS worker Lambdas should run.

The API Lambda role is attached only to `StatusApiAccessPolicyArn` (raw-evidence
read for presigned URLs, status/event reads and alert-subscription writes). Do
not attach `IngestionAccessPolicyArn` to the public API role: that policy grants
raw-evidence writes, operational-table writes/scans, SQS receive/delete, SNS
publish and Textract access and is intended only for the conditional worker
Lambdas. The raw-evidence bucket lifecycle expires snapshots after
`RawEvidenceRetentionDays` (default 90 days). Confirm source access terms and
rate limits before enabling upstream polling. The helper
`scripts/aws-deploy-phase1.ps1 -EnableStatusIngestion` deploys the ingestion
stack, wires these outputs and enables the workers; without the switch it
deploys the API with its selected `WriteAccessMode` (default disabled) and does
not deploy the ingestion stack.

## F. Connect Amplify to the deployed API

1. In Amplify, open **Hosting** → **Environment variables** → **Manage variables**.
2. Add `VITE_API_BASE_URL` with the exact `ApiBaseUrl` output from the API stack, without adding a path or trailing slash.
3. Keep `AMPLIFY_MONOREPO_APP_ROOT=frontend` set for the connected branch.
4. Save and redeploy the `main` branch. Confirm the build uses the expected commit SHA and finishes successfully.
5. Add the SPA rewrite described in section B if not already set. Reload a direct hub URL such as `/destinations/goa` and confirm the application shell loads.
6. Keep access control enabled until the code owner’s smoke tests and the integrated UI walkthrough pass. Before the public recording, remove branch protection only with owner approval.
7. If using a custom domain, update `FRONTEND_ORIGIN` in both CloudFormation stacks and the S3 CORS rule to the exact custom-domain origin, redeploy, then rebuild Amplify. Changing only one CORS setting will break browser uploads/API calls.

## G. Hand off to integration testing

Send the code owner and demo lead a sanitized note containing:

- deployed commit SHA;
- AWS Region name (do not include account IDs or role session data);
- community and API stack status;
- Amplify branch URL and protection state;
- API base URL and `/health` status;
- confirmation that each required table is active and S3 is private/encrypted;
- confirmation that four operator secret keys exist, with no token values;
- CloudWatch log group path and any sanitized failure message;
- any resources or environment variables that remain unconfigured.

Do not send exact S3 object URLs, presigned URLs, operator credentials, contributor data or screen captures containing personal information.

## AWS owner exit criteria

- [ ] Amplify is connected to the private repository with access restricted to the required repo and `main` branch.
- [ ] `AMPLIFY_MONOREPO_APP_ROOT=frontend` is set and the checked-in build completes.
- [ ] Amplify origin is recorded exactly; branch stays protected during setup.
- [ ] `vaaya-community-reports` is `CREATE_COMPLETE`; outputs are saved privately; bucket privacy/encryption and tables/indexes are checked.
- [ ] Four distinct operator tokens are in Secrets Manager; only the ARN is passed to SAM.
- [ ] `vaaya-api` is deployed with matching Region and CORS origin; AI flags remain disabled.
- [ ] `/health` is 200; Lambda settings and CloudWatch logs are confirmed without exposing environment values.
- [ ] Writes remain disabled, or an isolated synthetic window has explicit API ID/IP approval, `RateLimitsTableName` is passed, and the 24-hour expiry is recorded; disable it after testing.
- [ ] S3 lifecycle rules for unfinished uploads, report media and mission evidence are recorded in the worksheet; the owner has not been told expiry is immediate or deletes DynamoDB metadata.
- [ ] If status reads or ingestion are deployed, `StatusApiAccessPolicyArn` (API) and `IngestionAccessPolicyArn` (workers only) are attached to the correct roles; `RawEvidenceRetentionDays` is recorded.
- [ ] Amplify has `VITE_API_BASE_URL`, a SPA fallback, and a successful rebuild on the expected commit.
- [ ] Sanitized deployment handoff is provided to the code owner and demo lead.

## Stop and escalate

Stop deployment and contact the code owner when a stack event indicates an invalid template/property, a policy references a missing output, SAM cannot package the artifact, API CORS differs from S3 CORS, a Lambda import fails, a table index is not active, or the first health request fails. Do not work around the failure by widening IAM to `*`, making S3 public, disabling checks, entering secrets into Git, or seeding fake live impact.
