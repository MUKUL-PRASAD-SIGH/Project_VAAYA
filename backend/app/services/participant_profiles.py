import hmac
import os
from datetime import datetime, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Any
from uuid import uuid4

import boto3


class ParticipantProfileStorageNotConfiguredError(RuntimeError):
    pass


class ParticipantProfilePermissionError(RuntimeError):
    pass


def _table():
    table_name = os.getenv("VAAYA_PARTICIPANTS_TABLE", "").strip()
    if not table_name:
        raise ParticipantProfileStorageNotConfiguredError("Pseudonymous participant profiles are not configured.")
    region = os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1"))
    return boto3.resource("dynamodb", region_name=region).Table(table_name)


def create_participant_profile() -> tuple[dict[str, Any], str]:
    table = _table()
    participant_id = str(uuid4())
    token = token_urlsafe(32)
    now = datetime.now(timezone.utc).isoformat()
    record = {
        "participant_id": participant_id,
        "participant_profile_token_hash": sha256(token.encode("utf-8")).hexdigest(),
        "created_at": now,
    }
    table.put_item(Item=record, ConditionExpression="attribute_not_exists(participant_id)")
    return {"participant_id": participant_id, "created_at": now}, token


def get_participant_profile(participant_id: str, token: str) -> dict[str, Any]:
    record = _table().get_item(Key={"participant_id": participant_id}, ConsistentRead=True).get("Item")
    token_hash = sha256(token.encode("utf-8")).hexdigest()
    if record is None or not hmac.compare_digest(record.get("participant_profile_token_hash", ""), token_hash):
        raise ParticipantProfilePermissionError("Participant profile access was not accepted.")
    return record


def public_profile(record: dict[str, Any]) -> dict[str, str]:
    return {"participant_id": record["participant_id"], "created_at": record["created_at"]}
