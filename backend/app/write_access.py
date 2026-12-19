import ipaddress
import os
from datetime import datetime, timedelta, timezone

from starlette.responses import JSONResponse


def _now() -> datetime:
    return datetime.now(timezone.utc)


def write_access_status(scope: dict) -> int | None:
    if scope["type"] != "http" or scope["method"] in {"GET", "HEAD", "OPTIONS"}:
        return None
    event = scope.get("aws.event")
    deployed = bool(os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("VAAYA_API_ID") or event is not None)
    mode = os.getenv("VAAYA_WRITE_ACCESS_MODE", "")
    if not deployed and not mode:
        return None
    if mode != "isolated-staging":
        return 503
    try:
        approved_at = datetime.fromisoformat(os.environ["VAAYA_STAGING_WRITE_APPROVED_AT"])
        if approved_at.tzinfo is None or not timedelta(0) <= _now() - approved_at < timedelta(hours=24):
            return 503
        allowed = {ipaddress.ip_address(value.strip()) for value in os.environ["VAAYA_STAGING_WRITE_SOURCE_IPS"].split(",")}
        if not allowed or len(allowed) > 20:
            return 503
        expected_api = os.environ["VAAYA_API_ID"].strip()
        if not expected_api or not isinstance(event, dict) or event.get("version") != "2.0":
            return 503
        context = event["requestContext"]
        if context["apiId"] != expected_api or context["http"]["method"] != scope["method"]:
            return 503
        source = ipaddress.ip_address(context["http"]["sourceIp"])
    except (KeyError, TypeError, ValueError, AttributeError):
        return 503
    return None if source in allowed else 403


class StagingWriteAccessMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        status = write_access_status(scope)
        if status is not None:
            message = "Writes are restricted to approved staging operators." if status == 403 else "Write workflows are disabled or staging approval has expired."
            response = JSONResponse({"detail": message}, status_code=status)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
