# Community reports and media

The report flow is destination and zone scoped. A report is not public until review approves it.

## AWS setup

The resource template at [infra/aws/community-reports.yaml](../infra/aws/community-reports.yaml) creates a private S3 bucket, a reports table with feed and moderation indexes, an expiring upload-session table, a manual source-observation table, mission, participant-roster, pseudonymous participant-profile, mission-record, reward-ledger, monthly-cap, demo-voucher-record, rate-limit and weather-cache tables, and managed API access policies. It blocks public bucket access, enables S3 encryption and DynamoDB point-in-time recovery, expires unfinished upload objects after one day, applies lifecycle retention to promoted report media (rejected/tagged default 7 days, promoted default 180 days) and private mission evidence (default 365 days), and enables TTL on the rate-limit and weather-cache tables.

Deploy it from an AWS account where the backend will run:

```powershell
aws cloudformation deploy `
  --template-file infra/aws/community-reports.yaml `
  --stack-name vaaya-community-reports `
  --capabilities CAPABILITY_IAM `
  --parameter-overrides AllowedFrontendOrigin=http://localhost:5173
```

Attach the stack's `ApiAccessPolicyArn` to the backend execution role. Set the output bucket/table names as `VAAYA_MEDIA_BUCKET`, `VAAYA_REPORTS_TABLE` and `VAAYA_UPLOADS_TABLE`; set `AWS_REGION` and provide credentials through the AWS role or standard credential chain. Set `VAAYA_RATE_LIMITS_TABLE` from `RateLimitsTableName` so deployed anonymous write routes enforce rate limits (they fail closed with 503 if it is missing in a deployed Lambda), and set `VAAYA_WEATHER_CACHE_TABLE` from `WeatherCacheTableName` for the shared TTL weather cache. Set `VAAYA_MISSIONS_TABLE`, `VAAYA_MISSION_MEMBERS_TABLE`, `VAAYA_PARTICIPANTS_TABLE`, `VAAYA_REWARD_LEDGER_TABLE`, `VAAYA_REWARD_MONTHLY_CAPS_TABLE` and `VAAYA_DEMO_VOUCHER_RECORDS_TABLE` for the mission, anonymous profile, reward and demo voucher workflows. Reward defaults are configurable through `VAAYA_REWARD_POINTS_PER_MISSION`, `VAAYA_REWARD_MONTHLY_CAP`, `VAAYA_REWARD_XP_PER_MISSION` and `VAAYA_REWARD_XP_MONTHLY_CAP`; the defaults are provisional, non-cash demo values. Set `VAAYA_REVIEWER_TOKEN`, `VAAYA_REVIEWER_ID`, `VAAYA_STEWARD_TOKEN`, `VAAYA_STEWARD_ID` and `VAAYA_DEMO_PARTNER_TOKEN` through the backend secret manager or deployment secret store; steward and reviewer identities must differ. Never commit tokens. The S3 CORS origin must exactly match the frontend origin.

Until all three resource names are configured, upload and feed endpoints return an unavailable response. The project does not create reports or sample media automatically.

Mission, reward, demo voucher and manual source-observation table names (`MissionsTableName`, `MissionMembersTableName`, `MissionRecordsTableName`, `ParticipantProfilesTableName`, `RewardLedgerTableName`, `RewardMonthlyCapsTableName`, `DemoVoucherRecordsTableName`, `SourceNotesTableName`) and operator credentials configure the workflows described in [mission-operations.md](mission-operations.md) and [source-policy.md](source-policy.md). Set `VAAYA_SOURCE_NOTES_TABLE`, `VAAYA_SOURCE_CURATOR_TOKEN` and `VAAYA_SOURCE_CURATOR_ID`; curator and reviewer tokens and identities must be distinct. The CloudFormation stack provisions the tables even if the API is not configured yet.

## Upload and review

1. The browser selects a supported image or MP4, calculates its SHA-256 digest and requests a ten-minute signed upload URL.
2. The API checks the destination, zone, declared MIME type, file size and checksum shape; it creates a server-side capture session and upload intent.
3. S3 validates the SHA-256 checksum during the private `PUT`. The browser must send the signed `Content-Type` and `x-amz-checksum-sha256` headers.
4. The completion API checks the S3 object length, type, checksum and leading file signature. It promotes the object to the report prefix and atomically stores the report, content-hash lock and consumed upload session in DynamoDB.
5. The report enters `pending_review` with a server receipt time, destination, zone and `community_reported` trust label. The public feed queries approved records only.
6. A reviewer using the access token on `/review` can approve or reject a report. A rejected report requires a reason; rejected media is tagged `vaaya_moderation_status=rejected` so the rejected-media lifecycle rule can expire it earlier. Approved reports receive `steward_verified` and appear in the destination feed with a short-lived signed media URL.
7. A contributor may separately opt in to AWS Rekognition content-label suggestions. When enabled on the API, JPEG/PNG images are checked synchronously and MP4 videos are checked asynchronously. Suggestions are visible only in the private reviewer queue and never publish, reject or alter a report automatically.

Endpoints:

- `POST /api/v1/media/upload-url`
- `POST /api/v1/reports`
- `GET /api/v1/reports?destination_id=goa`
- `GET /api/v1/review/reports` with `X-VAAYA-Reviewer-Token`
- `POST /api/v1/review/reports/{report_id}/moderation-assist/refresh` with `X-VAAYA-Reviewer-Token` for an opted-in video job
- `POST /api/v1/review/reports/{report_id}` with the same reviewer header

Allowed media: JPEG, PNG and WebP up to 15 MB; MP4 up to 25 MB. The API checks MIME declarations and file signatures, but does not enforce video duration. Automated moderation is optional: the contributor has to check a separate consent box and the operator must set `VAAYA_ENABLE_REKOGNITION_MODERATION=true` and deploy the policy permissions. Rekognition image assistance supports JPEG/PNG; opted-in WebP reports show an unavailable state. MP4 analysis starts an asynchronous Rekognition Video job; a reviewer can refresh its status from the queue. AWS usage may incur charges. The API continues to accept and retain a report for human review if assistance is disabled or unavailable. A model label is only a reviewer aid, can be wrong or miss content, and is never a safety assessment or approval decision. AI suggestion fields are omitted from the public feed.

## Deployment limits to resolve

Public submissions are anonymous in this implementation. Deployed anonymous write routes apply a fixed-window DynamoDB rate limit per hashed client source IP and fail closed with 503 when `VAAYA_RATE_LIMITS_TABLE` is missing. The bucket's lifecycle rules cap object lifetime: unfinished uploads after one day, rejected tagged report media after 7 days, promoted report media after 180 days and mission evidence after 365 days by default; override the retention parameters only after owner review. These controls are not authentication, per-person accounts, synchronous deletion or a complete consent-withdrawal/legal-hold policy, and DynamoDB report, review, mission and reward metadata is retained when media objects expire. The reviewer token and identity are configured server-side; this does not provide per-person accounts. Complete the owner decisions in [STAGING_SECURITY.md](STAGING_SECURITY.md) and validate the controls in deployed staging before public launch. Precise contributor GPS is not accepted or stored by this report form.
