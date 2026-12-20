# Fix 04: DynamoDB Pagination, N+1 Impact Aggregation & Shared Weather Cache

**Priority:** P1 (Reliability, Correctness & Performance)  
**Target files:**
- `backend/app/services/mission_repository.py`
- `backend/app/services/report_repository.py`
- `backend/app/services/reward_repository.py`
- `backend/app/services/demo_voucher_repository.py`
- `backend/app/services/mission_evidence_repository.py`
- `backend/app/services/weather_connector.py`
- `infra/aws/community-reports.yaml`

---

## 1. Fix DynamoDB `Limit` + `FilterExpression` Silent Truncation

### Current Bugs
1. **`backend/app/services/mission_repository.py` (`list_public_missions`, lines 87–103):**
   Queries `destination-missions-index` with `Limit=100` and `FilterExpression=Attr("status").is_in(["recruiting", "active", "evidence_submitted", "handover_pending"])` **without looping on `LastEvaluatedKey`**. Because DynamoDB applies `Limit` *before* `FilterExpression`, once a destination has >100 total missions (`draft`, `rejected`, `approved_complete`), active missions stop appearing on the board.
2. **`backend/app/services/report_repository.py` (`list_public_reports`, lines 140–153):**
   When `zone_id` is passed, `FilterExpression=Attr("zone_id").eq(zone_id)` is combined with `Limit=limit` without pagination—returning fewer than `limit` items or `[]` even when matching approved reports exist.

### Suggested Fix (`list_public_missions` & `list_public_reports`)

Notice that `destination-missions-index` has `RANGE` key `destination_start_time`, which `_update_status()` prefixes with `f"{status}#"`. Instead of scanning through drafts/rejected/completed records with a `FilterExpression`, query the 4 active statuses directly with `KeyConditionExpression` (`begins_with(f"{status}#")`), and paginate `LastEvaluatedKey` on `list_public_reports` when `zone_id` is supplied:

```python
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
                if not item.get("ends_at") or datetime.fromisoformat(item["ends_at"]) >= now:
                    active_items.append(item)
                    if len(active_items) >= limit:
                        return active_items[:limit]
            exclusive_start_key = response.get("LastEvaluatedKey")
            if not exclusive_start_key:
                break
    return active_items
```

Apply the `LastEvaluatedKey` loop in `list_public_reports(destination_id, zone_id, limit)` when `zone_id` is supplied, stopping as soon as `len(results) >= limit`.

*(Longer-term index optimization: store `destination_zone_status_time = f"{zone_id}#approved#{received_at}"` in a GSI so zone-filtered feed queries do not need `FilterExpression` at all.)*

---

## 2. Eliminate N+1 Queries in `get_destination_impact` (Prevent 28s Lambda Timeouts)

### Current Problem
In `backend/app/services/reward_repository.py` (`get_destination_impact`, lines 252–303):
- Fetches all `approved_complete` missions in the destination, then for **each mission** calls `list_mission_roster(mission_id)` and `list_mission_records(mission_id)`.
- Fetches all ledger items via `destination-ledger-index`.
- Calls `count_demo_voucher_redemptions(destination_id)` (`demo_voucher_repository.py` lines 256–264), which queries **every** voucher record (`issue`, `claim`, `redemption`) for that destination.

With 50 completed missions and 1,000 vouchers, a single public `GET /api/v1/destinations/{id}/impact` triggers 100+ sequential DynamoDB round trips and will hit Lambda's 28-second timeout.

### Suggested Fix: Pre-Aggregated Destination Counters + Short TTL Cache

1. Store one summary item per destination in `RewardMonthlyCapsTable` (or a dedicated `DestinationImpactCountersTable`) keyed by `destination_impact#{destination_id}`:
   - Update counters atomically (`ADD`) when:
     - `review_mission_evidence` transitions a mission to `approved_complete` (record mission counts: `+1 approved_missions`, `+participants`, `+evidence`, `+handovers`, `+batches`, `+weight_kg` using an idempotency flag `impact_counted = true` on the mission item inside a `transact_write_items` call).
     - `issue_mission_rewards` credits points (`+points_awarded`).
     - `redeem_demo_voucher` records a redemption (`+1 demo_voucher_redemptions`).
