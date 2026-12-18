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
  "place_id": "candolim-beach-access-01",
  "destination_id": "goa",
  "zone_id": "goa-north-beach-belt",
  "name": "Candolim Beach Access",
  "category": "beach_access",
  "coordinates": {"lat": 15.52, "lon": 73.76},
  "source_id": "osm-or-curated-source",
  "source_url": "https://www.openstreetmap.org/",
  "public_visibility": "coarse_place_pin",
  "last_checked_at": "ISO-8601"
}
```

Coordinates above are illustrative only; seed actual points from a checked source before deployment.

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

## 4. Community report and media

Required fields: `report_id`, `destination_id`, `zone_id`, optional `place_id`, `author_id`, `category`, `description`, `capture_session_id`, `server_received_at`, `device_capture_time` when available, approximate public location, restricted precise location only if consented/needed, `gps_accuracy_m`, media object references, media hash, moderation state, trust state, expiry, review events and visibility.

For ordinary feed posts, public location should be zone-level. Mission evidence may retain restricted precise coordinates accessible only to authorised reviewers and only as long as the evidence policy requires.

## 5. Mission and evidence

Mission states:

`draft → submitted → steward_review → approved → recruiting → active → evidence_submitted → handover_pending → independent_review → approved_complete / rejected / cancelled`.

A mission requires: `destination_id`, organiser, steward, zone/geofence, mission type, permissions, safety classification, scheduled window, baseline record, participant roster, evidence sessions, bag/batch IDs (where cleanup), handover partner and reviewer decision. Mission types must be destination-appropriate and respect protected-area restrictions.

Evidence requires: `evidence_id`, `mission_id`, `capture_session_id`, nonce hash, actor, event type (`baseline`, `check_in`, `during`, `after`, `bag_label`, `handover`), server time, media hash, restricted geo/accuracy, reviewer and decision.

## 6. Reward ledger

Use immutable entries:

```json
{
  "ledger_id": "uuid",
  "user_id": "user-123",
  "destination_id": "goa",
  "entry_type": "xp_credit | impact_credit | voucher_debit | reversal",
  "amount": 100,
  "unit": "XP | IMPACT_POINT",
  "source_event_id": "approved-mission-id",
  "idempotency_key": "mission:user:reward-policy",
  "created_at": "ISO-8601",
  "status": "posted"
}
```

Points are credited only after approval. The idempotency key prevents duplicate credits. Demo voucher is non-cash and must display `DEMO — NO CASH VALUE`.

## 7. API endpoints

- `GET /api/destinations`
- `GET /api/destinations/{destination_id}/overview`
- `GET /api/destinations/{destination_id}/zones`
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

Avoid hard-coding `/api/goa` or destination-specific keys into shared application logic. Goa-specific connectors and zone data belong in configuration, not in the common API architecture.
