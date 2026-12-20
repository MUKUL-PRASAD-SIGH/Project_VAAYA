# VAAYA Fixes & Enhancements Playbook

Branch: `docs/security-and-enhancement-fixes` (branched from `main` at `9c0984d`)

> **Important:** Every file in `fixes/` is a **proposed implementation playbook in Markdown**. It was originally written as Markdown-only specs; several items have since been implemented on this branch (including rate limiting, media lifecycle rules, pagination/cache fixes and the operational-status pipeline), while others such as explicit purge/withdrawal endpoints and Cognito RBAC remain proposals. For current behavior, trust the code, templates and runbooks under [`docs/`](../docs/) rather than this playbook.

---

## Summary Matrix

| Priority | Track | Document | Target Files Affected | Addresses Launch Blocker? |
|---|---|---|---|---|
| **P0** | Security / Media | [01-security-presigned-uploads-and-exif.md](01-security-presigned-uploads-and-exif.md) | `backend/app/services/media_storage.py`, `backend/requirements.txt`, `infra/aws/community-reports.yaml`, `frontend/src/lib/community.ts`, `frontend/src/lib/missions.ts` | Yes (storage abuse & contributor GPS leak) |
| **P0** | Security / Abuse & Retention | [02-security-rate-limiting-and-retention.md](02-security-rate-limiting-and-retention.md) | `infra/aws/community-reports.yaml`, `infra/aws/api.yaml`, `backend/app/rate_limit.py` (new), `backend/app/api/reports.py`, `backend/app/services/report_repository.py` | Yes (`PLAN.md` & `STAGING_SECURITY.md` public-write blockers) |
| **P1** | Security / Auth & Headers | [03-security-auth-rbac-and-headers.md](03-security-auth-rbac-and-headers.md) | `backend/app/main.py`, `backend/app/api/{reports,missions,source_notes,demo_vouchers}.py`, `infra/aws/api.yaml`, `frontend/src/features/*` | Hardens operator RBAC & browser security |
| **P1** | Reliability & Performance | [04-backend-reliability-pagination-and-cache.md](04-backend-reliability-pagination-and-cache.md) | `backend/app/services/{mission_repository,report_repository,reward_repository,demo_voucher_repository,mission_evidence_repository,weather_connector}.py`, `infra/aws/community-reports.yaml` | Prevents silent data loss & 28s Lambda timeouts |
| **P2** | Feature / Research Dossier | [05-feature-realtime-status-pipeline.md](05-feature-realtime-status-pipeline.md) | `infra/aws/ingestion-pipeline.yaml`, `backend/app/connectors/*` (new), `backend/app/api/status.py` (new), `frontend/src/features/trips/TripPlanner.tsx` | Implements real-time SACHET/IMD/OCR status engine |
| **P1–P2** | Tooling, Maps, GTFS & Branch Sync | [06-feature-maps-gtfs-branch-and-ci.md](06-feature-maps-gtfs-branch-and-ci.md) | `tests/support.py`, `.github/workflows/ci.yml` (new), `frontend/src/features/destination-hub/DestinationContextMap.tsx`, `origin/frontend-update` | Unblocks Windows `unittest`, CI & verified maps |

---

## Recommended Implementation Order

1. **Phase A — Unblock Local Testing & Quick Security Wins (1–2 hours)**
   - Fix the Windows loopback socket quirk in `tests/support.py` ([06](06-feature-maps-gtfs-branch-and-ci.md#1-fix-windows-offlinetest-socket-blocking-in-testssupportpy)) so all 68 offline backend tests run on Windows.
   - Enforce upload byte length (`ContentLength` / Presigned POST) and strip EXIF/GPS metadata on image promotion ([01](01-security-presigned-uploads-and-exif.md)).
   - Fix `list_public_missions` / `list_public_reports` DynamoDB pagination and `record_checkin` null checks ([04](04-backend-reliability-pagination-and-cache.md)).

2. **Phase B — Close Public-Write Launch Blockers (Half-day)**
   - Add DynamoDB-backed per-IP/per-profile rate limiting ([02](02-security-rate-limiting-and-retention.md#1-per-ip-and-per-profile-rate-limiting)).
   - Add S3 tagging/lifecycle retention rules for rejected and completed media plus a deletion/withdrawal workflow ([02](02-security-rate-limiting-and-retention.md#2-completed-media-and-rejected-media-retention-policy)).
   - Tighten CORS `AllowHeaders`, add security response headers, and fix `_require_reviewer` / `_require_curator` consistency ([03](03-security-auth-rbac-and-headers.md)).

3. **Phase C — Scale, Real-Time Ingestion & UI Polish (1–2 days)**
   - Replace N+1 queries in `get_destination_impact` with atomic counters and back Open-Meteo caching with DynamoDB ([04](04-backend-reliability-pagination-and-cache.md)).
   - Upgrade static operator tokens to Amazon Cognito JWT RBAC ([03](03-security-auth-rbac-and-headers.md#2-upgrade-static-operator-tokens-to-amazon-cognito-jwt-rbac)).
   - Wire `infra/aws/ingestion-pipeline.yaml` to live NDMA SACHET CAP, IMD, official notice monitors, and Textract OCR ([05](05-feature-realtime-status-pipeline.md)).
   - Reconcile `origin/frontend-update` and upgrade maps/GTFS ([06](06-feature-maps-gtfs-branch-and-ci.md)).
