import os
from datetime import datetime, timezone
from secrets import token_hex
from typing import Any

import boto3
from boto3.dynamodb.conditions import Attr, Key
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError


class DemoVoucherStorageNotConfiguredError(RuntimeError):
    pass


class DemoVoucherConflictError(RuntimeError):
    pass


DEMO_VOUCHERS = (
    {
        "offer_id": "gulmarg-warm-up",
        "destination_id": "gulmarg",
        "name": "Warm-up stop",
        "description": "Preview a community shop voucher redemption flow for a warm drink stop.",
        "demo_partner_label": "Illustrative Gulmarg demo shop",
        "disclaimer": "Simulated offer only. No real shop, product, discount or cash value is represented.",
    },
    {
        "offer_id": "goa-refill-stop",
        "destination_id": "goa",
        "name": "Refill stop",
        "description": "Preview a community shop voucher redemption flow for a refill stop.",
        "demo_partner_label": "Illustrative Goa demo shop",
        "disclaimer": "Simulated offer only. No real shop, product, discount or cash value is represented.",
    },
    {
        "offer_id": "rann-craft-demo",
        "destination_id": "rann_of_kutch",
        "name": "Local craft stop",
        "description": "Preview a community shop voucher redemption flow for a craft stop.",
        "demo_partner_label": "Illustrative Rann demo shop",
        "disclaimer": "Simulated offer only. No real shop, product, discount or cash value is represented.",
    },
    {
        "offer_id": "kaziranga-tea-stop",
        "destination_id": "kaziranga",
        "name": "Tea stop",
        "description": "Preview a community shop voucher redemption flow for a tea stop.",
        "demo_partner_label": "Illustrative Kaziranga demo shop",
        "disclaimer": "Simulated offer only. No real shop, product, discount or cash value is represented.",
    },
)


def _region() -> str:
    return os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1"))


def _records_table():
    table_name = os.getenv("VAAYA_DEMO_VOUCHER_RECORDS_TABLE", "").strip()
    if not table_name:
        raise DemoVoucherStorageNotConfiguredError("The demo voucher records table is not configured.")
    return boto3.resource("dynamodb", region_name=_region()).Table(table_name), table_name


def _query_all(table: Any, **query: Any) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    response = table.query(**query)
    results.extend(response.get("Items", []))
    while response.get("LastEvaluatedKey"):
        response = table.query(**query, ExclusiveStartKey=response["LastEvaluatedKey"])
        results.extend(response.get("Items", []))
    return results


def list_demo_voucher_offers(destination_id: str | None = None) -> list[dict[str, str]]:
    return [offer.copy() for offer in DEMO_VOUCHERS if destination_id is None or offer["destination_id"] == destination_id]


def _offer(offer_id: str) -> dict[str, str]:
    offer = next((item for item in DEMO_VOUCHERS if item["offer_id"] == offer_id), None)
    if offer is None:
        raise KeyError(offer_id)
    return offer


def _participant_records(table: Any, participant_id: str) -> list[dict[str, Any]]:
    return _query_all(
        table,
        IndexName="participant-voucher-index",
        KeyConditionExpression=Key("participant_id").eq(participant_id),
        ScanIndexForward=False,
    )


def _issue_view(record: dict[str, Any]) -> dict[str, Any]:
    return {key: record.get(key) for key in (
        "record_id", "code", "offer_id", "destination_id", "name", "demo_partner_label", "issued_at", "status", "redeemed_at"
    )} | {"is_demo": True}


def list_participant_demo_vouchers(participant_id: str) -> list[dict[str, Any]]:
    table, _ = _records_table()
    return [
        _issue_view(record)
        for record in _participant_records(table, participant_id)
        if record.get("record_type") == "issue"
    ]


def issue_demo_voucher(participant_id: str, offer_id: str) -> dict[str, Any]:
    offer = _offer(offer_id)
    ledger_name = os.getenv("VAAYA_REWARD_LEDGER_TABLE", "").strip()
    if not ledger_name:
        raise DemoVoucherStorageNotConfiguredError("The verified reward ledger is not configured for voucher eligibility.")
    ledger_table = boto3.resource("dynamodb", region_name=_region()).Table(ledger_name)
    verified_mission = any(
        record.get("mission_id") and record.get("reason") in {"verified_mission_completion", "monthly_reward_caps_reached"}
        for record in _query_all(
            ledger_table,
            IndexName="participant-ledger-index",
            KeyConditionExpression=Key("participant_id").eq(participant_id),
            ScanIndexForward=False,
        )
    )
    if not verified_mission:
        raise DemoVoucherConflictError("Complete an independently reviewed mission before previewing a demo voucher.")

    table, table_name = _records_table()
    claim_id = f"claim#{participant_id}#{offer_id}"
    existing_claim = table.get_item(Key={"record_id": claim_id}, ConsistentRead=True).get("Item")
    if existing_claim is not None:
        existing = table.get_item(Key={"record_id": f"voucher#{existing_claim['code']}"}, ConsistentRead=True).get("Item")
        if existing is not None:
            return _issue_view(existing)

    serializer = TypeSerializer()
    for _ in range(4):
        code = f"VAAYA-DEMO-{offer['destination_id'][:3].upper()}-{token_hex(8).upper()}"
        now = datetime.now(timezone.utc).isoformat()
        issue = {
            "record_id": f"voucher#{code}",
            "record_type": "issue",
            "participant_id": participant_id,
            "destination_id": offer["destination_id"],
            "voucher_created_at": f"{now}#voucher#{code}",
            "code": code,
            "offer_id": offer_id,
            "name": offer["name"],
            "demo_partner_label": offer["demo_partner_label"],
            "issued_at": now,
            "status": "issued",
            "is_demo": True,
        }
        claim = {
            "record_id": claim_id,
            "record_type": "claim",
            "participant_id": participant_id,
            "destination_id": offer["destination_id"],
            "voucher_created_at": f"{now}#{claim_id}",
            "code": code,
            "offer_id": offer_id,
        }
        try:
            table.meta.client.transact_write_items(TransactItems=[
                {"Put": {"TableName": table_name, "Item": {key: serializer.serialize(value) for key, value in issue.items()}, "ConditionExpression": "attribute_not_exists(record_id)"}},
                {"Put": {"TableName": table_name, "Item": {key: serializer.serialize(value) for key, value in claim.items()}, "ConditionExpression": "attribute_not_exists(record_id)"}},
            ])
            return _issue_view(issue)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") != "TransactionCanceledException":
                raise
            existing_claim = table.get_item(Key={"record_id": claim_id}, ConsistentRead=True).get("Item")
            if existing_claim is not None:
                existing = table.get_item(Key={"record_id": f"voucher#{existing_claim['code']}"}, ConsistentRead=True).get("Item")
                if existing is not None:
                    return _issue_view(existing)
            if table.get_item(Key={"record_id": f"voucher#{code}"}, ConsistentRead=True).get("Item"):
                continue
            raise
    raise DemoVoucherConflictError("A demo voucher code could not be registered. Please try again.")


