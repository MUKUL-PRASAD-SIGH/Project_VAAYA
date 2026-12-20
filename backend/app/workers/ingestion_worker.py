from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.connectors.common import archive_raw_snapshot
from app.connectors.imd_weather_alerts import (
    IMD_RSS_URL,
    fetch_imd_feed,
    parse_imd_rss_events,
)
from app.connectors.sachet_cap import (
    CAP_FEED_URL,
    fetch_sachet_feed,
    parse_sachet_cap_events,
)
from app.connectors.traffic_ocr import classify_ocr_advisory, extract_advisory_text
from app.services.status_repository import (
    get_source_monitor_state,
    save_ingested_event,
    save_source_monitor_state,
)

logger = logging.getLogger(__name__)


def _region() -> str:
    return os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1"))


def _poll_source(
    source_id: str,
    fetcher: Any,
    parser: Any,
    *,
    bucket: str,
    queue_url: str,
    sqs_client: Any,
    s3_client: Any = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    previous = get_source_monitor_state(source_id)
    try:
        body, meta = fetcher(previous.get("etag"), previous.get("last_modified"))
    except Exception as error:
        save_source_monitor_state(
            source_id,
            status="fetch_error",
            etag=previous.get("etag"),
            last_modified=previous.get("last_modified"),
            content_sha256=previous.get("content_sha256"),
            detail=type(error).__name__,
        )
        logger.warning("Source poll failed for %s: %s", source_id, type(error).__name__)
        return {"source_id": source_id, "status": "fetch_error", "queued": 0}

    if body is None:
        save_source_monitor_state(
            source_id,
            status="not_modified",
            etag=previous.get("etag"),
            last_modified=previous.get("last_modified"),
            content_sha256=previous.get("content_sha256"),
        )
        return {"source_id": source_id, "status": "not_modified", "queued": 0}

    raw_ref = archive_raw_snapshot(
        bucket,
        source_id,
        body,
        content_type=meta.get("content_type", "application/xml"),
        fetched_at=now,
        s3_client=s3_client,
    )
    events = parser(body, raw_ref, fetched_at=now)
    queued = 0
    for event in events:
        sqs_client.send_message(
            QueueUrl=queue_url,
            MessageBody=json.dumps({"kind": "status_event", "event": event}),
        )
        queued += 1

    save_source_monitor_state(
        source_id,
        status="ok",
        etag=meta.get("etag") or previous.get("etag"),
        last_modified=meta.get("last_modified") or previous.get("last_modified"),
        content_sha256=meta.get("sha256"),
        detail=f"queued={queued}",
    )
    return {"source_id": source_id, "status": "ok", "queued": queued, "raw_reference": raw_ref}


def poller_handler(event: dict[str, Any] | None = None, context: Any = None) -> dict[str, Any]:
    bucket = os.getenv("VAAYA_RAW_EVIDENCE_BUCKET", "").strip()
    queue_url = os.getenv("VAAYA_INGESTION_QUEUE_URL", "").strip()
    if not bucket or not queue_url:
        raise RuntimeError("VAAYA_RAW_EVIDENCE_BUCKET and VAAYA_INGESTION_QUEUE_URL must be configured.")
    sqs_client = boto3.client("sqs", region_name=_region())
    s3_client = boto3.client("s3", region_name=_region())

    sources = (
        ("ndma_sachet_cap", fetch_sachet_feed, parse_sachet_cap_events),
        ("imd_cap_rss", fetch_imd_feed, parse_imd_rss_events),
    )
    requested = set((event or {}).get("sources") or ())
    results = []
    for source_id, fetcher, parser in sources:
        if requested and source_id not in requested:
            continue
        results.append(
            _poll_source(
                source_id,
                fetcher,
                parser,
                bucket=bucket,
                queue_url=queue_url,
                sqs_client=sqs_client,
                s3_client=s3_client,
            )
        )
    return {"polled": results, "feed_urls": [CAP_FEED_URL, IMD_RSS_URL]}


def _process_message(payload: dict[str, Any]) -> int:
    kind = payload.get("kind")
    if kind == "status_event":
        event_data = payload["event"]
        return 1 if save_ingested_event(event_data) else 0
    if kind == "ocr_advisory":
        bucket = payload["bucket"]
        key = payload["key"]
        text, avg_confidence = extract_advisory_text(bucket, key)
        raw_ref = f"s3://{bucket}/{key}"
        events = classify_ocr_advisory(
            text,
            avg_confidence,
            entity_key=payload.get("entity_key"),
            destination_id=payload.get("destination_id"),
            source_authority=payload.get("source_authority", "traffic_police"),
            source_url=payload["source_url"],
            raw_evidence_reference=raw_ref,
        )
        saved = 0
        for item in events:
            if save_ingested_event(item):
                saved += 1
        return saved
    raise ValueError(f"Unsupported ingestion message kind: {kind}")


def sqs_worker_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    failures: list[dict[str, str]] = []
    processed = 0
    for record in event.get("Records", []):
        message_id = str(record.get("messageId", ""))
        try:
            payload = json.loads(record["body"])
            processed += _process_message(payload)
        except (KeyError, ValueError, TypeError, json.JSONDecodeError, BotoCoreError, ClientError):
            logger.exception("Ingestion worker failed for message %s", message_id)
            if message_id:
                failures.append({"itemIdentifier": message_id})
    return {"processed_events": processed, "batchItemFailures": failures}