2. Keep a fast 60-second in-memory/DynamoDB cache in front of `get_destination_impact` as an immediate zero-schema stopgap.

```python
# Atomic increment snippet when mission completion is approved
# Only add reported_weight_kg when at least one handover reported weight,
# so ImpactDashboard preserves "No handover weight has been recorded." (null) otherwise.
add_parts = [
    "approved_missions :one",
    "verified_participations :parts",
    "verified_evidence_items :ev",
    "reviewed_handovers :ho",
    "handed_over_batches :ba",
]
expr_values: dict[str, Any] = {
    ":one": 1,
    ":parts": len(members),
    ":ev": evidence_count,
    ":ho": len(handovers),
    ":ba": handed_over_batch_count,
    ":now": now,
}
if weights_reported:
    add_parts.append("reported_weight_kg :wt")
    expr_values[":wt"] = Decimal(str(round(total_weight_kg, 3)))

caps_table.update_item(
    Key={"participant_month_id": f"impact#{mission['destination_id']}"},
    UpdateExpression="ADD " + ", ".join(add_parts) + " SET updated_at = :now",
    ExpressionAttributeValues=expr_values,
)
```

---

## 3. Null-Guard `record_checkin` Coordinates (`mission_evidence_repository.py`)

### Current Bug
In `backend/app/services/mission_evidence_repository.py` (lines 128–137):

```python
    latitude = float(mission["meeting_latitude"])
    longitude = float(mission["meeting_longitude"])
    ...
    radius = int(mission["checkin_radius_m"])
```

If any mission record lacks `meeting_latitude`, `meeting_longitude`, or `checkin_radius_m` (e.g., an older or manually edited record), `float(None)` raises an unhandled `TypeError` (HTTP 500) instead of a clean `409 Conflict`.

### Suggested Fix

```python
    if (
        mission.get("meeting_latitude") is None
        or mission.get("meeting_longitude") is None
        or mission.get("checkin_radius_m") is None
    ):
        raise MissionConflictError("This mission does not have a valid steward check-in area.")
    latitude = float(mission["meeting_latitude"])
    longitude = float(mission["meeting_longitude"])
    radius = int(mission["checkin_radius_m"])
```

---

## 4. Back Open-Meteo Cache with DynamoDB (`weather_connector.py`)

### Current Limitation
`backend/app/services/weather_connector.py` (lines 29–31) keeps `_cache` in Python process memory. On AWS Lambda:
- Every cold start or concurrent container misses the cache and hits `api.open-meteo.com` directly.
- If Open-Meteo fails on a fresh container, `_cache.get(destination.id)` is `None`, so it returns `unavailable` even if another container had a recent response for `stale` fallback.

### Suggested Fix
Use a dedicated TTL-enabled `WeatherCacheTable` (for example provisioned by `community-reports.yaml`) with key `entity_key` (`weather#{destination_id}`) so weather cache rows do not share `DestinationStatusTable` or pollute its status index:

```python
def _read_shared_cache(destination_id: str) -> CachedWeather | None:
    table_name = os.getenv("VAAYA_WEATHER_CACHE_TABLE", "").strip()
    if not table_name:
        return None
    item = dynamodb_resource().Table(table_name).get_item(
        Key={"entity_key": f"weather#{destination_id}"}
    ).get("Item")
    if not item or "payload" not in item or "fetched_at" not in item:
        return None
    return CachedWeather(
        payload=json.loads(item["payload"]),
        fetched_at=datetime.fromisoformat(item["fetched_at"]),
    )


def _write_shared_cache(destination_id: str, cached: CachedWeather) -> None:
    table_name = os.getenv("VAAYA_WEATHER_CACHE_TABLE", "").strip()
    if not table_name:
        return
    dynamodb_resource().Table(table_name).put_item(
        Item={
            "entity_key": f"weather#{destination_id}",
            "fetched_at": cached.fetched_at.isoformat(),
            "expires_at": int(cached.fetched_at.timestamp()) + 7 * 86400,
            "payload": json.dumps(cached.payload),
        }
    )
```

In `get_destination_weather()`, check L1 `_cache` → L2 DynamoDB cache before calling `_fetch(destination)`, and fall back to L2 on upstream failure to serve `stale` reliably across cold starts.
