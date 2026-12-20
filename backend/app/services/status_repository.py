from __future__ import annotations

import hashlib
import logging
import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import BotoCoreError, ClientError

from app.schemas.status import AlertSubscriptionRequest
from app.services.status_engine import (
    CORRIDOR_ROUTES,
    is_event_expired,
    is_valid_entity_key,
    parse_iso_datetime,
    resolve_display_status,
)

logger = logging.getLogger(__name__)
PRESIGNED_EVIDENCE_TTL_SECONDS = 300


class StatusStorageNotConfiguredError(RuntimeError):
    pass


class StatusConflictError(RuntimeError):
    pass


def _region() -> str:
    return os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1"))


def _dynamo():
    return boto3.resource("dynamodb", region_name=_region())


def _require_env(name: str, description: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise StatusStorageNotConfiguredError(f"Operational status {description} storage is not configured.")
    return value


def _status_table():
    table_name = _require_env("VAAYA_DESTINATION_STATUS_TABLE", "current-state")
    return _dynamo().Table(table_name)


def _events_table():
    table_name = _require_env("VAAYA_STATUS_EVENTS_TABLE", "events")
    return _dynamo().Table(table_name)


def _subscriptions_table():
    table_name = _require_env("VAAYA_ALERT_SUBSCRIPTIONS_TABLE", "subscriptions")
    return _dynamo().Table(table_name)


def _monitor_state_table():
    table_name = _require_env("VAAYA_SOURCE_MONITOR_STATE_TABLE", "monitor-state")
    return _dynamo().Table(table_name)


def _to_dynamo(value: Any) -> Any:
    if isinstance(value, float):
        return Decimal(str(round(value, 6)))
    if isinstance(value, dict):
        return {k: _to_dynamo(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_to_dynamo(v) for v in value]
    return value


def _event_summary(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "status_event_id": item["status_event_id"],
        "entity_key": item["entity_key"],
        "destination_id": item["destination_id"],
        "status": item["status"],
        "evidence_class": item["evidence_class"],
        "affected_segment": item.get("affected_segment"),
        "reason": item["reason"],
        "source_url": item["source_url"],
        "source_authority": item["source_authority"],
        "confidence_score": float(item.get("confidence_score", 0.0)),
        "extraction_method": item["extraction_method"],
        "parser_version": item.get("parser_version", "1.0"),
        "ingested_at": item["ingested_at"],
        "effective_from": item.get("effective_from"),
        "effective_to": item.get("effective_to"),
    }


def _query_entity_events(
    events_table: Any,
    entity_key: str,
    limit: int = 15,
    *,
    now: datetime | None = None,
    active_only: bool = False,
    max_pages: int = 5,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    exclusive_start_key: dict[str, Any] | None = None
    for _ in range(max_pages):
        query: dict[str, Any] = {
            "IndexName": "entity-events-index",
            "KeyConditionExpression": Key("entity_key").eq(entity_key),
            "ScanIndexForward": False,
            "Limit": limit,
        }
        if exclusive_start_key:
            query["ExclusiveStartKey"] = exclusive_start_key
        response = events_table.query(**query)
        page_items = list(response.get("Items", []))
        if active_only and now is not None:
            results.extend(item for item in page_items if not is_event_expired(item, now))
        else:
            results.extend(page_items)
        if len(results) >= limit:
            break
        exclusive_start_key = response.get("LastEvaluatedKey")
        if not exclusive_start_key:
            break
    return results[:limit]


def get_entity_status(entity_key: str, destination_id: str, label: str) -> dict[str, Any]:
    status_table = _status_table()
    events_table = _events_table()
    now = datetime.now(timezone.utc)

    current = status_table.get_item(Key={"entity_key": entity_key}).get("Item") or {}
    events = _query_entity_events(events_table, entity_key, limit=15, now=now, active_only=True)
    resolved_status, resolved_class, winner = resolve_display_status(events, now=now)
    active_events = [event for event in events if not is_event_expired(event, now)]
    active_alerts_count = sum(
        1
        for event in active_events
        if event.get("status") in {"closed", "restricted", "at_risk"}
    )

    last_checked_raw = (winner or {}).get("last_checked_at") or current.get("last_checked_at")
    last_checked_at = parse_iso_datetime(last_checked_raw)

    if winner is not None:
        return {
            "entity_key": entity_key,
            "destination_id": destination_id,
            "label": label,
            "status": resolved_status,
            "evidence_class": resolved_class,
            "reason": winner["reason"],
            "confidence_score": float(winner.get("confidence_score", 0.0)),
            "last_checked_at": last_checked_at,
            "effective_from": winner.get("effective_from"),
            "effective_to": winner.get("effective_to"),
            "source_url": winner.get("source_url"),
            "source_authority": winner.get("source_authority"),
            "active_alerts_count": active_alerts_count,
            "recent_events": [_event_summary(event) for event in active_events[:10]],
        }

    return {
        "entity_key": entity_key,
        "destination_id": destination_id,
        "label": label,
        "status": "unknown",
        "evidence_class": "unknown_stale",
        "reason": "No current verified operational status advisory is recorded for this destination or corridor.",
        "confidence_score": None,
        "last_checked_at": last_checked_at,
        "effective_from": None,
        "effective_to": None,
        "source_url": None,
        "source_authority": None,
        "active_alerts_count": 0,
        "recent_events": [],
    }


def list_active_alerts(destination_id: str, limit: int = 20) -> list[dict[str, Any]]:
    events_table = _events_table()
    now = datetime.now(timezone.utc)
    entity_keys = [f"destination#{destination_id}"] + [
        f"route#{route_id}"
        for route_id, meta in CORRIDOR_ROUTES.items()
        if meta["destination_id"] == destination_id
    ]
    collected: list[dict[str, Any]] = []
    for entity_key in entity_keys:
        items = _query_entity_events(events_table, entity_key, limit=limit, now=now, active_only=True)
        for item in items:
            if item.get("evidence_class") in {"confirmed", "restricted", "risk_alert", "unverified_report"}:
                collected.append(_event_summary(item))

    collected.sort(key=lambda item: str(item.get("ingested_at", "")), reverse=True)
    return collected[:limit]


def _presign_raw_evidence(raw_reference: str) -> str | None:
    expected_bucket = os.getenv("VAAYA_RAW_EVIDENCE_BUCKET", "").strip()
    if not expected_bucket or not raw_reference.startswith("s3://"):
        return None
    parsed = urlsplit(raw_reference)
    bucket = parsed.netloc
    key = parsed.path.lstrip("/")
    if bucket != expected_bucket or not key or ".." in key.split("/"):
        return None
    try:
        client = boto3.client("s3", region_name=_region())
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=PRESIGNED_EVIDENCE_TTL_SECONDS,
        )
    except (BotoCoreError, ClientError):
        return None


def get_status_evidence(status_event_id: str) -> dict[str, Any] | None:
    events_table = _events_table()
    item = events_table.get_item(Key={"status_event_id": status_event_id}).get("Item")
    if item is None:
        return None
    raw_ref = str(item.get("raw_evidence_reference", ""))
    return {
        **_event_summary(item),
        "raw_evidence_reference": raw_ref,
        "presigned_evidence_url": _presign_raw_evidence(raw_ref),
        "source_published_at": item.get("source_published_at"),
        "last_checked_at": item.get("last_checked_at"),
        "payload_sha256": item.get("payload_sha256"),
    }


def create_alert_subscription(payload: AlertSubscriptionRequest) -> dict[str, Any]:
    if not is_valid_entity_key(payload.entity_key, payload.destination_id):
        raise StatusConflictError("The requested destination or corridor entity key is invalid.")
    table = _subscriptions_table()
    normalized_label = payload.endpoint_label.strip().lower()
    endpoint_hash = hashlib.sha256(normalized_label.encode("utf-8")).hexdigest()
    subscription_id = str(
        uuid5(NAMESPACE_URL, f"vaaya:alert-sub:{payload.entity_key}:{payload.channel}:{endpoint_hash}")
    )
    now = datetime.now(timezone.utc).isoformat()
    record = {
        "subscription_id": subscription_id,
        "entity_key": payload.entity_key,
        "destination_id": payload.destination_id,
        "channel": payload.channel,
        "endpoint_sha256": endpoint_hash,
        "status": "pending_confirmation",
        "created_at": now,
    }
    try:
        table.put_item(Item=record, ConditionExpression="attribute_not_exists(subscription_id)")
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            existing = table.get_item(Key={"subscription_id": subscription_id}).get("Item")
            if existing is not None:
                return {
                    "subscription_id": existing["subscription_id"],
                    "entity_key": existing["entity_key"],
                    "destination_id": existing["destination_id"],
                    "channel": existing["channel"],
                    "status": existing.get("status", "pending_confirmation"),
                    "created_at": existing["created_at"],
                }
        raise
    return {
        "subscription_id": subscription_id,
        "entity_key": payload.entity_key,
        "destination_id": payload.destination_id,
        "channel": payload.channel,
        "status": "pending_confirmation",
        "created_at": now,
    }


def get_source_monitor_state(source_id: str) -> dict[str, Any]:
    table = _monitor_state_table()
    return table.get_item(Key={"source_id": source_id}).get("Item") or {}


def save_source_monitor_state(
    source_id: str,
    *,
    status: str,
    etag: str | None = None,
    last_modified: str | None = None,
    content_sha256: str | None = None,
    detail: str | None = None,
) -> None:
    table = _monitor_state_table()
    now = datetime.now(timezone.utc).isoformat()
    item = _to_dynamo({
        "source_id": source_id,
        "status": status,
        "etag": etag,
        "last_modified": last_modified,
        "content_sha256": content_sha256,
        "detail": detail,
        "last_checked_at": now,
    })
    table.put_item(Item=item)


def _publish_transition_alert(event: dict[str, Any], new_status: str, new_class: str) -> None:
    topic_arn = os.getenv("VAAYA_STATUS_ALERTS_TOPIC_ARN", "").strip()
    if not topic_arn or new_status not in {"closed", "restricted", "at_risk"}:
        return
    try:
        sns = boto3.client("sns", region_name=_region())
        sns.publish(
            TopicArn=topic_arn,
            Subject=f"VAAYA {new_status.upper()}: {event['destination_id']}",
            Message=(
                f"Entity: {event['entity_key']}\n"
                f"Status: {new_status} ({new_class})\n"
                f"Authority: {event['source_authority']}\n"
                f"Reason: {event['reason']}\n"
                f"Source: {event['source_url']}"
            ),
        )
    except (BotoCoreError, ClientError):
        logger.warning("SNS alert publish failed for event %s", event.get("status_event_id"))


def save_ingested_event(event: dict[str, Any]) -> bool:
    events_table = _events_table()
    status_table = _status_table()
    entity_key = event["entity_key"]
    inserted = True

    try:
        events_table.put_item(
            Item=_to_dynamo(event),
            ConditionExpression="attribute_not_exists(status_event_id)",
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            inserted = False
        else:
            raise

    previous = status_table.get_item(Key={"entity_key": entity_key}).get("Item") or {}
    recent_events = _query_entity_events(events_table, entity_key, limit=15)
    resolved_status, resolved_class, winner = resolve_display_status(recent_events)
    now = datetime.now(timezone.utc).isoformat()
    chosen = winner or event

    status_record = _to_dynamo({
        "entity_key": entity_key,
        "destination_id": event["destination_id"],
        "status": resolved_status,
        "evidence_class": resolved_class,
        "reason": chosen["reason"],
        "source_url": chosen["source_url"],
        "source_authority": chosen["source_authority"],
        "confidence_score": chosen.get("confidence_score", 0.0),
        "latest_event_id": chosen.get("status_event_id"),
        "effective_from": chosen.get("effective_from"),
        "effective_to": chosen.get("effective_to"),
        "last_checked_at": now,
    })
    status_table.put_item(Item=status_record)

    transitioned = (
        inserted
        and (
            previous.get("status") != resolved_status
            or previous.get("evidence_class") != resolved_class
        )
    )
    if transitioned:
        _publish_transition_alert(chosen, resolved_status, resolved_class)
    return inserted
