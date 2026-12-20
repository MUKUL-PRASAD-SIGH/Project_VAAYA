import os
from base64 import b64decode
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from typing import Any

from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError

from app.services.aws_storage import dynamodb_resource, require_report_storage


class DuplicateReportError(RuntimeError):
    pass


class UploadSessionConflictError(RuntimeError):
    pass


def _tables():
    _, reports_table_name, uploads_table_name = require_report_storage()
    resource = dynamodb_resource()
    return (
        resource.Table(reports_table_name),
        resource.Table(uploads_table_name),
        reports_table_name,
        uploads_table_name,
    )


def create_upload_session(record: dict[str, Any]) -> None:
    _, uploads, _, _ = _tables()
    uploads.put_item(Item=record, ConditionExpression="attribute_not_exists(upload_id)")


def get_upload_session(upload_id: str) -> dict[str, Any] | None:
    _, uploads, _, _ = _tables()
    response = uploads.get_item(Key={"upload_id": upload_id}, ConsistentRead=True)
    return response.get("Item")


def _serialize(item: dict[str, Any]) -> dict[str, Any]:
    serializer = TypeSerializer()
    return {key: serializer.serialize(value) for key, value in item.items()}


def complete_report_transaction(upload: dict[str, Any], report: dict[str, Any]) -> None:
    reports, _, reports_table_name, uploads_table_name = _tables()
    client = reports.meta.client
    checksum = b64decode(upload["checksum_sha256"], validate=True)
    dedupe_key = f"hash-lock#{sha256(checksum).hexdigest()}"
    dedupe_record = {
        "report_id": dedupe_key,
        "record_type": "content_hash_lock",
        "created_at": report["received_at"],
    }
    now = int(datetime.now(timezone.utc).timestamp())

    try:
        client.transact_write_items(
            TransactItems=[
                {
                    "Update": {
                        "TableName": uploads_table_name,
                        "Key": {"upload_id": {"S": upload["upload_id"]}},
                        "UpdateExpression": "SET #status = :completed, report_id = :report_id, completed_at = :completed_at",
                        "ConditionExpression": "#status = :pending AND expires_at >= :now",
                        "ExpressionAttributeNames": {"#status": "status"},
                        "ExpressionAttributeValues": {
                            ":completed": {"S": "completed"},
                            ":pending": {"S": "pending"},
                            ":report_id": {"S": report["report_id"]},
                            ":completed_at": {"S": report["received_at"]},
                            ":now": {"N": str(now)},
                        },
                    }
                },
                {
                    "Put": {
                        "TableName": reports_table_name,
                        "Item": _serialize(report),
                        "ConditionExpression": "attribute_not_exists(report_id)",
                    }
                },
                {
                    "Put": {
                        "TableName": reports_table_name,
                        "Item": _serialize(dedupe_record),
                        "ConditionExpression": "attribute_not_exists(report_id)",
                    }
                },
            ]
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") != "TransactionCanceledException":
            raise
        existing = reports.get_item(Key={"report_id": dedupe_key}, ConsistentRead=True).get("Item")
        if existing:
            raise DuplicateReportError("This media file has already been submitted.") from error
        raise UploadSessionConflictError("This upload has expired or has already been used.") from error


def get_report(report_id: str) -> dict[str, Any] | None:
    reports, _, _, _ = _tables()
    return reports.get_item(Key={"report_id": report_id}, ConsistentRead=True).get("Item")


def update_moderation_assist(report_id: str, assist: dict[str, Any]) -> dict[str, Any] | None:
    reports, _, _, _ = _tables()
    labels = [
        {
            **label,
            "confidence": Decimal(str(label.get("confidence", 0))),
        }
        for label in assist.get("labels", [])
    ]
    response = reports.update_item(
        Key={"report_id": report_id},
        UpdateExpression=(
            "SET moderation_assist_status = :status, moderation_assist_labels = :labels, "
            "moderation_assist_updated_at = :updated_at"
            + (", moderation_assist_model_version = :model_version" if assist.get("model_version") else "")
            + (", moderation_job_id = :job_id" if assist.get("job_id") else "")
        ),
        ExpressionAttributeValues={
            ":status": assist["status"],
            ":labels": labels,
            ":updated_at": datetime.now(timezone.utc).isoformat(),
            **({":model_version": assist["model_version"]} if assist.get("model_version") else {}),
            **({":job_id": assist["job_id"]} if assist.get("job_id") else {}),
        },
        ReturnValues="ALL_NEW",
    )
    return response.get("Attributes")


def list_public_reports(destination_id: str, zone_id: str | None, limit: int) -> list[dict[str, Any]]:
    from boto3.dynamodb.conditions import Attr

    reports, _, _, _ = _tables()
    key_condition = Key("destination_id").eq(destination_id) & Key("destination_status_time").begins_with("approved#")
    items: list[dict[str, Any]] = []
    exclusive_start_key: dict[str, Any] | None = None

    for _ in range(20):
        options: dict[str, Any] = {
            "IndexName": "destination-feed-index",
            "KeyConditionExpression": key_condition,
            "ScanIndexForward": False,
            "Limit": limit,
        }
        if zone_id:
            options["FilterExpression"] = Attr("zone_id").eq(zone_id)
        if exclusive_start_key:
            options["ExclusiveStartKey"] = exclusive_start_key
        response = reports.query(**options)
        items.extend(response.get("Items", []))
        if len(items) >= limit or not zone_id:
            break
        exclusive_start_key = response.get("LastEvaluatedKey")
        if not exclusive_start_key:
            break

    return items[:limit]


def list_pending_reports(limit: int) -> list[dict[str, Any]]:
    reports, _, _, _ = _tables()
    return reports.query(
        IndexName="moderation-queue-index",
        KeyConditionExpression=Key("moderation_status").eq("pending_review"),
        ScanIndexForward=True,
        Limit=limit,
    ).get("Items", [])


def review_report(
    report_id: str,
    decision: str,
    reviewer_id: str,
    reason: str | None,
) -> dict[str, Any] | None:
    reports, _, _, _ = _tables()
    now = datetime.now(timezone.utc).isoformat()
    update_expression = (
        "SET moderation_status = :decision, trust_status = :trust, reviewed_at = :reviewed_at, "
        "reviewed_by = :reviewer_id, destination_status_time = :destination_status_time"
    )
    values = {
        ":decision": decision,
        ":pending": "pending_review",
        ":trust": "steward_verified" if decision == "approved" else "rejected",
        ":reviewed_at": now,
        ":reviewer_id": reviewer_id,
        ":destination_status_time": "",
    }
    current = get_report(report_id)
    if current is None or current.get("record_type") == "content_hash_lock" or "received_at" not in current:
        return None
    values[":destination_status_time"] = f"{decision}#{current['received_at']}"
    if reason:
        update_expression += ", review_reason = :reason"
        values[":reason"] = reason
    try:
        response = reports.update_item(
            Key={"report_id": report_id},
            UpdateExpression=update_expression,
            ConditionExpression="moderation_status = :pending",
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            raise UploadSessionConflictError("This report has already been reviewed.") from error
        raise
    return response.get("Attributes")


def reviewer_token() -> str | None:
    token = os.getenv("VAAYA_REVIEWER_TOKEN", "").strip()
    return token or None


def reviewer_identity() -> str | None:
    identity = os.getenv("VAAYA_REVIEWER_ID", "").strip()
    return identity or None
