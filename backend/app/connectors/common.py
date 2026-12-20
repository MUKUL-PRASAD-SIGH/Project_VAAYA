from __future__ import annotations

import hashlib
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import boto3

from app.services.status_engine import CORRIDOR_ROUTES, DESTINATION_KEYWORDS

ALLOWED_FEED_HOSTS = frozenset({
    "sachet.ndma.gov.in",
    "cap-sources.s3.amazonaws.com",
})
MAX_FEED_BYTES = 5 * 1024 * 1024
USER_AGENT = "VAAYA-StatusMonitor/1.0"
_DISALLOWED_XML_PATTERN = re.compile(rb"<!(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


class UnsafeFeedError(ValueError):
    pass


def validate_feed_url(url: str) -> str:
    parsed = urlsplit(url)
    hostname = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or parsed.username or parsed.password or hostname not in ALLOWED_FEED_HOSTS:
        raise UnsafeFeedError(f"Blocked unallowlisted feed URL: {url}")
    return url


class _SafeFeedRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_feed_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_feed_with_cache(
    url: str,
    *,
    etag: str | None = None,
    last_modified: str | None = None,
    timeout: int = 10,
) -> tuple[bytes | None, dict[str, str]]:
    validated = validate_feed_url(url)
    headers = {"User-Agent": USER_AGENT}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    request = Request(validated, headers=headers)
    opener = build_opener(_SafeFeedRedirectHandler())
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(MAX_FEED_BYTES + 1)
            if len(body) > MAX_FEED_BYTES:
                raise UnsafeFeedError("Feed response exceeded maximum allowed payload size.")
            meta = {
                "etag": (response.headers.get("ETag") or "").strip(),
                "last_modified": (response.headers.get("Last-Modified") or "").strip(),
                "content_type": (response.headers.get("Content-Type") or "application/xml").split(";")[0].strip(),
                "sha256": hashlib.sha256(body).hexdigest(),
            }
            return body, meta
    except HTTPError as error:
        if error.code == 304:
            return None, {"not_modified": "true"}
        raise


def parse_xml_safely(xml_bytes: bytes) -> ET.Element:
    if _DISALLOWED_XML_PATTERN.search(xml_bytes[:8192]):
        raise UnsafeFeedError("Rejected XML feed containing DOCTYPE or ENTITY declarations.")
    return ET.fromstring(xml_bytes)


def archive_raw_snapshot(
    bucket: str,
    source_id: str,
    payload: bytes,
    *,
    content_type: str = "application/xml",
    extension: str = "xml",
    fetched_at: datetime | None = None,
    s3_client: Any = None,
) -> str:
    timestamp = (fetched_at or datetime.now(timezone.utc)).strftime("%Y/%m/%d/%H%M%SZ")
    digest = hashlib.sha256(payload).hexdigest()[:12]
    key = f"raw/{source_id}/{timestamp}-{digest}.{extension}"
    client = s3_client or boto3.client(
        "s3",
        region_name=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1")),
    )
    client.put_object(
        Bucket=bucket,
        Key=key,
        Body=payload,
        ContentType=content_type,
        ServerSideEncryption="AES256",
    )
    return f"s3://{bucket}/{key}"


def match_destinations_and_routes(text: str) -> list[tuple[str, str, str | None]]:
    """Return matched `(entity_key, destination_id, affected_segment)` tuples from text."""
    lowered = text.lower()
    matches: list[tuple[str, str, str | None]] = []
    seen_keys: set[str] = set()

    for route_id, meta in CORRIDOR_ROUTES.items():
        if any(keyword in lowered for keyword in meta["keywords"]):
            entity_key = f"route#{route_id}"
            seen_keys.add(entity_key)
            matches.append((entity_key, str(meta["destination_id"]), str(meta["label"])))

    for destination_id, keywords in DESTINATION_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            entity_key = f"destination#{destination_id}"
            if entity_key not in seen_keys:
                seen_keys.add(entity_key)
                matches.append((entity_key, destination_id, None))

    return matches
