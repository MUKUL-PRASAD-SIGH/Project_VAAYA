import asyncio
import hashlib
import os
import re
import time
from dataclasses import dataclass

from botocore.exceptions import BotoCoreError, ClientError
from starlette.responses import JSONResponse

from app.services.aws_storage import dynamodb_resource


@dataclass(frozen=True)
class RateRule:
    prefix: str
    limit: int
    window_seconds: int


EXACT_RULES: dict[tuple[str, str], RateRule] = {
    ("POST", "/api/v1/media/upload-url"): RateRule("upload-intent", limit=10, window_seconds=3600),
    ("POST", "/api/v1/reports"): RateRule("report-complete", limit=10, window_seconds=3600),
    ("POST", "/api/v1/participants/profile"): RateRule("profile-create", limit=5, window_seconds=3600),
    ("POST", "/api/v1/subscriptions"): RateRule("alert-subscribe", limit=10, window_seconds=3600),
    ("POST", "/api/v1/trip-impact/explanation"): RateRule("bedrock-explain", limit=10, window_seconds=3600),
}

PATTERN_RULES: tuple[tuple[str, re.Pattern[str], RateRule], ...] = (
    ("POST", re.compile(r"^/api/v1/missions/[^/]+/join$"), RateRule("mission-join", limit=15, window_seconds=3600)),
    ("POST", re.compile(r"^/api/v1/missions/[^/]+/checkins$"), RateRule("mission-checkin", limit=20, window_seconds=3600)),
    ("POST", re.compile(r"^/api/v1/missions/[^/]+/evidence/upload-url$"), RateRule("evidence-intent", limit=30, window_seconds=3600)),
    ("POST", re.compile(r"^/api/v1/missions/[^/]+/evidence$"), RateRule("evidence-complete", limit=30, window_seconds=3600)),
    ("POST", re.compile(r"^/api/v1/missions/[^/]+/batch-scans$"), RateRule("batch-scan", limit=60, window_seconds=3600)),
)


def match_rate_rule(method: str, path: str) -> RateRule | None:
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
    salt = os.getenv("VAAYA_RATE_LIMIT_SALT", "vaaya-rate-limit")
    return hashlib.sha256(f"{salt}:{raw}".encode("utf-8")).hexdigest()[:32]


def check_and_increment(rule: RateRule, actor_id: str, now_epoch: int | None = None) -> tuple[bool, int]:
    """Increment the fixed-window DynamoDB counter for an actor and report allowance."""
    table_name = os.getenv("VAAYA_RATE_LIMITS_TABLE", "").strip()
    if not table_name:
        if os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
            raise RuntimeError("VAAYA_RATE_LIMITS_TABLE must be configured in deployed environments.")
        return True, 0

    now = now_epoch if now_epoch is not None else int(time.time())
    window_start = (now // rule.window_seconds) * rule.window_seconds
    expires_at = window_start + rule.window_seconds + 60
    bucket_key = f"{rule.prefix}#{_hash_actor(actor_id)}#{window_start}"

    table = dynamodb_resource().Table(table_name)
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


def _limiter_required() -> bool:
    if os.getenv("VAAYA_RATE_LIMITS_TABLE", "").strip():
        return True
    if not os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        return False
    # Isolated-staging deployments already restrict writes to <=20 exact operator IPs.
    return os.getenv("VAAYA_WRITE_ACCESS_MODE", "").strip() != "isolated-staging"


class RateLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            rule = match_rate_rule(scope["method"], scope["path"])
            if rule is not None and _limiter_required():
                ip = _client_ip(scope)
                if not ip:
                    res = JSONResponse({"detail": "Client identity unavailable for rate limiting."}, status_code=503)
                    await res(scope, receive, send)
                    return
                try:
                    allowed, retry_after = await asyncio.to_thread(check_and_increment, rule, ip)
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
