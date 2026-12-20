from __future__ import annotations

import hashlib
import os
import re
from datetime import datetime, timezone
from typing import Any

import boto3

from app.connectors.common import match_destinations_and_routes
from app.services.status_engine import compute_confidence, compute_freshness

PARSER_VERSION = "traffic_ocr/1.0"
MIN_PROMOTE_CONFIDENCE = 0.90
PROMOTABLE_AUTHORITIES = frozenset({"district_order", "traffic_police", "operator_notice"})

_CORRIDOR_RE = re.compile(
    r"\b(nh-?44|nh-?66|nh-?715|atal\s+tunnel|rohtang|tangmarg|gulmarg|srinagar|dhordo|kaziranga|kohora)\b",
    re.IGNORECASE,
)
_CLOSED_RE = re.compile(r"\b(closed|road\s+closed|traffic\s+suspended|shut|prohibited)\b", re.IGNORECASE)
_RESTRICTED_RE = re.compile(r"\b(restricted|one-?way|single\s+lane|convoy|regulated|advisory)\b", re.IGNORECASE)
_OPEN_RE = re.compile(r"\b(open\s+for\s+traffic|restored|normal\s+traffic)\b", re.IGNORECASE)


def extract_advisory_text(bucket: str, key: str, *, client: Any = None) -> tuple[str, float]:
    textract = client or boto3.client(
        "textract",
        region_name=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1")),
    )
    response = textract.detect_document_text(Document={"S3Object": {"Bucket": bucket, "Name": key}})
    lines = [block for block in response.get("Blocks", []) if block.get("BlockType") == "LINE"]
    if not lines:
        return "", 0.0
    text = "\n".join(line.get("Text", "") for line in lines if line.get("Text"))
    avg_conf = sum(float(line.get("Confidence", 0.0)) for line in lines) / len(lines) / 100.0
    return text, round(max(0.0, min(1.0, avg_conf)), 4)


def classify_ocr_advisory(
    text: str,
    avg_confidence: float,
    *,
    entity_key: str | None = None,
    destination_id: str | None = None,
    source_authority: str = "traffic_police",
    source_url: str,
    raw_evidence_reference: str,
    fetched_at: datetime | None = None,
) -> list[dict[str, Any]]:
    now = fetched_at or datetime.now(timezone.utc)
    if not text.strip():
        return []

    targets: list[tuple[str, str, str | None]]
    if entity_key and destination_id:
        targets = [(entity_key, destination_id, None)]
    else:
        targets = match_destinations_and_routes(text)
    if not targets:
        return []

    has_corridor = bool(_CORRIDOR_RE.search(text))
    promotable = (
        avg_confidence >= MIN_PROMOTE_CONFIDENCE
        and has_corridor
        and source_authority in PROMOTABLE_AUTHORITIES
    )

    if _CLOSED_RE.search(text):
        candidate_status = "closed" if promotable else "unknown"
        evidence_class = "confirmed" if promotable else "unverified_report"
    elif _RESTRICTED_RE.search(text):
        candidate_status = "restricted" if promotable else "unknown"
        evidence_class = "restricted" if promotable else "unverified_report"
    elif _OPEN_RE.search(text) and promotable:
        candidate_status = "open"
        evidence_class = "confirmed"
    else:
        candidate_status = "unknown"
        evidence_class = "unverified_report"

    freshness = compute_freshness(now, now=now)
    confidence = compute_confidence(
        source_authority if promotable else "community_report",
        freshness,
        directness=avg_confidence,
        corroboration=0.9 if promotable else 0.5,
    )
    excerpt = " ".join(text.split())[:220]
    review_note = "" if promotable else " [Requires manual review: confidence or corridor threshold not met]"
    payload_sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()

    events: list[dict[str, Any]] = []
    for resolved_key, resolved_dest, affected_segment in targets:
        event_hash = hashlib.sha256(f"ocr#{raw_evidence_reference}#{resolved_key}".encode("utf-8")).hexdigest()[:20]
        events.append({
            "status_event_id": f"ocr-{event_hash}",
            "entity_key": resolved_key,
            "destination_id": resolved_dest,
            "status": candidate_status,
            "evidence_class": evidence_class,
            "affected_segment": affected_segment,
            "reason": f"OCR advisory notice: {excerpt}{review_note}"[:400],
            "effective_from": now.isoformat(),
            "effective_to": None,
            "source_url": source_url,
            "source_authority": source_authority,
            "source_published_at": now.isoformat(),
            "ingested_at": now.isoformat(),
            "last_checked_at": now.isoformat(),
            "confidence_score": confidence,
            "raw_evidence_reference": raw_evidence_reference,
            "payload_sha256": payload_sha256,
            "parser_version": PARSER_VERSION,
            "extraction_method": "ocr_image",
            "ocr_confidence": round(avg_confidence, 4),
            "requires_manual_review": not promotable,
        })
    return events
