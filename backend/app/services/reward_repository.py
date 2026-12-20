import logging
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import BotoCoreError, ClientError

from app.services.mission_evidence_repository import list_mission_records
from app.services.mission_repository import get_mission, list_mission_roster
from app.services.demo_voucher_repository import count_demo_voucher_redemptions

logger = logging.getLogger(__name__)


class RewardStorageNotConfiguredError(RuntimeError):
    pass


class RewardConfigurationError(RuntimeError):
    pass


class RewardIssuanceConflictError(RuntimeError):
    pass


def _region() -> str:
    return os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1"))


def _reward_tables():
    ledger_name = os.getenv("VAAYA_REWARD_LEDGER_TABLE", "").strip()
    caps_name = os.getenv("VAAYA_REWARD_MONTHLY_CAPS_TABLE", "").strip()
    if not ledger_name or not caps_name:
        raise RewardStorageNotConfiguredError("The verified reward ledger and monthly cap tables are not configured.")
    resource = boto3.resource("dynamodb", region_name=_region())
    return resource.Table(ledger_name), resource.Table(caps_name), ledger_name, caps_name


def _setting(name: str, default: int, minimum: int = 0) -> int:
    raw = os.getenv(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError as error:
        raise RewardConfigurationError(f"{name} must be a whole number.") from error
    if value < minimum:
        raise RewardConfigurationError(f"{name} must be at least {minimum}.")
    return value


def reward_policy() -> dict[str, int]:
    points = _setting("VAAYA_REWARD_POINTS_PER_MISSION", 10)
    monthly_cap = _setting("VAAYA_REWARD_MONTHLY_CAP", 50)
    xp = _setting("VAAYA_REWARD_XP_PER_MISSION", 25)
    xp_monthly_cap = _setting("VAAYA_REWARD_XP_MONTHLY_CAP", 250)
    return {
        "points_per_mission": points,
        "monthly_points_cap": monthly_cap,
        "xp_per_mission": xp,
        "monthly_xp_cap": xp_monthly_cap,
    }


def _ledger_for_mission(participant_id: str, mission_id: str, ledger_table: Any) -> dict[str, Any] | None:
    ledger_id = f"mission#{mission_id}#participant#{participant_id}"
    return ledger_table.get_item(Key={"ledger_id": ledger_id}, ConsistentRead=True).get("Item")


def _issue_participant_reward(
    mission: dict[str, Any], participant_id: str, policy: dict[str, int], ledger_table: Any, caps_table: Any,
    ledger_table_name: str, caps_table_name: str,
) -> bool:
    ledger_id = f"mission#{mission['mission_id']}#participant#{participant_id}"
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    participant_month_id = f"{participant_id}#{month}"
    serializer = TypeSerializer()

    for _ in range(5):
        if _ledger_for_mission(participant_id, mission["mission_id"], ledger_table) is not None:
            return False
        cap_record = caps_table.get_item(Key={"participant_month_id": participant_month_id}, ConsistentRead=True).get("Item")
        current_points = int(cap_record.get("points_awarded", 0)) if cap_record else 0
        remaining = max(policy["monthly_points_cap"] - current_points, 0)
        points_awarded = min(policy["points_per_mission"], remaining)
        current_xp = int(cap_record.get("xp_awarded", 0)) if cap_record else 0
        xp_remaining = max(policy["monthly_xp_cap"] - current_xp, 0)
        xp_awarded = min(policy["xp_per_mission"], xp_remaining)
        now = datetime.now(timezone.utc).isoformat()
        ledger = {
            "ledger_id": ledger_id,
            "participant_id": participant_id,
            "mission_id": mission["mission_id"],
            "destination_id": mission["destination_id"],
            "ledger_created_at": f"{now}#{ledger_id}",
            "created_at": now,
            "month": month,
            "points_awarded": points_awarded,
            "xp_awarded": xp_awarded,
            "reason": "verified_mission_completion" if points_awarded or xp_awarded else "monthly_reward_caps_reached",
        }
        items: list[dict[str, Any]] = []
        if points_awarded or xp_awarded:
            set_expressions = [
                "#participant_id = :participant_id",
                "#month = :month",
                "#updated_at = :updated_at",
            ]
            cap_conditions = []
            cap_values = {
                ":participant_id": {"S": participant_id},
                ":month": {"S": month},
                ":updated_at": {"S": now},
                ":zero": {"N": "0"},
            }
            if points_awarded:
                set_expressions.append("#points = if_not_exists(#points, :zero) + :points_award")
                cap_conditions.append("attribute_not_exists(#points) OR #points <= :maximum_points_before")
                cap_values[":points_award"] = {"N": str(points_awarded)}
                cap_values[":maximum_points_before"] = {"N": str(policy["monthly_points_cap"] - points_awarded)}
            if xp_awarded:
                set_expressions.append("#xp = if_not_exists(#xp, :zero) + :xp_award")
                cap_conditions.append("attribute_not_exists(#xp) OR #xp <= :maximum_xp_before")
                cap_values[":xp_award"] = {"N": str(xp_awarded)}
                cap_values[":maximum_xp_before"] = {"N": str(policy["monthly_xp_cap"] - xp_awarded)}
            items.append({
                "Update": {
                    "TableName": caps_table_name,
                    "Key": {"participant_month_id": {"S": participant_month_id}},
                    "UpdateExpression": "SET " + ", ".join(set_expressions),
                    "ConditionExpression": " AND ".join(f"({condition})" for condition in cap_conditions),
                    "ExpressionAttributeNames": {
                        "#participant_id": "participant_id",
                        "#month": "month",
                        "#updated_at": "updated_at",
                        "#points": "points_awarded",
                        "#xp": "xp_awarded",
                    },
                    "ExpressionAttributeValues": cap_values,
                }
            })
        items.append({
            "Put": {
                "TableName": ledger_table_name,
                "Item": {key: serializer.serialize(value) for key, value in ledger.items()},
                "ConditionExpression": "attribute_not_exists(ledger_id)",
            }
        })
        try:
            ledger_table.meta.client.transact_write_items(TransactItems=items)
            _increment_impact_points(caps_table, mission["destination_id"], points_awarded)
            return True
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") == "TransactionCanceledException":
                if _ledger_for_mission(participant_id, mission["mission_id"], ledger_table) is not None:
                    return False
                continue
            raise
    raise RewardIssuanceConflictError("The monthly points cap changed repeatedly; reward issuance can be retried.")


def issue_mission_rewards(mission_id: str) -> dict[str, Any]:
    mission = get_mission(mission_id)
    if mission is None:
        raise KeyError(mission_id)
    if mission.get("status") != "approved_complete":
        raise RewardIssuanceConflictError("Rewards can be issued only after independent completion approval.")
    try:
        record_mission_impact(mission_id, mission=mission)
    except (BotoCoreError, ClientError, RewardStorageNotConfiguredError):
        logger.warning("Impact counter update skipped during reward issuance for mission %s", mission_id)
    ledger_table, caps_table, ledger_name, caps_name = _reward_tables()
    policy = reward_policy()
    members = list_mission_roster(mission_id)
    issued = 0
    for member in members:
        participant_id = member.get("participant_id")
        if participant_id:
            issued += _issue_participant_reward(mission, participant_id, policy, ledger_table, caps_table, ledger_name, caps_name)

    missions_name = os.getenv("VAAYA_MISSIONS_TABLE", "").strip()
    if not missions_name:
        raise RewardStorageNotConfiguredError("The mission table is not configured for reward status updates.")
    boto3.resource("dynamodb", region_name=_region()).Table(missions_name).update_item(
        Key={"mission_id": mission_id},
        UpdateExpression="SET reward_issue_status = :complete, updated_at = :now",
        ConditionExpression="#status = :approved",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={":complete": "complete", ":approved": "approved_complete", ":now": datetime.now(timezone.utc).isoformat()},
    )
    return {"reward_issue_status": "complete", "participants_credited": issued}


def _query_all(table: Any, **query: Any) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    response = table.query(**query)
    results.extend(response.get("Items", []))
    while response.get("LastEvaluatedKey"):
        response = table.query(**query, ExclusiveStartKey=response["LastEvaluatedKey"])
        results.extend(response.get("Items", []))
    return results


BADGES = (
    (1, "first-field-day", "First field day", "Completed one independently reviewed mission."),
    (5, "community-regular", "Community regular", "Completed five independently reviewed missions."),
    (10, "place-caretaker", "Place caretaker", "Completed ten independently reviewed missions."),
)


def get_reward_wallet(participant_id: str) -> dict[str, Any]:
    ledger_table, caps_table, _, _ = _reward_tables()
    policy = reward_policy()
    ledger = _query_all(
        ledger_table,
        IndexName="participant-ledger-index",
        KeyConditionExpression=Key("participant_id").eq(participant_id),
        ScanIndexForward=False,
        Limit=100,
    )
    mission_ids = {item["mission_id"] for item in ledger}
    points_balance = sum(int(item.get("points_awarded", 0)) for item in ledger)
    xp_balance = sum(int(item.get("xp_awarded", 0)) for item in ledger)
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    cap_record = caps_table.get_item(Key={"participant_month_id": f"{participant_id}#{month}"}, ConsistentRead=True).get("Item", {})
    earned = int(cap_record.get("points_awarded", 0))
    xp_earned = int(cap_record.get("xp_awarded", 0))
    return {
        "participant_id": participant_id,
        "points_balance": points_balance,
        "xp_balance": xp_balance,
        "verified_mission_count": len(mission_ids),
        "badges": [
            {"id": badge_id, "name": name, "description": description}
            for threshold, badge_id, name, description in BADGES
            if len(mission_ids) >= threshold
        ],
        "current_month": month,
        "current_month_points": earned,
        "monthly_points_cap": policy["monthly_points_cap"],
        "current_month_xp": xp_earned,
        "monthly_xp_cap": policy["monthly_xp_cap"],
        "recent_ledger": [
            {
                "ledger_id": item["ledger_id"],
                "mission_id": item["mission_id"],
                "destination_id": item["destination_id"],
                "created_at": item["created_at"],
                "points_awarded": int(item.get("points_awarded", 0)),
                "xp_awarded": int(item.get("xp_awarded", 0)),
                "reason": item["reason"],
            }
            for item in ledger[:25]
        ],
    }


def _impact_key(destination_id: str) -> str:
    return f"impact#{destination_id}"


def _collect_mission_counts(mission: dict[str, Any]) -> tuple[int, int, int, int, float, bool]:
    mission_id = mission["mission_id"]
    roster = list_mission_roster(mission_id)
    records = list_mission_records(mission_id)
    ev_items = 0
    handovers = 0
    batches = 0
    weight_sum = 0.0
    has_weight = False
    for record in records:
        if record.get("record_type") == "evidence":
            ev_items += 1
        elif record.get("record_type") == "batch" and record.get("status") == "handed_over":
            batches += 1
        elif record.get("record_type") == "handover":
            handovers += 1
            weight = record.get("measured_weight_kg")
            if weight is not None:
                weight_sum += float(weight)
                has_weight = True
    return len(roster), ev_items, handovers, batches, weight_sum, has_weight


def _increment_impact_points(caps_table: Any, destination_id: str, points_awarded: int) -> None:
    if points_awarded <= 0:
        return
    try:
        caps_table.update_item(
            Key={"participant_month_id": _impact_key(destination_id)},
            UpdateExpression="SET updated_at = :now ADD impact_points_awarded :pts",
            ConditionExpression="attribute_exists(counter_version)",
            ExpressionAttributeValues={
                ":now": datetime.now(timezone.utc).isoformat(),
                ":pts": int(points_awarded),
            },
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            logger.info("Impact counter for %s is not initialized; points increment deferred to recomputation.", destination_id)
        else:
            logger.warning("Failed to increment impact points for %s.", destination_id)
    except BotoCoreError:
        logger.warning("Failed to increment impact points for %s.", destination_id)


def increment_demo_voucher_redemption_impact(destination_id: str) -> None:
    caps_name = os.getenv("VAAYA_REWARD_MONTHLY_CAPS_TABLE", "").strip()
    if not caps_name:
        return
    try:
        caps_table = boto3.resource("dynamodb", region_name=_region()).Table(caps_name)
        caps_table.update_item(
            Key={"participant_month_id": _impact_key(destination_id)},
            UpdateExpression="SET updated_at = :now ADD demo_voucher_redemptions :one",
            ConditionExpression="attribute_exists(counter_version)",
            ExpressionAttributeValues={
                ":now": datetime.now(timezone.utc).isoformat(),
                ":one": 1,
            },
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            logger.info(
                "Impact counter for %s is not initialized; demo voucher increment deferred to recomputation.",
                destination_id,
            )
        else:
            logger.warning("Failed to increment demo voucher redemptions for %s.", destination_id)
    except BotoCoreError:
        logger.warning("Failed to increment demo voucher redemptions for %s.", destination_id)


def record_mission_impact(mission_id: str, *, mission: dict[str, Any] | None = None) -> bool:
    current = mission or get_mission(mission_id)
    if current is None or current.get("status") != "approved_complete" or current.get("impact_counted"):
        return False
    _, caps_table, _, caps_name = _reward_tables()
    missions_name = os.getenv("VAAYA_MISSIONS_TABLE", "").strip()
    if not missions_name:
        raise RewardStorageNotConfiguredError("The mission table is not configured for impact counter updates.")

    destination_id = current["destination_id"]
    counter = caps_table.get_item(Key={"participant_month_id": _impact_key(destination_id)}).get("Item")
    if not isinstance(counter, dict) or int(counter.get("counter_version", 0)) < 1:
        return False

    parts, ev_items, handovers, batches, weight_sum, has_weight = _collect_mission_counts(current)
    now = datetime.now(timezone.utc).isoformat()
    add_parts = [
        "approved_missions :one",
        "verified_participations :parts",
        "verified_evidence_items :ev",
        "reviewed_handovers :ho",
        "handed_over_batches :ba",
    ]
    expr_values: dict[str, Any] = {
        ":one": {"N": "1"},
        ":parts": {"N": str(parts)},
        ":ev": {"N": str(ev_items)},
        ":ho": {"N": str(handovers)},
        ":ba": {"N": str(batches)},
        ":now": {"S": now},
    }
    if has_weight:
        add_parts.append("reported_weight_kg :wt")
        expr_values[":wt"] = {"N": str(round(weight_sum, 3))}

    try:
        caps_table.meta.client.transact_write_items(
            TransactItems=[
                {
                    "Update": {
                        "TableName": missions_name,
                        "Key": {"mission_id": {"S": mission_id}},
                        "UpdateExpression": "SET impact_counted = :counted, updated_at = :now",
                        "ConditionExpression": "#status = :approved AND attribute_not_exists(impact_counted)",
                        "ExpressionAttributeNames": {"#status": "status"},
                        "ExpressionAttributeValues": {
                            ":counted": {"BOOL": True},
                            ":approved": {"S": "approved_complete"},
                            ":now": {"S": now},
                        },
                    }
                },
                {
                    "Update": {
                        "TableName": caps_name,
                        "Key": {"participant_month_id": {"S": _impact_key(destination_id)}},
                        "UpdateExpression": "ADD " + ", ".join(add_parts) + " SET updated_at = :now",
                        "ConditionExpression": "attribute_exists(counter_version)",
                        "ExpressionAttributeValues": expr_values,
                    }
                },
            ]
        )
        return True
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "TransactionCanceledException":
            return False
        raise


def _seed_destination_impact_counter(caps_table: Any, summary: dict[str, Any]) -> bool:
    assignments = [
        "counter_version = :version",
        "destination_id = :dest",
        "approved_missions = :am",
        "verified_participations = :vp",
        "verified_evidence_items = :ve",
        "reviewed_handovers = :rh",
        "handed_over_batches = :hb",
        "impact_points_awarded = :pts",
        "demo_voucher_redemptions = :dvr",
        "updated_at = :now",
    ]
    values: dict[str, Any] = {
        ":version": 1,
        ":dest": summary["destination_id"],
        ":am": int(summary["approved_missions"]),
        ":vp": int(summary["verified_participations"]),
        ":ve": int(summary["verified_evidence_items"]),
        ":rh": int(summary["reviewed_handovers"]),
        ":hb": int(summary["handed_over_batches"]),
        ":pts": int(summary["impact_points_awarded"]),
        ":dvr": int(summary["demo_voucher_redemptions"]),
        ":now": summary["as_of"],
    }
    if summary["reported_weight_kg"] is not None:
        assignments.append("reported_weight_kg = :wt")
        values[":wt"] = Decimal(str(summary["reported_weight_kg"]))
    try:
        caps_table.update_item(
            Key={"participant_month_id": _impact_key(summary["destination_id"])},
            UpdateExpression="SET " + ", ".join(assignments),
            ConditionExpression="attribute_not_exists(counter_version)",
            ExpressionAttributeValues=values,
        )
        return True
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return False
        logger.warning("Failed to seed destination impact counter for %s.", summary["destination_id"])
        return False
    except BotoCoreError:
        logger.warning("Failed to seed destination impact counter for %s.", summary["destination_id"])
        return False


def _mark_destination_missions_counted(missions_table: Any, approved_missions: list[dict[str, Any]]) -> bool:
    now = datetime.now(timezone.utc).isoformat()
    for mission in approved_missions:
        mission_id = mission.get("mission_id")
        if not mission_id:
            logger.warning("Destination impact seed skipped: approved mission record is missing mission_id.")
            return False
        try:
            missions_table.update_item(
                Key={"mission_id": mission_id},
                UpdateExpression="SET impact_counted = :counted, updated_at = :now",
                ConditionExpression="attribute_not_exists(impact_counted)",
                ExpressionAttributeValues={":counted": True, ":now": now},
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                continue
            logger.warning("Destination impact seed skipped: could not mark mission %s as counted.", mission_id)
            return False
        except BotoCoreError:
            logger.warning("Destination impact seed skipped: could not mark mission %s as counted.", mission_id)
            return False
    return True


def _recompute_destination_impact(
    destination_id: str,
    ledger_table: Any,
    missions_table: Any,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    approved_missions = _query_all(
        missions_table,
        IndexName="destination-missions-index",
        KeyConditionExpression=(
            Key("destination_id").eq(destination_id)
            & Key("destination_start_time").begins_with("approved_complete#")
        ),
        ScanIndexForward=False,
        Limit=100,
    )

    verified_participations = 0
    verified_evidence_items = 0
    reviewed_handovers = 0
    handed_over_batches = 0
    reported_weight_kg = 0.0
    weights_reported = False
    if approved_missions:
        with ThreadPoolExecutor(max_workers=min(8, len(approved_missions))) as pool:
            for parts, ev_items, handovers, batches, weight_sum, has_weight in pool.map(
                _collect_mission_counts, approved_missions
            ):
                verified_participations += parts
                verified_evidence_items += ev_items
                reviewed_handovers += handovers
                handed_over_batches += batches
                if has_weight:
                    reported_weight_kg += weight_sum
                    weights_reported = True
    ledger = _query_all(
        ledger_table,
        IndexName="destination-ledger-index",
        KeyConditionExpression=Key("destination_id").eq(destination_id),
        ScanIndexForward=False,
        Limit=100,
    )
    summary = {
        "destination_id": destination_id,
        "as_of": datetime.now(timezone.utc).isoformat(),
        "approved_missions": len(approved_missions),
        "verified_participations": verified_participations,
        "verified_evidence_items": verified_evidence_items,
        "reviewed_handovers": reviewed_handovers,
        "handed_over_batches": handed_over_batches,
        "reported_weight_kg": round(reported_weight_kg, 3) if weights_reported else None,
        "impact_points_awarded": sum(int(item.get("points_awarded", 0)) for item in ledger),
        "demo_voucher_redemptions": count_demo_voucher_redemptions(destination_id),
    }
    return summary, approved_missions


def _counter_summary(destination_id: str, counter: dict[str, Any]) -> dict[str, Any]:
    raw_weight = counter.get("reported_weight_kg")
    return {
        "destination_id": destination_id,
        "as_of": datetime.now(timezone.utc).isoformat(),
        "approved_missions": int(counter.get("approved_missions", 0)),
        "verified_participations": int(counter.get("verified_participations", 0)),
        "verified_evidence_items": int(counter.get("verified_evidence_items", 0)),
        "reviewed_handovers": int(counter.get("reviewed_handovers", 0)),
        "handed_over_batches": int(counter.get("handed_over_batches", 0)),
        "reported_weight_kg": round(float(raw_weight), 3) if raw_weight is not None else None,
        "impact_points_awarded": int(counter.get("impact_points_awarded", 0)),
        "demo_voucher_redemptions": int(counter.get("demo_voucher_redemptions", 0)),
    }


def get_destination_impact(destination_id: str) -> dict[str, Any]:
    ledger_table, caps_table, _, _ = _reward_tables()
    mission_name = os.getenv("VAAYA_MISSIONS_TABLE", "").strip()
    if not mission_name:
        raise RewardStorageNotConfiguredError("The mission table is not configured for destination impact totals.")

    counter = caps_table.get_item(
        Key={"participant_month_id": _impact_key(destination_id)}, ConsistentRead=True
    ).get("Item")
    if isinstance(counter, dict) and int(counter.get("counter_version", 0)) >= 1:
        return _counter_summary(destination_id, counter)

    missions_table = boto3.resource("dynamodb", region_name=_region()).Table(mission_name)
    summary, approved_missions = _recompute_destination_impact(destination_id, ledger_table, missions_table)
    if not _mark_destination_missions_counted(missions_table, approved_missions):
        return summary
    if _seed_destination_impact_counter(caps_table, summary):
        return summary
    refreshed = caps_table.get_item(
        Key={"participant_month_id": _impact_key(destination_id)}, ConsistentRead=True
    ).get("Item")
    if isinstance(refreshed, dict) and int(refreshed.get("counter_version", 0)) >= 1:
        return _counter_summary(destination_id, refreshed)
    return summary
