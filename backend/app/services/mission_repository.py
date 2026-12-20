import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import NAMESPACE_URL, uuid4, uuid5

import boto3
from boto3.dynamodb.conditions import Attr, Key
from boto3.dynamodb.types import TypeSerializer
from botocore.config import Config
from botocore.exceptions import ClientError

from app.schemas.mission import MissionCreateRequest, MissionTemplate
from app.services.participant_profiles import get_participant_profile


class MissionStorageNotConfiguredError(RuntimeError):
    pass


class MissionConflictError(RuntimeError):
    pass


class MissionPermissionError(RuntimeError):
    pass


def _required_settings() -> tuple[str, str]:
    missions = os.getenv("VAAYA_MISSIONS_TABLE", "").strip()
    members = os.getenv("VAAYA_MISSION_MEMBERS_TABLE", "").strip()
    if not missions or not members:
        raise MissionStorageNotConfiguredError("Mission records and participant roster tables are not configured.")
    return missions, members


def _region() -> str:
    return os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1"))


def _tables():
    missions_name, members_name = _required_settings()
    resource = boto3.resource("dynamodb", region_name=_region())
    return resource.Table(missions_name), resource.Table(members_name), missions_name, members_name


def create_mission(payload: MissionCreateRequest, template: MissionTemplate, organizer_id: str) -> dict[str, Any]:
    missions, _, _, _ = _tables()
    now = datetime.now(timezone.utc).isoformat()
    mission = {
        "mission_id": str(uuid4()),
        "destination_id": payload.destination_id,
        "zone_id": payload.zone_id,
        "template_id": template.id,
        "title": payload.title.strip(),
        "description": payload.description.strip(),
        "mission_type": template.mission_type,
        "requires_handover": template.requires_handover,
        "organizer_id": organizer_id,
        "status": "draft",
        "safety_class": payload.safety_class,
        "public_safety_instructions": payload.public_safety_instructions,
        "steward_safety_plan": payload.steward_safety_plan,
        "permission_status": payload.permission_status,
        "permission_reference": str(payload.permission_reference) if payload.permission_reference else None,
        "handover_partner": payload.handover_partner.strip() if payload.handover_partner else None,
        "meeting_latitude": Decimal(str(payload.meeting_latitude)) if payload.meeting_latitude is not None else None,
        "meeting_longitude": Decimal(str(payload.meeting_longitude)) if payload.meeting_longitude is not None else None,
        "checkin_radius_m": payload.checkin_radius_m,
        "starts_at": payload.starts_at.isoformat() if payload.starts_at else None,
        "ends_at": payload.ends_at.isoformat() if payload.ends_at else None,
        "participant_count": 0,
        "batch_count": 0,
        "created_at": now,
        "updated_at": now,
        "destination_start_time": f"draft#{payload.starts_at.isoformat() if payload.starts_at else now}",
    }
    missions.put_item(Item=mission, ConditionExpression="attribute_not_exists(mission_id)")
    return mission


def get_mission(mission_id: str) -> dict[str, Any] | None:
    missions, _, _, _ = _tables()
    return missions.get_item(Key={"mission_id": mission_id}, ConsistentRead=True).get("Item")


