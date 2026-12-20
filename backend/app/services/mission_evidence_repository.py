import math
import os
from base64 import b64decode
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from secrets import token_hex
from typing import Any
from uuid import uuid4

import boto3
from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError

from app.schemas.mission_evidence import (
    HandoverRequest,
    MissionBatchScanRequest,
    MissionCheckinRequest,
    MissionEvidenceUploadRequest,
)
from app.services.mission_repository import (
    MissionConflictError,
    MissionPermissionError,
    MissionStorageNotConfiguredError,
    get_member,
    get_mission,
    list_mission_roster,
    transition_mission,
)
from app.services.participant_profiles import get_participant_profile


def _record_table() -> tuple[Any, str]:
    table_name = os.getenv("VAAYA_MISSION_RECORDS_TABLE", "").strip()
    if not table_name:
        raise MissionStorageNotConfiguredError("Mission evidence, check-in and handover storage is not configured.")
    resource = boto3.resource("dynamodb", region_name=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1")))
    return resource.Table(table_name), table_name


def _missions_table_name() -> str:
    table_name = os.getenv("VAAYA_MISSIONS_TABLE", "").strip()
    if not table_name:
        raise MissionStorageNotConfiguredError("Mission storage is not configured.")
    return table_name


def _require_mission(mission_id: str) -> dict[str, Any]:
    mission = get_mission(mission_id)
    if mission is None:
        raise KeyError(mission_id)
    return mission


def _require_steward(mission_id: str, organizer_id: str) -> dict[str, Any]:
    mission = _require_mission(mission_id)
    if mission["organizer_id"] != organizer_id:
        raise MissionPermissionError("Only the mission organiser can manage its evidence and handover.")
    return mission


def _require_member(
    mission_id: str,
    member_id: str,
    participant_id: str,
    participant_profile_token: str,
) -> dict[str, Any]:
    member = get_member(member_id)
    if member is None or member.get("mission_id") != mission_id or member.get("participant_id") != participant_id:
        raise MissionPermissionError("Participant access was not accepted for this mission.")
    get_participant_profile(participant_id, participant_profile_token)
    return member


def _mission_window(mission: dict[str, Any]) -> tuple[datetime, datetime]:
    if not mission.get("starts_at") or not mission.get("ends_at"):
        raise MissionConflictError("The approved mission schedule is missing.")
    starts = datetime.fromisoformat(mission["starts_at"])
    ends = datetime.fromisoformat(mission["ends_at"])
    if starts.tzinfo is None or ends.tzinfo is None:
        raise MissionConflictError("The approved schedule must include a timezone.")
    return starts, ends


def _mission_records(mission_id: str) -> list[dict[str, Any]]:
    table, _ = _record_table()
    results: list[dict[str, Any]] = []
    response = table.query(
        IndexName="mission-records-index",
        KeyConditionExpression=Key("mission_id").eq(mission_id),
        ScanIndexForward=True,
        Limit=100,
    )
    results.extend(response.get("Items", []))
    while response.get("LastEvaluatedKey"):
        response = table.query(
            IndexName="mission-records-index",
            KeyConditionExpression=Key("mission_id").eq(mission_id),
            ScanIndexForward=True,
            Limit=100,
            ExclusiveStartKey=response["LastEvaluatedKey"],
        )
        results.extend(response.get("Items", []))
    return results


def list_mission_records(mission_id: str) -> list[dict[str, Any]]:
    return _mission_records(mission_id)


def get_mission_record(record_id: str) -> dict[str, Any] | None:
    table, _ = _record_table()
    return table.get_item(Key={"record_id": record_id}, ConsistentRead=True).get("Item")


def _has_checkin(mission_id: str, member_id: str, checkpoint: str) -> bool:
    return get_mission_record(f"checkin#{member_id}#{checkpoint}") is not None


def record_checkin(mission_id: str, payload: MissionCheckinRequest) -> dict[str, Any]:
    mission = _require_mission(mission_id)
    _require_member(mission_id, payload.member_id, payload.participant_id, payload.participant_profile_token)
    if mission["status"] not in {"active", "handover_pending"}:
        raise MissionConflictError("Check-in is available only for an active mission.")
    starts_at, ends_at = _mission_window(mission)
    now = datetime.now(timezone.utc)
    latest_departure = ends_at + timedelta(hours=24)
    if payload.checkpoint == "arrival" and not (starts_at <= now <= ends_at):
        raise MissionConflictError("Arrival check-in is available during the approved mission window.")
    if payload.checkpoint == "departure" and not (starts_at <= now <= latest_departure):
        raise MissionConflictError("Departure check-in is available during the mission or for 24 hours after it ends.")
    if payload.checkpoint == "departure" and not _has_checkin(mission_id, payload.member_id, "arrival"):
        raise MissionConflictError("Record an arrival check-in before departure.")
    if (
        mission.get("meeting_latitude") is None
        or mission.get("meeting_longitude") is None
        or mission.get("checkin_radius_m") is None
    ):
        raise MissionConflictError("This mission does not have a valid steward check-in area.")
    latitude = float(mission["meeting_latitude"])
    longitude = float(mission["meeting_longitude"])
    earth_radius_m = 6_371_000
    phi1 = math.radians(latitude)
    phi2 = math.radians(payload.latitude)
    delta_phi = math.radians(payload.latitude - latitude)
    delta_lambda = math.radians(payload.longitude - longitude)
    haversine = math.sin(delta_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    distance_m = int(round(2 * earth_radius_m * math.asin(min(1, math.sqrt(haversine)))))
    radius = int(mission["checkin_radius_m"])
    if distance_m > radius + payload.accuracy_m:
        raise MissionConflictError("Your reported location is outside the steward's check-in area. No coordinates were stored.")

    table, _ = _record_table()
    record_id = f"checkin#{payload.member_id}#{payload.checkpoint}"
    record = {
        "record_id": record_id,
        "record_type": "checkin",
        "mission_id": mission_id,
        "mission_created_at": f"{now.isoformat()}#{record_id}",
        "member_id": payload.member_id,
        "checkpoint": payload.checkpoint,
        "recorded_at": now.isoformat(),
        "distance_m": distance_m,
        "accuracy_m": Decimal(str(payload.accuracy_m)),
    }
    try:
        table.put_item(Item=record, ConditionExpression="attribute_not_exists(record_id)")
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            raise MissionConflictError(f"An {payload.checkpoint} check-in is already recorded for this participant.") from error
        raise
    return record


def validate_evidence_upload(mission_id: str, payload: MissionEvidenceUploadRequest) -> dict[str, Any]:
    mission = _require_mission(mission_id)
    _require_member(mission_id, payload.member_id, payload.participant_id, payload.participant_profile_token)
    if mission["status"] not in {"active", "handover_pending", "evidence_changes_requested"}:
        raise MissionConflictError("Evidence upload is closed for this mission.")
    starts_at, ends_at = _mission_window(mission)
    now = datetime.now(timezone.utc)
    if now < starts_at or now > ends_at + timedelta(hours=24):
        raise MissionConflictError("Evidence must be captured during the approved mission or within 24 hours after it ends.")
    if payload.stage == "handover_receipt" and (
        not mission["requires_handover"]
        or mission["status"] not in {"handover_pending", "evidence_changes_requested"}
    ):
        raise MissionConflictError("A handover receipt can be added after the steward records the handover.")
    if not _has_checkin(mission_id, payload.member_id, "arrival"):
        raise MissionConflictError("Record an arrival check-in before adding mission evidence.")
    existing = _mission_records(mission_id)
    stages = {record.get("stage") for record in existing if record.get("record_type") == "evidence"}
    if mission["status"] != "evidence_changes_requested":
        if payload.stage in {"during", "after", "handover_receipt"} and "baseline" not in stages:
            raise MissionConflictError("Capture baseline evidence before later mission stages.")
        if payload.stage in {"after", "handover_receipt"} and "during" not in stages:
            raise MissionConflictError("Capture during-activity evidence before the after or handover stage.")
        if payload.stage == "after" and not _has_checkin(mission_id, payload.member_id, "departure"):
            raise MissionConflictError("Record a departure check-in before adding after evidence.")
    return mission


def ensure_evidence_checksum_available(checksum_sha256: str) -> None:
    checksum_bytes = b64decode(checksum_sha256, validate=True)
    hash_lock_id = f"hash-lock#{sha256(checksum_bytes).hexdigest()}"
    if get_mission_record(hash_lock_id):
        raise MissionConflictError("This media file has already been submitted as mission evidence.")


def create_evidence_record(
    upload: dict[str, Any],
    headline: str,
    notes: str,
    artifact: dict[str, Any],
    evidence_id: str,
    artifact_table_name: str,
    upload_table_name: str,
) -> dict[str, Any]:
    table, _ = _record_table()
    now = datetime.now(timezone.utc).isoformat()
    record_id = f"evidence#{evidence_id}"
    checksum_bytes = b64decode(upload["checksum_sha256"], validate=True)
    hash_lock_id = f"hash-lock#{sha256(checksum_bytes).hexdigest()}"
    evidence = {
        "record_id": record_id,
        "record_type": "evidence",
        "evidence_id": evidence_id,
        "mission_id": upload["mission_id"],
        "mission_created_at": f"{now}#{record_id}",
        "member_id": upload["member_id"],
        "stage": upload["stage"],
        "headline": headline,
        "notes": notes,
        "content_type": upload["content_type"],
        "size_bytes": int(upload["size_bytes"]),
        "checksum_sha256": upload["checksum_sha256"],
        "object_key": artifact["object_key"],
        "received_at": now,
        "device_capture_time": upload.get("device_capture_time"),
        "private_evidence_consent": bool(upload.get("private_evidence_consent")),
        "private_evidence_consent_recorded_at": upload.get("private_evidence_consent_recorded_at"),
    }
    lock = {"record_id": hash_lock_id, "record_type": "evidence_hash_lock", "created_at": now}
    serializer = TypeSerializer()
    transaction = table.meta.client
    try:
        transaction.transact_write_items(
            TransactItems=[
                {
                    "ConditionCheck": {
                        "TableName": _missions_table_name(),
                        "Key": {"mission_id": {"S": upload["mission_id"]}},
                        "ConditionExpression": "#status IN (:active, :handover, :changes)",
                        "ExpressionAttributeNames": {"#status": "status"},
                        "ExpressionAttributeValues": {
                            ":active": {"S": "active"},
                            ":handover": {"S": "handover_pending"},
                            ":changes": {"S": "evidence_changes_requested"},
                        },
                    }
                },
                {
                    "Update": {
                        "TableName": upload_table_name,
                        "Key": {"upload_id": {"S": upload["upload_id"]}},
                        "UpdateExpression": "SET #status = :completed, evidence_id = :evidence_id, completed_at = :completed_at",
                        "ConditionExpression": "#status = :pending AND upload_type = :upload_type AND expires_at >= :now AND mission_id = :mission_id AND member_id = :member_id",
                        "ExpressionAttributeNames": {"#status": "status"},
                        "ExpressionAttributeValues": {
                            ":completed": {"S": "completed"},
                            ":pending": {"S": "pending"},
                            ":upload_type": {"S": "mission_evidence"},
                            ":evidence_id": {"S": evidence_id},
                            ":completed_at": {"S": now},
                            ":now": {"N": str(int(datetime.now(timezone.utc).timestamp()))},
                            ":mission_id": {"S": upload["mission_id"]},
                            ":member_id": {"S": upload["member_id"]},
                        },
                    }
                },
                {
                    "Put": {
                        "TableName": artifact_table_name,
                        "Item": {key: serializer.serialize(value) for key, value in evidence.items()},
                        "ConditionExpression": "attribute_not_exists(record_id)",
                    }
                },
                {
                    "Put": {
                        "TableName": artifact_table_name,
                        "Item": {key: serializer.serialize(value) for key, value in lock.items()},
                        "ConditionExpression": "attribute_not_exists(record_id)",
                    }
                },
            ]
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "TransactionCanceledException":
            if table.get_item(Key={"record_id": hash_lock_id}, ConsistentRead=True).get("Item"):
                raise MissionConflictError("This media file has already been submitted as mission evidence.") from error
            raise MissionConflictError("This evidence upload expired or has already been used.") from error
        raise
    return evidence


def create_batch(mission_id: str, organizer_id: str, material_category: str, label: str | None) -> dict[str, Any]:
    mission = _require_steward(mission_id, organizer_id)
    if not mission["requires_handover"]:
        raise MissionConflictError("This mission template does not collect handover batches.")
    if mission["status"] != "active":
        raise MissionConflictError("Batches can be registered only during an active mission.")
    _, ends_at = _mission_window(mission)
    if datetime.now(timezone.utc) > ends_at + timedelta(hours=24):
        raise MissionConflictError("Collection batches must be recorded during the activity or within 24 hours afterward.")
    current_records = _mission_records(mission_id)
    if not any(record.get("record_type") == "evidence" and record.get("stage") == "baseline" for record in current_records):
        raise MissionConflictError("Capture baseline evidence before labelling collected material.")
    if sum(record.get("record_type") == "batch" for record in current_records) >= 20:
        raise MissionConflictError("A mission can hold at most 20 batches so one reviewed handover can cover all of them.")
    table, table_name = _record_table()
    now = datetime.now(timezone.utc).isoformat()
    batch_id = str(uuid4())
    existing_codes = {item.get("label_code") for item in current_records if item.get("record_type") == "batch"}
    label_code = f"VAAYA-{mission['destination_id'][:3].upper()}-{token_hex(6).upper()}"
    while label_code in existing_codes:
        label_code = f"VAAYA-{mission['destination_id'][:3].upper()}-{token_hex(6).upper()}"
    record_id = f"batch#{batch_id}"
    record = {
        "record_id": record_id,
        "record_type": "batch",
        "batch_id": batch_id,
        "mission_id": mission_id,
        "mission_created_at": f"{now}#{record_id}",
        "label_code": label_code,
        "material_category": material_category,
        "label": label,
        "status": "collected",
        "collected_at": now,
    }
    missions_table_name = _missions_table_name()
    serializer = TypeSerializer()
    try:
        table.meta.client.transact_write_items(
            TransactItems=[
                {
                    "Update": {
                        "TableName": missions_table_name,
                        "Key": {"mission_id": {"S": mission_id}},
                        "UpdateExpression": "ADD batch_count :one",
                        "ConditionExpression": "#status = :active AND organizer_id = :organizer AND (attribute_not_exists(batch_count) OR batch_count < :limit)",
                        "ExpressionAttributeNames": {"#status": "status"},
                        "ExpressionAttributeValues": {
                            ":active": {"S": "active"},
                            ":organizer": {"S": organizer_id},
                            ":one": {"N": "1"},
                            ":limit": {"N": "20"},
                        },
                    }
                },
                {
                    "Put": {
                        "TableName": table_name,
                        "Item": {key: serializer.serialize(value) for key, value in record.items()},
                        "ConditionExpression": "attribute_not_exists(record_id)",
                    }
                },
                {
                    "Put": {
                        "TableName": table_name,
                        "Item": {
                            "record_id": {"S": f"batch-label-lock#{mission_id}#{label_code}"},
                            "record_type": {"S": "batch_label_lock"},
                            "mission_id": {"S": mission_id},
                            "mission_created_at": {"S": f"{now}#batch-label-lock#{label_code}"},
                            "label_code": {"S": label_code},
                        },
                        "ConditionExpression": "attribute_not_exists(record_id)",
                    }
                },
            ]
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "TransactionCanceledException":
            raise MissionConflictError("The mission closed or its 20-batch limit was reached before this label was registered.") from error
        raise
    return record


def record_batch_scan(mission_id: str, payload: MissionBatchScanRequest) -> dict[str, Any]:
    mission = _require_mission(mission_id)
    _require_member(mission_id, payload.member_id, payload.participant_id, payload.participant_profile_token)
    if mission["status"] not in {"active", "handover_pending"}:
        raise MissionConflictError("Batch labels can be scanned only during an active mission.")
    starts_at, ends_at = _mission_window(mission)
    now = datetime.now(timezone.utc)
    if now < starts_at or now > ends_at + timedelta(hours=24):
        raise MissionConflictError("Batch labels can be scanned during the activity or within 24 hours afterward.")
    parts = payload.qr_payload.split(":")
    if len(parts) != 5 or parts[:3] != ["VAAYA", "BATCH", "1"] or parts[3] != mission_id:
        raise MissionConflictError("This QR label is not assigned to the open mission.")
    label_code = parts[4].strip().upper()
    records = _mission_records(mission_id)
    batch = next((record for record in records if record.get("record_type") == "batch" and record.get("label_code") == label_code), None)
    if batch is None:
        raise MissionConflictError("This QR label is not registered on the open mission.")

    table, _ = _record_table()
    record_id = f"batch-scan#{label_code}#{payload.member_id}"
    record = {
        "record_id": record_id,
        "record_type": "batch_scan",
        "mission_id": mission_id,
        "mission_created_at": f"{now.isoformat()}#{record_id}",
        "member_id": payload.member_id,
        "batch_id": batch["batch_id"],
        "label_code": label_code,
        "scanned_at": now.isoformat(),
    }
    try:
        table.put_item(Item=record, ConditionExpression="attribute_not_exists(record_id)")
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            existing = table.get_item(Key={"record_id": record_id}, ConsistentRead=True).get("Item")
            if existing is not None:
                return {**existing, "already_scanned": True}
            raise MissionConflictError("This batch scan was already recorded.") from error
        raise
    return {**record, "already_scanned": False}


def _has_required_evidence(records: list[dict[str, Any]]) -> bool:
    evidence = [record for record in records if record.get("record_type") == "evidence"]
    stages = {record.get("stage") for record in evidence}
    return (
        "baseline" in stages
        and "during" in stages
        and "after" in stages
        and sum(record.get("stage") == "baseline" for record in evidence) >= 2
        and sum(record.get("stage") == "after" for record in evidence) >= 2
    )


def create_handover(mission_id: str, organizer_id: str, payload: HandoverRequest) -> dict[str, Any]:
    mission = _require_steward(mission_id, organizer_id)
    if not mission["requires_handover"] or mission["status"] != "active":
        raise MissionConflictError("Handover can be recorded only for an active mission that requires it.")
    current_records = _mission_records(mission_id)
    if not _has_required_evidence(current_records):
        raise MissionConflictError("Add multiple baseline and after views plus during evidence before handover.")
    existing_batches = [record for record in current_records if record.get("record_type") == "batch"]
    expected_batch_count = int(mission.get("batch_count") if mission.get("batch_count") is not None else len(existing_batches))
    if len(existing_batches) != expected_batch_count:
        raise MissionConflictError("The batch manifest is still syncing. Refresh the records, then retry handover.")
    if not existing_batches or set(payload.batch_ids) != {record["batch_id"] for record in existing_batches}:
        raise MissionConflictError("Include every batch from this mission in the authorised handover record.")
    _, ends_at = _mission_window(mission)
    if datetime.now(timezone.utc) > ends_at + timedelta(hours=24):
        raise MissionConflictError("Handover must be recorded during the activity or within 24 hours afterward.")
    table, table_name = _record_table()
    batches: list[dict[str, Any]] = []
    for batch_id in payload.batch_ids:
        batch = get_mission_record(f"batch#{batch_id}")
        if batch is None or batch.get("mission_id") != mission_id or batch.get("record_type") != "batch":
            raise MissionConflictError("Every handover batch must belong to this mission.")
        if batch.get("status") != "collected":
            raise MissionConflictError("A batch can be handed over only once.")
        batches.append(batch)

    now = datetime.now(timezone.utc).isoformat()
    handover_id = str(uuid4())
    record_id = f"handover#{handover_id}"
    handover = {
        "record_id": record_id,
        "record_type": "handover",
        "handover_id": handover_id,
        "mission_id": mission_id,
        "mission_created_at": f"{now}#{record_id}",
        "partner": mission["handover_partner"],
        "batch_ids": payload.batch_ids,
        "receipt_reference": payload.receipt_reference,
        "measured_weight_kg": payload.measured_weight_kg,
        "recorded_at": now,
        "recorded_by": organizer_id,
    }
    serializer = TypeSerializer()
    actions: list[dict[str, Any]] = [
        {
            "Update": {
                "TableName": _missions_table_name(),
                "Key": {"mission_id": {"S": mission_id}},
                "UpdateExpression": "SET #status = :next, updated_at = :now, destination_start_time = :index_key, handover_id = :handover_id",
                "ConditionExpression": "#status = :active AND organizer_id = :organizer_id AND batch_count = :batch_count",
                "ExpressionAttributeNames": {"#status": "status"},
                "ExpressionAttributeValues": {
                    ":next": {"S": "handover_pending"},
                    ":active": {"S": "active"},
                    ":now": {"S": now},
                    ":index_key": {"S": f"handover_pending#{mission['starts_at']}"},
                    ":handover_id": {"S": handover_id},
                    ":organizer_id": {"S": organizer_id},
                    ":batch_count": {"N": str(expected_batch_count)},
                },
            }
        },
        {
            "Put": {
                "TableName": table_name,
                "Item": {key: serializer.serialize(value) for key, value in handover.items()},
                "ConditionExpression": "attribute_not_exists(record_id)",
            }
        },
    ]
    for batch in batches:
        actions.append({
            "Update": {
                "TableName": table_name,
                "Key": {"record_id": {"S": batch["record_id"]}},
                "UpdateExpression": "SET #status = :handed, handover_id = :handover_id",
                "ConditionExpression": "#status = :collected AND mission_id = :mission_id",
                "ExpressionAttributeNames": {"#status": "status"},
                "ExpressionAttributeValues": {
                    ":handed": {"S": "handed_over"},
                    ":collected": {"S": "collected"},
                    ":handover_id": {"S": handover_id},
                    ":mission_id": {"S": mission_id},
                },
            }
        })
    try:
        table.meta.client.transact_write_items(TransactItems=actions)
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "TransactionCanceledException":
            raise MissionConflictError("The mission or one of its batches changed before handover was recorded.") from error
        raise
    return handover


def submit_mission_evidence(mission_id: str, organizer_id: str) -> dict[str, Any]:
    mission = _require_steward(mission_id, organizer_id)
    if mission["status"] not in {"active", "handover_pending", "evidence_changes_requested"}:
        raise MissionConflictError("This mission cannot be submitted for evidence review in its current state.")
    records = _mission_records(mission_id)
    if not _has_required_evidence(records):
        raise MissionConflictError("Review requires at least two baseline views, during evidence and two after views.")
    members = list_mission_roster(mission_id)
    if len(members) != int(mission.get("participant_count", 0)):
        raise MissionConflictError("The participant roster is still syncing. Refresh it before submitting for review.")
    if not members:
        raise MissionConflictError("At least one registered participant is required before completion review.")
    for member in members:
        if not _has_checkin(mission_id, member["member_id"], "arrival") or not _has_checkin(mission_id, member["member_id"], "departure"):
            raise MissionConflictError("Every registered participant needs an arrival and departure check-in before review.")
    batches = [record for record in records if record.get("record_type") == "batch"]
    expected_batch_count = int(mission.get("batch_count") if mission.get("batch_count") is not None else len(batches))
    if len(batches) != expected_batch_count:
        raise MissionConflictError("The batch manifest is still syncing. Refresh the records before submitting for review.")
    handovers = [record for record in records if record.get("record_type") == "handover"]
    if mission["requires_handover"]:
        if not batches or any(batch.get("status") != "handed_over" for batch in batches) or not handovers:
            raise MissionConflictError("Record an authorised handover for every collected batch before review.")
    return transition_mission(
        mission_id,
        mission["status"],
        "independent_review",
        {"evidence_submitted_at": datetime.now(timezone.utc).isoformat(), "review_reason": None},
        {
            "participant_count": int(mission.get("participant_count", 0)),
            "batch_count": int(mission.get("batch_count", 0) or 0),
        },
        starts_at=mission.get("starts_at"),
    )


def list_missions_for_evidence_review(limit: int) -> list[dict[str, Any]]:
    missions_name = os.getenv("VAAYA_MISSIONS_TABLE", "").strip()
    if not missions_name:
        raise MissionStorageNotConfiguredError("Mission records are not configured.")
    resource = boto3.resource("dynamodb", region_name=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1")))
    return resource.Table(missions_name).query(
        IndexName="mission-review-index",
        KeyConditionExpression=Key("status").eq("independent_review"),
        ScanIndexForward=True,
        Limit=limit,
    ).get("Items", [])


def review_mission_evidence(mission_id: str, decision: str, reviewer_id: str, reason: str | None) -> dict[str, Any]:
    mission = _require_mission(mission_id)
    if mission["organizer_id"] == reviewer_id:
        raise MissionPermissionError("The mission organiser cannot review their own evidence.")
    if mission["status"] != "independent_review":
        raise MissionConflictError("Mission evidence is not waiting for review.")
    status = "approved_complete" if decision == "approve" else "evidence_changes_requested"
    fields: dict[str, Any] = {
        "evidence_reviewed_by": reviewer_id,
        "evidence_reviewed_at": datetime.now(timezone.utc).isoformat(),
    }
    if decision == "approve":
        fields["reward_issue_status"] = "pending"
    if reason:
        fields["review_reason"] = reason
    else:
        fields["review_reason"] = ""
    return transition_mission(mission_id, "independent_review", status, fields, starts_at=mission.get("starts_at"))


def validate_participant(
    mission_id: str,
    member_id: str,
    participant_id: str,
    participant_profile_token: str,
) -> dict[str, Any]:
    return _require_member(mission_id, member_id, participant_id, participant_profile_token)
