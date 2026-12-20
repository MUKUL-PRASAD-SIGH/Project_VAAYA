from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from app.connectors.common import (
    fetch_feed_with_cache,
    match_destinations_and_routes,
    parse_xml_safely,
)
from app.services.status_engine import compute_confidence, compute_freshness, parse_iso_datetime

CAP_FEED_URL = "https://sachet.ndma.gov.in/CapFeed"
CAP_NS_URI = "urn:oasis:names:tc:emergency:cap:1.2"
PARSER_VERSION = "sachet_cap/1.0"


def fetch_sachet_feed(etag: str | None, last_modified: str | None) -> tuple[bytes | None, dict[str, str]]:
    return fetch_feed_with_cache(CAP_FEED_URL, etag=etag, last_modified=last_modified)


def _child_text(parent: Any, local_name: str) -> str:
    for child in parent:
        tag = child.tag.split("}", 1)[-1]
        if tag == local_name and child.text:
            return child.text.strip()
    return ""


def _parse_alert_elements(root: Any) -> list[Any]:
    tag = root.tag.split("}", 1)[-1]
    if tag == "alert":
        return [root]
    return [element for element in root.iter() if element.tag.split("}", 1)[-1] == "alert"]


def parse_sachet_cap_events(
    xml_bytes: bytes,
    raw_evidence_reference: str,
    *,
    fetched_at: datetime | None = None,
) -> list[dict[str, Any]]:
    now = fetched_at or datetime.now(timezone.utc)
    root = parse_xml_safely(xml_bytes)
    payload_sha256 = hashlib.sha256(xml_bytes).hexdigest()
    alerts = _parse_alert_elements(root)
    events: list[dict[str, Any]] = []

    for alert in alerts:
        identifier = _child_text(alert, "identifier") or payload_sha256[:16]
        sent_at = parse_iso_datetime(_child_text(alert, "sent")) or now
        sender = _child_text(alert, "sender") or "NDMA SACHET"
        infos = [child for child in alert if child.tag.split("}", 1)[-1] == "info"]
        for info in infos:
            event_name = _child_text(info, "event") or _child_text(info, "headline") or "Official hazard advisory"
            severity = _child_text(info, "severity")
            urgency = _child_text(info, "urgency")
            area_descs = [
                _child_text(area, "areaDesc")
                for area in info
                if area.tag.split("}", 1)[-1] == "area" and _child_text(area, "areaDesc")
            ]
            area_text = "; ".join(area_descs)
            effective_from = parse_iso_datetime(_child_text(info, "effective")) or sent_at
            effective_to = parse_iso_datetime(_child_text(info, "expires"))
            if effective_to is not None and effective_to <= now:
                continue

            headline = _child_text(info, "headline") or event_name
            combined_text = " ".join(part for part in (headline, _child_text(info, "description"), area_text) if part)
            matched = match_destinations_and_routes(combined_text)
            if not matched:
                continue

            freshness = compute_freshness(now, now=now)
            confidence = compute_confidence("ndma_sachet", freshness, directness=0.95, corroboration=0.95)
            source_url = _child_text(info, "web") or CAP_FEED_URL
            reason_suffix = f" ({severity}/{urgency})" if severity or urgency else ""
            reason = f"NDMA SACHET alert: {headline}{reason_suffix}"

            for entity_key, destination_id, affected_segment in matched:
                event_hash = hashlib.sha256(f"sachet#{identifier}#{entity_key}#{headline}".encode("utf-8")).hexdigest()[:20]
                events.append({
                    "status_event_id": f"sachet-{event_hash}",
                    "entity_key": entity_key,
                    "destination_id": destination_id,
                    "status": "at_risk",
                    "evidence_class": "risk_alert",
                    "affected_segment": affected_segment or (area_text[:120] if area_text else None),
                    "reason": reason[:400],
                    "effective_from": effective_from.isoformat(),
                    "effective_to": effective_to.isoformat() if effective_to else None,
                    "source_url": source_url,
                    "source_authority": "ndma_sachet",
                    "source_published_at": sent_at.isoformat(),
                    "ingested_at": now.isoformat(),
                    "last_checked_at": now.isoformat(),
                    "confidence_score": confidence,
                    "raw_evidence_reference": raw_evidence_reference,
                    "payload_sha256": payload_sha256,
                    "parser_version": PARSER_VERSION,
                    "extraction_method": "cap_xml",
                    "sender_label": sender,
                })
    return events
