# Staging-only release policy

## Deployment defaults

The SAM template defaults `WriteAccessMode` to `disabled`. Every deployed HTTP
method except GET, HEAD and OPTIONS is rejected with 503 before reaching the
application workflow. There is deliberately no public-write mode. Anonymous
write routes have a DynamoDB fixed-window per-source rate limiter that fails
closed in deployed environments when its table is missing, and the community
stack defines S3 lifecycle rules for unfinished uploads and completed report and
mission media (see below). Those controls are repository implementations that
have not been accepted against a live deployment; account/session policy,
consent withdrawal, metadata deletion and owner-approved public-traffic limits
remain open. Do not enable broad public writes from this repository alone.
Frontend branch protection alone is not API protection; read endpoints remain
public. Do not put personal or contributor data into this staging environment.

The fallback for this release is a short-lived, isolated, synthetic staging
deployment, not a production-ready anonymous-submission service. The shared
Gateway throttle bounds total traffic but is not authentication or a per-person
limiter. Even an allowed egress IP may be shared by many users; use an
operator-controlled network and isolated test data.

## Approve a staging window manually

First deploy read-only with the standard community/API parameters. Verify health,
the contract, exact CORS origin and resource privacy. The AWS owner then reviews
a second API stack update with all original required parameters plus:

| Parameter | Required value for the approved window |
|---|---|
| `WriteAccessMode` | `isolated-staging` |
| `ExpectedHttpApiId` | Exact API ID from the first deployment's default Gateway URL |
| `StagingWriteSourceIps` | Comma-separated exact operator/browser egress IPv4/IPv6 addresses; at most 20, no CIDRs |
| `StagingWriteApprovedAt` | Timezone-aware ISO 8601 approval timestamp, normally current UTC time |

The API deployment must also receive the community stack's `RateLimitsTableName`
output as `RateLimitsTableName` (the deploy helper passes it automatically).
Otherwise deployed write routes that require the rate limiter fail closed with
503. Pass `WeatherCacheTableName` too so the shared weather cache uses its own
TTL table instead of the operational status table.

The human owner confirms the account, tables and bucket are dedicated to staging.
Do not infer the account or production status from an API ID. The code cannot
verify that a human labelled the account truthfully.

Requests are allowed only for 24 hours after approval, from an exact allowlisted
IP in API Gateway payload v2 `requestContext.http.sourceIp`, with matching API ID
and request method. It does not trust `X-Forwarded-For`, `Forwarded`, a caller's
JSON body or an arbitrary HTTP header. Mangum supplies the original Gateway
event in ASGI scope; Lambda invocation permissions remain limited to the configured
Gateway by the SAM integration. The event shape is documented in AWS's
[HTTP API Lambda integration reference](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-develop-integrations-lambda.html).

`ExpectedHttpApiId` is a separate explicit parameter, not a resource Ref inside
the function environment: the latter would introduce a SAM dependency cycle.
An empty/mismatched ID, malformed/missing context, invalid IP configuration,
future/naive approval time, expired window, or unknown mode fails closed (503).
A valid but unapproved source IP gets 403. Operator token/profile authorization
and ordinary validation still run after the staging gate passes. Gate responses
do not disclose the allowlist or caller IP and retain normal CORS headers.

Both the staging script's network and the human browser's network must be
approved if they have different egress addresses. Revert `WriteAccessMode` to
`disabled` after the run. The automatic 24-hour close is a backstop, not a reason
to leave access enabled. Previously issued S3 presigned upload URLs can remain
usable for their remaining ten-minute lifetime; closing the API does not revoke
them. Existing completed media is not deleted by closing the window.

Local non-Lambda development without these settings remains usable. Bind the
development server to loopback, use synthetic/mock data, and never advertise it
as a protected public server. Automated local tests do not use a real AWS account.

## Media retention lifecycle and remaining owner decisions

The community stack configures these S3 lifecycle expiration rules on its
private media bucket:

- unfinished uploads under `community-reports/incoming/` and
  `mission-evidence/incoming/` expire after one day;
- rejected report media promoted under `community-reports/records/` is tagged
  `vaaya_moderation_status=rejected` by the review action and expires after
  `RejectedMediaRetentionDays` (default 7 days);
- promoted report media under `community-reports/records/` expires after
  `ApprovedReportMediaRetentionDays` (default 180 days); where the rejected tag
  also matches, S3 applies the earlier expiration;
- private mission evidence under `mission-evidence/records/` expires after
  `MissionEvidenceRetentionDays` (default 365 days).

The optional ingestion stack similarly expires raw evidence snapshots after
`RawEvidenceRetentionDays` (default 90 days).

These rules are template configuration, not a deployed acceptance claim. S3
lifecycle expiration is asynchronous and deletes objects only: report, mission,
handover, reward and review metadata in DynamoDB is retained, so stale media
references are possible and there is no contributor-triggered deletion or
consent-withdrawal workflow. Changing retention parameters or adding a rule to
an existing bucket can expire existing objects based on their age and must be
reviewed as a production data change.

Before broad public submissions, the human owner must approve:

1. Retention periods separately for report media, private evidence and associated
   records, plus deletion/consent-withdrawal responsibilities and stale media
   reference handling.
2. How legal holds and backup/PITR implications are handled, and contributor-facing
   notices for the chosen lifecycle rules.
3. Server-enforced public abuse controls, cost/failure limits, rate-limit
   monitoring and account/session identity policy; per-source fixed-window rate
   limiting in this repository is not authentication or a complete public-abuse
   policy.

Then validate the approved controls in deployed staging and update the
public-write gate through an explicit review. Do not simply remove the gate or
enable public traffic to complete a demo. Synthetic records must never be
presented as actual cleanup, handover, measured impact or contributor evidence.

## Optional bounded logs, without taking over existing groups

`ManageNewLogGroup=false` leaves the Lambda log destination unchanged. For a
reviewed new stack-owned group, the owner can opt in with
`ManageNewLogGroup=true` and an approved `NewLogRetentionDays` (default 14 only
when opted in). The new path is `/vaaya/<stack-name>/api`; `ApiLogGroupName`
reports the actual configured destination. The existing `/aws/lambda/...` group
is not imported, replaced or deleted. A pre-existing group at the new name causes
creation to fail rather than being adopted silently.

The new group has Retain deletion/replacement policies. Retained groups can
continue to cost money. Enabling retention or shortening it can permanently
expire older log events, so review the change set and obtain owner approval for
every such change. This is not a migration or cleanup of old logs.

## Verified locally

Tests cover approved versus rejected sources, IPv4/IPv6, forged forwarding
headers, disabled/unknown modes, expiry, malformed configuration/context, and
Mangum event-to-ASGI integration with preserved CORS. Mocked tests cover
rate-limit route matching, allowed/exceeded requests, 429/503 middleware
responses and fail-closed behavior when the rate-limit table is missing.
Template checks cover read-only defaults, optional AI policy attachment, private
S3, media lifecycle rules, the weather-cache table and opt-in logs. These are
local mocked tests, not deployed acceptance results or proof that the live
account's S3 lifecycle, DynamoDB throttling or API Gateway behavior matches.
