# DATA_MODEL.md — VAAYA Four-Destination Entities and Event Contracts

All core entities are destination-scoped. `destination_id` is one of `gulmarg`, `goa`, `rann_of_kutch` or `kaziranga`. The same reports, mission lifecycle, trust engine, reward ledger and impact components work across all four. The video demonstrates the complete workflow in Goa.

## 1. Destination

```json
{
  "destination_id": "goa",
  "name": "Goa",
  "region": "Goa, India",
  "destination_type": ["coastal", "culture", "nightlife", "nature"],
  "season_tags": ["winter_escape", "beach_season", "festival_season"],
  "hero_image_ref": "curated-image-reference",
  "source_registry_ids": ["open-meteo", "osm", "goa-tourism-events"],
  "coverage_status": "mvp_supported",
  "demo_focus": true,
  "last_reviewed_at": "ISO-8601"
}
```

The other destination IDs are `gulmarg`, `rann_of_kutch` and `kaziranga`. Only Goa is marked `demo_focus: true`; this flag controls the video/story highlight, not feature availability.

## 2. Zone and place

```json
{
  "zone_id": "goa-north-beach-belt",
  "destination_id": "goa",
  "name": "North Beach Belt",
  "aliases": ["Candolim", "Calangute", "Baga"],
  "public_center": {"lat": 15.53, "lon": 73.76},
  "geometry_source": "OpenStreetMap / curated",
  "last_verified_at": "ISO-8601",
  "status": "active"
}
```

```json
{
  "id": "goa-anjuna-beach",
  "destination_id": "goa",
  "zone_id": "goa-anjuna-vagator",
  "name": "Anjuna Beach",
  "category": "Beach",
  "source_ids": ["goa_tourist_directory"],
  "osm_feature_id": null,
  "osm_feature_ids": [],
  "osm_reference_url": null,
  "geography_status": "official_name_reference_pending_osm_match",
  "checked_at": "2026-12-19"
}
```

Place names link to official tourism sources. Exact OSM features and coordinates must be matched before rendering place pins. The UI links to an OSM name search for pending records; cross-referenced candidate IDs open the OSM object but remain visibly unverified. Destination-level weather points are stored separately and never used as place pins.

## 3. Source fact

```json
{
  "fact_id": "uuid",
  "destination_id": "goa",
  "zone_id": "goa-north-beach-belt",
  "place_id": null,
  "category": "weather | event | transport_schedule | official_guidance | operational_notice | community_observation",
  "value": {},
  "source_id": "open-meteo-forecast",
  "source_url": "https://open-meteo.com/",
  "source_type": "public_api | official_page | public_dataset | partner | community",
  "published_at": null,
  "observed_at": "ISO-8601",
  "valid_until": null,
  "geo_scope": "point | zone | district | destination | state",
  "geo_precision_m": null,
  "trust_status": "official_source | partner_confirmed | steward_verified | community_corroborated | community_reported | unverified | stale",
  "evidence_ref": "s3://private-bucket/key-or-public-source-url",
  "content_hash": "sha256",
  "status": "current | stale | conflicting | unavailable"
}
```

## 3.1 Manually reviewed source observation

`SourceNotesTable` stores a curator-submitted paraphrase linked to an official source ID and destination. The server records submission time; the public view includes only records independently approved by a reviewer and shows the original source URL and approval time. This workflow is a manual fallback, not an automated monitor or source snapshot.

Required fields: `note_id`, `destination_id`, `source_id`, `summary`, `submitted_at`, `submitted_by`, `moderation_status`, `destination_status_time`, and optional `reviewed_at`, `reviewed_by` and `review_reason`.

## 4. Community report and media

Required fields: `report_id`, `destination_id`, `zone_id`, optional `place_id`, `author_id`, `category`, `description`, `capture_session_id`, `server_received_at`, `device_capture_time` when available, approximate public location, restricted precise location only if consented/needed, `gps_accuracy_m`, media object references, media hash, moderation state, trust state, expiry, review events and visibility.

For ordinary feed posts, public location should be zone-level. Mission evidence may retain restricted precise coordinates accessible only to authorised reviewers and only as long as the evidence policy requires.

## 5. Mission and evidence

Mission states:

`draft → submitted → steward_review → approved → recruiting → active → evidence_submitted → handover_pending → independent_review → approved_complete / rejected / cancelled`.

A mission requires: `destination_id`, organiser, steward, zone/geofence, mission type, permissions, safety classification, scheduled window, baseline record, participant roster, evidence sessions, bag/batch IDs (where cleanup), handover partner and reviewer decision. Mission types must be destination-appropriate and respect protected-area restrictions.

