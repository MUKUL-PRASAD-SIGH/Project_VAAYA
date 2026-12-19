import os
from datetime import datetime, timezone
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from app.services.aws_storage import aws_region


class SourceNotesNotConfiguredError(RuntimeError):
    pass


class SourceNoteConflictError(RuntimeError):
    pass


def _table():
    table_name = os.getenv("VAAYA_SOURCE_NOTES_TABLE", "").strip()
    if not table_name:
        raise SourceNotesNotConfiguredError("The manual source-observation table is not configured.")
    table = boto3.resource("dynamodb", region_name=aws_region()).Table(table_name)
    return table


def create_source_note(record: dict[str, Any]) -> None:
    _table().put_item(Item=record, ConditionExpression="attribute_not_exists(note_id)")


def get_source_note(note_id: str) -> dict[str, Any] | None:
    return _table().get_item(Key={"note_id": note_id}, ConsistentRead=True).get("Item")


def list_public_source_notes(destination_id: str, limit: int) -> list[dict[str, Any]]:
    return _table().query(
        IndexName="destination-source-notes-index",
        KeyConditionExpression=Key("destination_id").eq(destination_id) & Key("destination_status_time").begins_with("approved#"),
        ScanIndexForward=False,
        Limit=limit,
    ).get("Items", [])


def list_pending_source_notes(limit: int) -> list[dict[str, Any]]:
    return _table().query(
        IndexName="source-note-review-index",
        KeyConditionExpression=Key("moderation_status").eq("pending_review"),
        ScanIndexForward=True,
        Limit=limit,
    ).get("Items", [])


def review_source_note(
    note_id: str,
    decision: str,
    reviewer_id: str,
    reason: str | None,
) -> dict[str, Any] | None:
    table = _table()
    current = get_source_note(note_id)
    if current is None:
        return None
    if current.get("submitted_by") == reviewer_id:
        raise SourceNoteConflictError("The source-note author cannot review their own submission.")
    now = datetime.now(timezone.utc).isoformat()
    values = {
        ":decision": decision,
        ":pending": "pending_review",
        ":reviewed_at": now,
        ":reviewer_id": reviewer_id,
        ":destination_status_time": f"{decision}#{now}",
    }
    update_expression = (
        "SET moderation_status = :decision, reviewed_at = :reviewed_at, "
        "reviewed_by = :reviewer_id, destination_status_time = :destination_status_time"
    )
    if reason:
        update_expression += ", review_reason = :reason"
        values[":reason"] = reason
    try:
        response = table.update_item(
            Key={"note_id": note_id},
            UpdateExpression=update_expression,
            ConditionExpression="moderation_status = :pending",
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            raise SourceNoteConflictError("This source observation has already been reviewed.") from error
        raise
    return response.get("Attributes")


def source_curator_token() -> str | None:
    value = os.getenv("VAAYA_SOURCE_CURATOR_TOKEN", "").strip()
    return value or None


def source_curator_identity() -> str | None:
    value = os.getenv("VAAYA_SOURCE_CURATOR_ID", "").strip()
    return value or None
