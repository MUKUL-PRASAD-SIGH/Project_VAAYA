# Fix 02: Per-Caller Rate Limiting & Completed/Rejected Media Retention

**Priority:** P0 (Explicit Launch Blockers in `PLAN.md` & `docs/STAGING_SECURITY.md`)  
**Target files:**
- `infra/aws/community-reports.yaml`
- `infra/aws/api.yaml`
- `backend/app/rate_limit.py` (new)
- `backend/app/main.py`
- `backend/app/api/reports.py`
- `backend/app/services/report_repository.py`

---

## 1. Per-IP and Per-Profile Rate Limiting

### Current Problem
- `infra/aws/api.yaml` (lines 129–131) only sets a route-wide `DefaultRouteSettings` throttle (`ThrottlingBurstLimit: 10`, `ThrottlingRateLimit: 5`).
- Unauthenticated `POST` routes (`/api/v1/media/upload-url`, `/api/v1/reports`, `/api/v1/participants/profile`, `/api/v1/missions/{id}/join`, `/api/v1/trip-impact/explanation`) have no per-caller rate limit, so a single client can starve all users or flood `UploadSessionsTable` / `ParticipantProfilesTable` / Bedrock.
- Forwarding headers (`X-Forwarded-For`, `Forwarded`) must **not** be trusted; only API Gateway HTTP API v2 `requestContext.http.sourceIp` (already extracted in `backend/app/write_access.py`) is authoritative.

### Suggested CloudFormation Resource (`infra/aws/community-reports.yaml`)

Add a TTL-enabled `RateLimitsTable` and grant least-privilege `dynamodb:UpdateItem` to `CommunityReportsAccessPolicy`:

```yaml
  RateLimitsTable:
    Type: AWS::DynamoDB::Table
    DeletionPolicy: Retain
    UpdateReplacePolicy: Retain
    Properties:
      BillingMode: PAY_PER_REQUEST
      AttributeDefinitions:
        - AttributeName: bucket_key
          AttributeType: S
      KeySchema:
        - AttributeName: bucket_key
          KeyType: HASH
      TimeToLiveSpecification:
        AttributeName: expires_at
        Enabled: true
```

In `CommunityReportsAccessPolicy`:

```yaml
          - Sid: RateLimitCounters
            Effect: Allow
            Action:
              - dynamodb:UpdateItem
            Resource: !GetAtt RateLimitsTable.Arn
```

Export `RateLimitsTableName` in `Outputs` and wire `VAAYA_RATE_LIMITS_TABLE` into `infra/aws/api.yaml`.

### Suggested Middleware / Limiter (`backend/app/rate_limit.py`)

```python
import hashlib
import os
import re
import time
from dataclasses import dataclass

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from starlette.responses import JSONResponse


@dataclass(frozen=True)
class RateRule:
    prefix: str
    limit: int
    window_seconds: int


EXACT_RULES: dict[tuple[str, str], RateRule] = {
    ("POST", "/api/v1/media/upload-url"): RateRule("upload-intent", limit=10, window_seconds=3600),
    ("POST", "/api/v1/reports"): RateRule("report-complete", limit=10, window_seconds=3600),
    ("POST", "/api/v1/participants/profile"): RateRule("profile-create", limit=5, window_seconds=3600),
    ("POST", "/api/v1/trip-impact/explanation"): RateRule("bedrock-explain", limit=10, window_seconds=3600),
}

PATTERN_RULES: tuple[tuple[str, re.Pattern[str], RateRule], ...] = (
    ("POST", re.compile(r"^/api/v1/missions/[^/]+/join$"), RateRule("mission-join", limit=15, window_seconds=3600)),
    ("POST", re.compile(r"^/api/v1/missions/[^/]+/checkins$"), RateRule("mission-checkin", limit=20, window_seconds=3600)),
    ("POST", re.compile(r"^/api/v1/missions/[^/]+/evidence/upload-url$"), RateRule("evidence-intent", limit=30, window_seconds=3600)),
    ("POST", re.compile(r"^/api/v1/missions/[^/]+/evidence$"), RateRule("evidence-complete", limit=30, window_seconds=3600)),
    ("POST", re.compile(r"^/api/v1/missions/[^/]+/batch-scans$"), RateRule("batch-scan", limit=60, window_seconds=3600)),
)


def _match_rule(method: str, path: str) -> RateRule | None:
    if (method, path) in EXACT_RULES:
        return EXACT_RULES[(method, path)]
    for rule_method, pattern, rule in PATTERN_RULES:
        if method == rule_method and pattern.match(path):
            return rule
    return None


def _client_ip(scope: dict) -> str | None:
    event = scope.get("aws.event")
    if isinstance(event, dict) and event.get("version") == "2.0":
        return event.get("requestContext", {}).get("http", {}).get("sourceIp")
    client = scope.get("client")
    return client[0] if client else None


def _hash_actor(raw: str) -> str:
    # Do not store raw IPs in DynamoDB.
    salt = os.getenv("VAAYA_RATE_LIMIT_SALT", "vaaya-rate-limit")
    return hashlib.sha256(f"{salt}:{raw}".encode("utf-8")).hexdigest()[:32]


def check_and_increment(rule: RateRule, actor_id: str, now_epoch: int | None = None) -> tuple[bool, int]:
    table_name = os.getenv("VAAYA_RATE_LIMITS_TABLE", "").strip()
    if not table_name:
        # Fail closed in Lambda if public-write mode is active; allow in local dev when unset.
        if os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
            raise RuntimeError("VAAYA_RATE_LIMITS_TABLE must be configured in deployed environments.")
        return True, 0

    now = now_epoch if now_epoch is not None else int(time.time())
    window_start = (now // rule.window_seconds) * rule.window_seconds
    expires_at = window_start + rule.window_seconds + 60
    bucket_key = f"{rule.prefix}#{_hash_actor(actor_id)}#{window_start}"

    table = boto3.resource("dynamodb", region_name=os.getenv("AWS_REGION", "ap-south-1")).Table(table_name)
    try:
        table.update_item(
            Key={"bucket_key": bucket_key},
            UpdateExpression="ADD request_count :one SET expires_at = if_not_exists(expires_at, :exp)",
            ConditionExpression="attribute_not_exists(request_count) OR request_count < :limit",
            ExpressionAttributeValues={":one": 1, ":exp": expires_at, ":limit": rule.limit},
        )
        return True, 0
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            retry_after = max(1, (window_start + rule.window_seconds) - now)
            return False, retry_after
        raise


class RateLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            rule = _match_rule(scope["method"], scope["path"])
            if rule is not None:
                ip = _client_ip(scope)
                if not ip:
                    res = JSONResponse({"detail": "Client identity unavailable for rate limiting."}, status_code=503)
                    await res(scope, receive, send)
                    return
                try:
                    allowed, retry_after = check_and_increment(rule, ip)
                except (BotoCoreError, ClientError, RuntimeError):
                    res = JSONResponse({"detail": "Rate limiter unavailable; request rejected."}, status_code=503)
                    await res(scope, receive, send)
                    return
                if not allowed:
                    res = JSONResponse(
                        {"detail": "Too many requests from this network. Please retry later."},
                        status_code=429,
                        headers={"Retry-After": str(retry_after)},
                    )
                    await res(scope, receive, send)
                    return
        await self.app(scope, receive, send)
```