def _parse_aware_utc(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def list_public_missions(destination_id: str, limit: int = 100) -> list[dict[str, Any]]:
    missions, _, _, _ = _tables()
    now = datetime.now(timezone.utc)
    active_items: list[dict[str, Any]] = []
    for status in ("recruiting", "active", "evidence_submitted", "handover_pending"):
        exclusive_start_key: dict[str, Any] | None = None
        while True:
            query: dict[str, Any] = {
                "IndexName": "destination-missions-index",
                "KeyConditionExpression": (
                    Key("destination_id").eq(destination_id)
                    & Key("destination_start_time").begins_with(f"{status}#")
                ),
                "ScanIndexForward": True,
                "Limit": limit,
            }
            if exclusive_start_key:
                query["ExclusiveStartKey"] = exclusive_start_key
            response = missions.query(**query)
            for item in response.get("Items", []):
                ends_at = _parse_aware_utc(item.get("ends_at"))
                if not item.get("ends_at") or (ends_at is not None and ends_at >= now):
                    active_items.append(item)
                    if len(active_items) >= limit:
                        return sorted(active_items[:limit], key=lambda record: record.get("starts_at") or "")
            exclusive_start_key = response.get("LastEvaluatedKey")
            if not exclusive_start_key:
                break
    return sorted(active_items, key=lambda record: record.get("starts_at") or "")


def list_missions_for_review(limit: int) -> list[dict[str, Any]]:
    missions, _, _, _ = _tables()
    return missions.query(
        IndexName="mission-review-index",
        KeyConditionExpression=Key("status").eq("submitted_for_review"),
        ScanIndexForward=True,
        Limit=limit,
    ).get("Items", [])


def list_steward_missions(organizer_id: str) -> list[dict[str, Any]]:
    missions, _, _, _ = _tables()
    return missions.query(
        IndexName="steward-missions-index",
        KeyConditionExpression=Key("organizer_id").eq(organizer_id),
        ScanIndexForward=False,
        Limit=100,
    ).get("Items", [])


def _update_status(
    mission_id: str,
    prior_status: str,
    status: str,
    fields: dict[str, Any],
    conditions: dict[str, Any] | None = None,
    starts_at: str | None = None,
) -> dict[str, Any]:
    missions, _, _, _ = _tables()
    now = datetime.now(timezone.utc).isoformat()
    sort_timestamp = starts_at or fields.get("starts_at") or now
    fields = {**fields, "status": status, "updated_at": now}
    fields["destination_start_time"] = f"{status}#{sort_timestamp}"
    expression_names = {"#prior_status": "status"}
    expression_values: dict[str, Any] = {":prior_status": prior_status}
    condition_parts = ["#prior_status = :prior_status"]
    for index, (key, value) in enumerate((conditions or {}).items()):
        name_key = f"#condition{index}"
        value_key = f":condition{index}"
        expression_names[name_key] = key
        expression_values[value_key] = value
        condition_parts.append(f"{name_key} = {value_key}")
    assignments = []
    for index, (key, value) in enumerate(fields.items()):
        name_key = f"#field{index}"
        value_key = f":value{index}"
        expression_names[name_key] = key
        expression_values[value_key] = value
        assignments.append(f"{name_key} = {value_key}")
    try:
        response = missions.update_item(
            Key={"mission_id": mission_id},
            UpdateExpression="SET " + ", ".join(assignments),
            ConditionExpression=" AND ".join(condition_parts),
            ExpressionAttributeNames=expression_names,
            ExpressionAttributeValues=expression_values,
            ReturnValues="ALL_NEW",
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            raise MissionConflictError("The mission changed state before this action was saved.") from error
        raise
    return response["Attributes"]


def transition_mission(
    mission_id: str,
    prior_status: str,
    status: str,
    fields: dict[str, Any],
    conditions: dict[str, Any] | None = None,
    starts_at: str | None = None,
) -> dict[str, Any]:
    return _update_status(mission_id, prior_status, status, fields, conditions, starts_at=starts_at)


def submit_mission(mission_id: str, organizer_id: str) -> dict[str, Any]:
    mission = get_mission(mission_id)
    if mission is None:
        raise KeyError(mission_id)
    if mission["organizer_id"] != organizer_id:
        raise MissionPermissionError("Only the mission organiser can submit this draft.")
    if mission["permission_status"] != "confirmed" or not mission.get("permission_reference"):
        raise MissionConflictError("Keep this mission in draft until local permission is confirmed and referenced.")
    if mission["safety_class"] == "high" or len(mission.get("steward_safety_plan", "")) < 20:
        raise MissionConflictError("Add a low or moderate safety class and a specific safety plan before review.")
    if not mission.get("starts_at") or not mission.get("ends_at"):
        raise MissionConflictError("Add a scheduled start and end time before review.")
    starts_at = datetime.fromisoformat(mission["starts_at"])
    ends_at = datetime.fromisoformat(mission["ends_at"])
    if starts_at.tzinfo is None or ends_at.tzinfo is None:
        raise MissionConflictError("Mission times must include a timezone.")
    if starts_at <= datetime.now(timezone.utc) or ends_at <= starts_at:
        raise MissionConflictError("Choose a future mission window with an end after its start.")
    if mission.get("meeting_latitude") is None or mission.get("meeting_longitude") is None or not mission.get("checkin_radius_m"):
        raise MissionConflictError("Add a steward-checked meeting point and check-in radius before review.")
    if mission["requires_handover"] and not mission.get("handover_partner"):
        raise MissionConflictError("Cleanup missions need an authorised handover partner before review.")
    return _update_status(mission_id, "draft", "submitted_for_review", {}, starts_at=mission.get("starts_at"))


def review_mission(mission_id: str, decision: str, reviewer_id: str, reason: str | None) -> dict[str, Any]:
    mission = get_mission(mission_id)
    if mission is None:
        raise KeyError(mission_id)
    if mission["organizer_id"] == reviewer_id:
        raise MissionPermissionError("The mission organiser cannot review their own mission.")
    status = "recruiting" if decision == "approve" else "rejected"
    fields = {
        "reviewed_by": reviewer_id,
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
    }
    if reason:
        fields["review_reason"] = reason
    return _update_status(mission_id, "submitted_for_review", status, fields, starts_at=mission.get("starts_at"))


def start_mission(mission_id: str, organizer_id: str) -> dict[str, Any]:
    mission = get_mission(mission_id)
    if mission is None:
        raise KeyError(mission_id)
    if mission["organizer_id"] != organizer_id:
        raise MissionPermissionError("Only the mission organiser can start this mission.")
    starts_at = _parse_aware_utc(mission.get("starts_at"))
    ends_at = _parse_aware_utc(mission.get("ends_at"))
    if starts_at is None or ends_at is None:
        raise MissionConflictError("The approved mission schedule is missing or invalid.")
    now = datetime.now(timezone.utc)
    if now < starts_at or now > ends_at:
        raise MissionConflictError("The mission can start only within its approved schedule.")
    return _update_status(mission_id, "recruiting", "active", {}, starts_at=mission.get("starts_at"))


def join_mission(
    mission_id: str,
    display_name: str | None,
    participant_id: str,
    participant_profile_token: str,
) -> dict[str, Any]:
    missions, members, missions_name, members_name = _tables()
    profile = get_participant_profile(participant_id, participant_profile_token)
    mission = get_mission(mission_id)
    if mission is None:
        raise KeyError(mission_id)
    member_id = str(uuid5(NAMESPACE_URL, f"vaaya:mission:{mission_id}:participant:{profile['participant_id']}"))
    existing = get_member(member_id)
    if existing is not None:
        if existing.get("participant_id") != profile["participant_id"] or existing.get("mission_id") != mission_id:
            raise MissionConflictError("This participant profile already has a different mission membership.")
        return {
            "member_id": member_id,
            "display_name": existing["display_name"],
            "joined_at": existing["joined_at"],
            "already_joined": True,
        }
    if mission["status"] != "recruiting":
        raise MissionConflictError("This mission is not accepting participants.")
    ends_at = _parse_aware_utc(mission.get("ends_at"))
    if ends_at is None or ends_at < datetime.now(timezone.utc):
        raise MissionConflictError("This mission's approved participation window has ended.")

    joined_at = datetime.now(timezone.utc).isoformat()
    member = {
        "member_id": member_id,
        "mission_id": mission_id,
        "participant_id": profile["participant_id"],
        "display_name": display_name.strip() if display_name else f"Participant {member_id[:6]}",
        "joined_at": joined_at,
    }
    serializer = TypeSerializer()
    try:
        missions.meta.client.transact_write_items(
            TransactItems=[
                {
                    "Update": {
                        "TableName": missions_name,
                        "Key": {"mission_id": {"S": mission_id}},
                        "UpdateExpression": "SET updated_at = :now ADD participant_count :one",
                        "ConditionExpression": "#status = :recruiting",
                        "ExpressionAttributeNames": {"#status": "status"},
                        "ExpressionAttributeValues": {":now": {"S": joined_at}, ":one": {"N": "1"}, ":recruiting": {"S": "recruiting"}},
                    }
                },
                {
                    "Put": {
                        "TableName": members_name,
                        "Item": {key: serializer.serialize(value) for key, value in member.items()},
                        "ConditionExpression": "attribute_not_exists(member_id)",
                    }
                },
            ]
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "TransactionCanceledException":
            existing = get_member(member_id)
            if existing is not None and existing.get("participant_id") == profile["participant_id"]:
                return {
                    "member_id": member_id,
                    "display_name": existing["display_name"],
                    "joined_at": existing["joined_at"],
                    "already_joined": True,
                }
            raise MissionConflictError("This mission has closed to new participants.") from error
        raise
    return {
        "member_id": member_id,
        "display_name": member["display_name"],
        "joined_at": joined_at,
        "already_joined": False,
    }


def get_member(member_id: str) -> dict[str, Any] | None:
    _, members, _, _ = _tables()
    return members.get_item(Key={"member_id": member_id}, ConsistentRead=True).get("Item")


def steward_token() -> str | None:
    token = os.getenv("VAAYA_STEWARD_TOKEN", "").strip()
    return token or None


def steward_identity() -> str | None:
    identity = os.getenv("VAAYA_STEWARD_ID", "").strip()
    return identity or None


def list_mission_roster(mission_id: str) -> list[dict[str, Any]]:
    _, members, _, _ = _tables()
    records: list[dict[str, Any]] = []
    response = members.query(
        IndexName="mission-roster-index",
        KeyConditionExpression=Key("mission_id").eq(mission_id),
        ScanIndexForward=True,
        Limit=100,
    )
    records.extend(response.get("Items", []))
    while response.get("LastEvaluatedKey"):
        response = members.query(
            IndexName="mission-roster-index",
            KeyConditionExpression=Key("mission_id").eq(mission_id),
            ScanIndexForward=True,
            Limit=100,
            ExclusiveStartKey=response["LastEvaluatedKey"],
        )
        records.extend(response.get("Items", []))
    return records
