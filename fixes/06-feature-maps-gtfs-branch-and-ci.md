# Fix 06: Windows Test-Runner Fix, CI Pipeline, Branch Sync, Maps & GTFS

**Priority:** P1 (Developer Velocity & CI) / P2 (Maps & Data Completeness)  
**Target files:**
- `tests/support.py`
- `.github/workflows/ci.yml` (new)
- `origin/frontend-update` branch reconciliation
- `frontend/src/features/destination-hub/DestinationContextMap.tsx`
- `docs/OSM_REVIEW_WORKSHEET.csv` & `data/places.json`

---

## 1. Fix Windows `OfflineTest` Socket-Blocking in `tests/support.py`

### Current Problem
As recorded in `docs/AWS_READINESS_CHECK.md` (line 19) and `docs/VERIFICATION.md` (lines 209–212), running `python -m unittest discover -s tests -v` on Windows fails before test assertions because `OfflineTest.setUp()` unconditionally patches `socket.socket.connect`, `socket.socket.connect_ex`, and `socket.create_connection` to raise `AssertionError`. On Windows, Python/anyio emulates `socketpair()` for Starlette's `TestClient` using an `AF_INET` TCP connection to `127.0.0.1`.

### Suggested Fix (`tests/support.py`)
Allow loopback addresses (`127.0.0.1`, `::1`, `localhost`) only, while continuing to reject every non-loopback network connection:

```python
import ipaddress
import socket

_ORIG_CONNECT = socket.socket.connect
_ORIG_CONNECT_EX = socket.socket.connect_ex
_ORIG_CREATE_CONNECTION = socket.create_connection


def _is_loopback_address(address) -> bool:
    if not isinstance(address, tuple) or not address:
        return False
    host = str(address[0]).split("%")[0]
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _guarded_connect(self, address):
    if not _is_loopback_address(address):
        raise AssertionError("Network/AWS access forbidden in local tests")
    return _ORIG_CONNECT(self, address)


def _guarded_connect_ex(self, address):
    if not _is_loopback_address(address):
        raise AssertionError("Network/AWS access forbidden in local tests")
    return _ORIG_CONNECT_EX(self, address)


def _guarded_create_connection(address, *args, **kwargs):
    if not _is_loopback_address(address):
        raise AssertionError("Network/AWS access forbidden in local tests")
    return _ORIG_CREATE_CONNECTION(address, *args, **kwargs)
```

In `OfflineTest.setUp()`:

```python
        for target, replacement in (
            ("socket.socket.connect", _guarded_connect),
            ("socket.socket.connect_ex", _guarded_connect_ex),
            ("socket.create_connection", _guarded_create_connection),
        ):
            self.stack.enter_context(patch(target, replacement))
```

Keep `"boto3.client"`, `"boto3.resource"`, `"boto3.session.Session.client"`, and `"boto3.session.Session.resource"` patched to raise `AssertionError` unconditionally.

---

## 2. Add GitHub Actions CI Workflow (`.github/workflows/ci.yml`)

Automate the local verification checklist from `docs/VERIFICATION.md` on every push and pull request:

```yaml
name: VAAYA CI

on:
  push:
    branches: [main]
  pull_request:

jobs:
  backend-and-infra:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install backend dev dependencies
        run: python -m pip install -r backend/requirements-dev.txt
      - name: Compile backend, scripts, and tests
        run: python -m compileall -q backend/app backend/handler.py scripts tests
      - name: Validate source catalogs
        run: python scripts/validate_source_data.py
      - name: Run offline unit and contract tests
        run: python -m unittest discover -s tests -v
      - name: Lint CloudFormation and SAM templates
        run: |
          pip install cfn-lint aws-sam-cli
          cfn-lint infra/aws/community-reports.yaml infra/aws/ingestion-pipeline.yaml
          SAM_CLI_TELEMETRY=0 sam validate --lint --region ap-south-1 --template-file infra/aws/api.yaml

  frontend:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: frontend
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: "22"
          cache: "npm"
          cache-dependency-path: frontend/package-lock.json
      - run: npm ci
      - run: npm test
      - run: npm run build
```

