from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

from app.connectors.common import (
    fetch_feed_with_cache,
    match_destinations_and_routes,
    parse_xml_safely,
)
from app.services.status_engine import compute_confidence, compute_freshness, parse_iso_datetime

IMD_RSS_URL = "https://cap-sources.s3.amazonaws.com/in-imd-en/rss.xml"
PARSER_VERSION = "imd_cap_rss/1.0"


def fetch_imd_feed(etag: str | None, last_modified: str | None) -> tuple[bytes | None, dict[str, str]]:
    return fetch_feed_with_cache(IMD_RSS_URL, etag=etag, last_modified=last_modified)


def _child_text(parent: Any, local_name: str) -> str:
    for child in parent:
        tag = child.tag.split("}", 1)[-1]
        if tag == local_name and child.text:
            return child.text.strip()
    return ""


def _parse_rss_datetime(value: str) -> datetime | None:
    if not value:
        return None
    iso = parse_iso_datetime(value)
    if iso is not None:
        return iso
    try:
        parsed = parsedate_to_datetime(value)
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def parse_imd_rss_events(
    xml_bytes: bytes,
    raw_evidence_reference: str,
    *,
    fetched_at: datetime | None = None,
) -> list[dict[str, Any]]:
    now = fetched_at or datetime.now(timezone.utc)
    root = parse_xml_safely(xml_bytes)
    payload_sha256 = hashlib.sha256(xml_bytes).hexdigest()
    items = [element for element in root.iter() if element.tag.split("}", 1)[-1] == "item"]
    events: list[dict[str, Any]] = []

    for item in items:
        title = _child_text(item, "title")
        description = _child_text(item, "description")
        link = _child_text(item, "link") or IMD_RSS_URL
        guid = _child_text(item, "guid") or title or payload_sha256[:16]
        published_at = _parse_rss_datetime(_child_text(item, "pubDate")) or now
        expires_at = _parse_rss_datetime(_child_text(item, "expires") or _child_text(item, "validUntil"))
        if expires_at is not None and expires_at <= now:
            continue

        matched = match_destinations_and_routes(f"{title} {description}")
        if not matched:
            continue

        freshness = compute_freshness(now, now=now)
        confidence = compute_confidence("imd_cap", freshness, directness=0.95, corroboration=0.9)
        reason = f"IMD weather alert: {title or description[:200]}"

        for entity_key, destination_id, affected_segment in matched:
            event_hash = hashlib.sha256(f"imd#{guid}#{entity_key}".encode("utf-8")).hexdigest()[:20]
            events.append({
                "status_event_id": f"imd-{event_hash}",
                "entity_key": entity_key,
                "destination_id": destination_id,
                "status": "at_risk",
                "evidence_class": "risk_alert",
                "affected_segment": affected_segment,
                "reason": reason[:400],
                "effective_from": published_at.isoformat(),
                "effective_to": expires_at.isoformat() if expires_at else None,
                "source_url": link,
                "source_authority": "imd_cap",
                "source_published_at": published_at.isoformat(),
                "ingested_at": now.isoformat(),
                "last_checked_at": now.isoformat(),
                "confidence_score": confidence,
                "raw_evidence_reference": raw_evidence_reference,
                "payload_sha256": payload_sha256,
                "parser_version": PARSER_VERSION,
                "extraction_method": "cap_xml",
            })
    return events