> **Note:** Register `RateLimitMiddleware` inside `backend/app/main.py` *after* `StagingWriteAccessMiddleware` (so CORS headers still wrap 429/503 responses: `app.add_middleware(RateLimitMiddleware)` before `CORSMiddleware` and `StagingWriteAccessMiddleware` in Starlette's reverse-add order).

---

## 2. Completed-Media and Rejected-Media Retention Policy

### Problem addressed

- Before this fix, `infra/aws/community-reports.yaml` only expired `community-reports/incoming/` and `mission-evidence/incoming/` after 1 day.
- Rejected reports left their promoted media in `community-reports/records/...` indefinitely.
- Approved report media and private mission evidence had no automatic S3 retention lifecycle, and there was no deletion/consent-withdrawal path (the explicit purge/withdrawal workflow remains a proposal).

### Suggested CloudFormation Lifecycle Rules (`infra/aws/community-reports.yaml`)

Add tag- and prefix-based retention rules (using `Parameters` so the project owner controls retention days):

```yaml
Parameters:
  RejectedMediaRetentionDays:
    Type: Number
    Default: 7
    MinValue: 1
  ApprovedReportMediaRetentionDays:
    Type: Number
    Default: 180
    MinValue: 30
  MissionEvidenceRetentionDays:
    Type: Number
    Default: 365
    MinValue: 30
```

Under `CommunityMediaBucket.Properties.LifecycleConfiguration.Rules`:

```yaml
          - Id: ExpireRejectedCommunityMedia
            Status: Enabled
            Prefix: community-reports/records/
            TagFilters:
              - Key: vaaya_moderation_status
                Value: rejected
            ExpirationInDays: !Ref RejectedMediaRetentionDays
          - Id: ExpireAgedApprovedCommunityMedia
            Status: Enabled
            Prefix: community-reports/records/
            ExpirationInDays: !Ref ApprovedReportMediaRetentionDays
          - Id: ExpireAgedMissionEvidence
            Status: Enabled
            Prefix: mission-evidence/records/
            ExpirationInDays: !Ref MissionEvidenceRetentionDays
```

Also grant `s3:PutObjectTagging` and `s3:DeleteObject` on `community-reports/records/*` (for explicit deletion/withdrawal) in `CommunityReportsAccessPolicy`, plus `dynamodb:DeleteItem` on `CommunityReportsTable` (or add a TTL attribute `expires_at` on `CommunityReportsTable` so purged `hash-lock#...` locks expire cleanly without granting `DeleteItem`).

### Suggested Cleanup on Report Rejection & Consent Withdrawal (`backend/app/services/report_repository.py` + `media_storage.py`)

When `review_report(..., decision="rejected", ...)` runs:
1. Tag the S3 object with `vaaya_moderation_status=rejected` (so S3 automatically deletes it after `RejectedMediaRetentionDays`, while still keeping it briefly for reviewer audit/appeals).
2. Add a `DELETE /api/v1/review/reports/{report_id}` (or `POST /api/v1/review/reports/{report_id}/purge`) endpoint that:
   - Deletes the S3 object via `discard_media_object(report["object_key"])`.
   - Removes the `hash-lock#...` lock so a withdrawn/purged test upload does not permanently block re-submission, and sets `moderation_status = "withdrawn"` + `media_purged_at = now` on the report item (preserving the audit record without keeping personal media).
3. In `list_public_reports`, filter out or never return items whose `media_purged_at` is set.

```python
def tag_media_moderation(object_key: str, status: str) -> None:
    s3_client().put_object_tagging(
        Bucket=media_bucket(),
        Key=object_key,
        Tagging={"TagSet": [{"Key": "vaaya_moderation_status", "Value": status}]},
    )
```

---

## 3. Verification Checklist

- Test `RateLimitMiddleware` with allowed burst, `N+1` returning `429` + `Retry-After`, spoofed `X-Forwarded-For` ignored, and DynamoDB outage failing closed (`503`).
- Validate updated `infra/aws/community-reports.yaml` with `cfn-lint` and verify `tests/test_deployment_safety.py` is updated to assert the new lifecycle rules intentionally.