---

## 3. Safely Reconcile the Unmerged `origin/frontend-update` Branch

### Current State
`origin/frontend-update` (`1111fcd`, 25 files changed) contains valuable responsive UI improvements (`SiteHeader.tsx`, `workspaces.css`, destination images `forest.jpg`/`goa.jpg`/`peak.jpg`, and `docs/UI_ROUTE_AUDIT.md`), **but it also deletes `scripts/aws-deploy-phase1.ps1`** (added in PR #3 on `main`).

### Suggested Merge Procedure
```powershell
git checkout -b feat/merge-frontend-update main
git merge --no-commit --no-ff origin/frontend-update
# Restore scripts/aws-deploy-phase1.ps1 if deleted by the merge
git checkout HEAD -- scripts/aws-deploy-phase1.ps1
# Run frontend test + build and review UI_ROUTE_AUDIT.md open items (e.g. mobile map loading state)
cd frontend; npm ci; npm test; npm run build
```

---

## 4. Interactive Maps (Leaflet/MapLibre) & Human OSM Verification

- **Current State:** `frontend/src/features/destination-hub/DestinationContextMap.tsx` renders an `<iframe>` to `openstreetmap.org/export/embed.html` without place markers (which also showed a mobile loading quirk in `UI_ROUTE_AUDIT.md`).
- **Upgrade Steps:**
  1. Complete human geometry sign-off in `docs/OSM_REVIEW_WORKSHEET.csv` for the 40 places (starting with the 2 Gulmarg Gondola candidate ways `way/41703497` and `way/41747295`, plus the 15 Goa places).
  2. Update `data/places.json` only for verified geometries (`geography_status: "verified_osm_match"`), keeping unverified entries unpinned.
  3. Replace the `<iframe>` in `DestinationContextMap.tsx` with `maplibre-gl` or `leaflet` rendering:
     - Destination representative weather center (with explicit scope disclaimer circle, not boundary).
     - Verified place pins only, with `© OpenStreetMap contributors` ODbL attribution and a compliant tile provider.

---

## 5. Use Client-Side SPA Navigation for Internal Links (`DestinationHub.tsx`, `MissionBoard.tsx`, `RewardsWallet.tsx`, `TripPlanner.tsx`)

### Current Problem
Many internal links (`<a href="/trips">`, `<a href="/rewards">`, `<a href="/steward">`, `<a href="/missions/...">`) omit an `onClick` handler wired to `useAppNavigation().navigate(...)`. Every click triggers a full browser reload, re-fetching `/api/v1/destinations` and hitting API Gateway's tight `5 req/s` rate limit (`ThrottlingRateLimit: 5`).

### Suggested Fix (`frontend/src/components/AppLink.tsx` — new)
Create a lightweight `<AppLink>` wrapper that intercepts left-clicks without modifier keys (`metaKey`, `ctrlKey`, `shiftKey`, `altKey`) and calls `navigate(to)` while keeping standard `<a href>` semantics for right-click / open-in-new-tab.

---

## 6. Goa GTFS Refresh Workflow

When Kadamba Transport Corporation (`https://ktclgoa.com/gtfs/`) publishes an archive covering current dates:
1. Download to a temporary path outside Git and run:
   ```powershell
   python scripts/validate_ktcl_gtfs.py .\gtfs.zip --output .\ktcl-gtfs-summary.json
   ```
2. Confirm `data_status` is `"current"` and `stop_times.txt` passes strict `HH:MM:SS` validation.
3. Update `data/transit_feeds.json` (`data_status`, `loaded_route_count`, `service_start_date`, `service_end_date`, `checked_at`) and keep `realtime_available: false` with the static schedule disclosure.