Evidence requires: `evidence_id`, `mission_id`, `capture_session_id`, nonce hash, actor, event type (`baseline`, `check_in`, `during`, `after`, `bag_label`, `handover`), server time, media hash, restricted geo/accuracy, reviewer and decision.

Batch QR scans are separate audit records (`record_type=batch_scan`) containing `mission_id`, `member_id`, registered `batch_id`/`label_code` and server `scanned_at`. They are not evidence of custody and are not rewardable events.

## 6. Reward ledger

Use immutable entries keyed by a deterministic mission/profile idempotency key:

```json
{
  "ledger_id": "mission#<mission-id>#participant#<participant-id>",
  "participant_id": "pseudonymous-profile-id",
  "destination_id": "goa",
  "mission_id": "approved-mission-id",
  "points_awarded": 10,
  "xp_awarded": 25,
  "reason": "verified_mission_completion",
  "created_at": "ISO-8601",
  "month": "YYYY-MM"
}
```

Points and XP are credited only after independent completion approval. The deterministic ledger ID prevents duplicate credits when review callbacks or retries repeat. A separate participant/month record atomically enforces both caps; no award is based on weight. Demo voucher claims and redemption events live in a separate `DemoVoucherRecordsTable`; they do not debit points or change the reward ledger. One illustrative code can be claimed per participant and destination offer, then the separately authenticated partner console can mark the simulated code redeemed. These events have zero cash value and do not imply a real merchant agreement or transaction.

## 7. API endpoints

- `GET /api/destinations`
- `GET /api/destinations/{destination_id}/overview`
- `GET /api/destinations/{destination_id}/zones`
- `GET /api/v1/destinations/{destination_id}/places`
- `GET /api/v1/destinations/{destination_id}/sources`
- `GET /api/v1/destinations/{destination_id}/source-notes`
- `POST /api/v1/steward/source-notes` (source-curator token)
- `GET /api/v1/review/source-notes` and `POST /api/v1/review/source-notes/{note_id}` (reviewer token)
- `GET /api/v1/destinations/{destination_id}/weather`
- `GET /api/v1/destinations/{destination_id}/transit-feed` for a catalogued static-feed status
- `POST /api/v1/media/upload-url`
- `POST /api/v1/reports`
- `GET /api/v1/reports?destination_id=`
- `GET /api/v1/review/reports`
- `POST /api/v1/review/reports/{report_id}`
- `GET /api/destinations/{destination_id}/zones/{zone_id}`
- `GET /api/feed?destination_id=&zone_id=`
- `POST /api/reports`
- `POST /api/media/upload-url`
- `POST /api/media/complete`
- `GET /api/missions?destination_id=`
- `POST /api/missions`
- `POST /api/missions/{mission_id}/join`
- `POST /api/missions/{mission_id}/evidence`
- `POST /api/missions/{mission_id}/handover`
- `POST /api/missions/{mission_id}/review`
- `GET /api/rewards/ledger`
- `GET /api/impact?destination_id=`
- `POST /api/demo/replay-event` (demo-only protected)
- `GET /api/v1/rewards/me`
- `GET /api/v1/destinations/{destination_id}/impact`
- `GET /api/v1/demo-vouchers?destination_id=` and `GET /api/v1/demo-vouchers/me`
- `POST /api/v1/demo-vouchers/{offer_id}/claim`
- `GET /api/v1/demo-voucher-partner/vouchers?destination_id=` and `POST /api/v1/demo-voucher-partner/redeem` (demo-only partner token required)
- `GET /api/v1/trip-impact/explanation/status` and `POST /api/v1/trip-impact/explanation` (Bedrock disabled unless explicitly configured)

## 8. Saved itinerary and Trip Impact

The browser stores one versioned trip record in `localStorage` with a title, destination ID, optional travel date, ordered place IDs and source-reference snapshots for each stop. A simulated impact event records the affected stop, linked source reference, curated same-destination alternative, event time and an explicit `DEMO / SIMULATED` label. It does not change source facts or claim to detect a real-world event. The trip is not account-synchronized.

## 9. Public transit feed status

`TransitFeedStatus` records the publisher, official GTFS source, licensed attribution, publisher update date, service date range, check date and static/realtime status. An expired feed is marked as such and route predictions are withheld. The current Kadamba archive is not committed; `scripts/validate_ktcl_gtfs.py` rejects expired archives before a future import.

Place records can hold multiple `osm_feature_ids` and an `osm_reference_url`. A linked identifier is only a candidate until its OSM object and geometry are directly checked; candidate links are not rendered as confirmed pins. Most seeded places remain unmatched.

Avoid hard-coding `/api/goa` or destination-specific keys into shared application logic. Goa-specific connectors and zone data belong in configuration, not in the common API architecture.