def redeem_demo_voucher(code: str) -> dict[str, Any]:
    normalized = code.strip().upper()
    table, table_name = _records_table()
    issue_id = f"voucher#{normalized}"
    issue = table.get_item(Key={"record_id": issue_id}, ConsistentRead=True).get("Item")
    if issue is None or issue.get("record_type") != "issue":
        raise KeyError(normalized)
    if issue.get("status") == "redeemed":
        return {
            "code": normalized,
            "status": "redeemed",
            "redeemed_at": issue["redeemed_at"],
            "already_redeemed": True,
            "is_demo": True,
        }

    redeemed_at = datetime.now(timezone.utc).isoformat()
    redemption_id = f"redeemed#{normalized}"
    serializer = TypeSerializer()
    event = {
        "record_id": redemption_id,
        "record_type": "redemption",
        "participant_id": issue["participant_id"],
        "destination_id": issue["destination_id"],
        "voucher_created_at": f"{redeemed_at}#{redemption_id}",
        "code": normalized,
        "offer_id": issue["offer_id"],
        "redeemed_at": redeemed_at,
        "is_demo": True,
    }
    try:
        table.meta.client.transact_write_items(TransactItems=[
            {"Update": {
                "TableName": table_name,
                "Key": {"record_id": {"S": issue_id}},
                "UpdateExpression": "SET #status = :redeemed, redeemed_at = :redeemed_at",
                "ConditionExpression": "#status = :issued AND record_type = :record_type",
                "ExpressionAttributeNames": {"#status": "status"},
                "ExpressionAttributeValues": {":redeemed": {"S": "redeemed"}, ":issued": {"S": "issued"}, ":record_type": {"S": "issue"}, ":redeemed_at": {"S": redeemed_at}},
            }},
            {"Put": {
                "TableName": table_name,
                "Item": {key: serializer.serialize(value) for key, value in event.items()},
                "ConditionExpression": "attribute_not_exists(record_id)",
            }},
        ])
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "TransactionCanceledException":
            latest = table.get_item(Key={"record_id": issue_id}, ConsistentRead=True).get("Item")
            if latest and latest.get("status") == "redeemed":
                return {"code": normalized, "status": "redeemed", "redeemed_at": latest["redeemed_at"], "already_redeemed": True, "is_demo": True}
        raise
    from app.services.reward_repository import increment_demo_voucher_redemption_impact

    increment_demo_voucher_redemption_impact(issue["destination_id"])
    return {"code": normalized, "status": "redeemed", "redeemed_at": redeemed_at, "already_redeemed": False, "is_demo": True}


def list_demo_partner_vouchers(destination_id: str) -> list[dict[str, Any]]:
    table, _ = _records_table()
    records = _query_all(
        table,
        IndexName="destination-voucher-index",
        KeyConditionExpression=Key("destination_id").eq(destination_id),
        ScanIndexForward=False,
        Limit=100,
    )
    issues = [record for record in records if record.get("record_type") == "issue"]
    return [{
        key: record.get(key)
        for key in ("code", "offer_id", "destination_id", "name", "demo_partner_label", "issued_at", "status", "redeemed_at")
    } | {"is_demo": True} for record in issues]


def count_demo_voucher_redemptions(destination_id: str) -> int:
    table, _ = _records_table()
    total = 0
    exclusive_start_key: dict[str, Any] | None = None
    while True:
        query: dict[str, Any] = {
            "IndexName": "destination-voucher-index",
            "KeyConditionExpression": Key("destination_id").eq(destination_id),
            "FilterExpression": Attr("record_type").eq("redemption"),
            "Select": "COUNT",
        }
        if exclusive_start_key:
            query["ExclusiveStartKey"] = exclusive_start_key
        response = table.query(**query)
        total += int(response.get("Count", 0))
        exclusive_start_key = response.get("LastEvaluatedKey")
        if not exclusive_start_key:
            break
    return total
