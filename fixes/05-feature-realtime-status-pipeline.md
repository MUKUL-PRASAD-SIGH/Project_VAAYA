# Fix 05: Wire Up Real-Time Destination Status & Hazard Pipeline (Dossier Integration)

**Priority:** P2 (Core Differentiator from the Real-Time Tourist Destination Status Platform Research Dossier)  
**Existing Infrastructure Scaffold:** `infra/aws/ingestion-pipeline.yaml`  
**Target files (new + updates):**
- `infra/aws/ingestion-pipeline.yaml` & `infra/aws/api.yaml`
- `backend/app/schemas/status.py` (new)
- `backend/app/connectors/sachet_cap.py` (new)
- `backend/app/connectors/imd_weather_alerts.py` (new)
- `backend/app/connectors/traffic_ocr.py` (new)
- `backend/app/services/status_engine.py` (new)
- `backend/app/api/status.py` (new)
- `backend/app/workers/ingestion_worker.py` (new)
- `frontend/src/features/trips/TripPlanner.tsx` & `frontend/src/features/destination-hub/DestinationHub.tsx`

---

## 1. Architectural Alignment

`infra/aws/ingestion-pipeline.yaml` already defines the AWS resources needed for the Research Dossier's 7-stage operational-status pipeline:
- **S3:** `RawEvidenceBucket` (90-day lifecycle, TLS-only, encrypted, private)
- **DynamoDB:** `DestinationStatusTable` (`entity_key`, GSI `status-index`), `StatusEventsTable` (`status_event_id`, GSI `entity-events-index`), `AlertSubscriptionsTable` (`subscription_id`, GSI `entity-subscriptions-index`), `SourceMonitorStateTable` (`source_id`)
- **Async Messaging & OCR:** `IngestionQueue` + `IngestionDLQ`, `StatusAlertsTopic` (SNS), and `textract:DetectDocumentText` IAM permission.

What is missing is **connecting these resources to `api.yaml`, scheduled Lambda connectors, an SQS worker, and the FastAPI/React layers**.

---

## 2. Canonical Status & Evidence Schema (`backend/app/schemas/status.py`)

Strictly enforce the Research Dossier's separation of **Confirmed operational status** vs. **Risk alert** vs. **Unknown / stale**:

```python
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

OperationalStatus = Literal["open", "closed", "restricted", "at_risk", "unknown"]
EvidenceClass = Literal["confirmed", "restricted", "risk_alert", "unverified_report", "unknown_stale"]


class StatusRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_key: str  # e.g. "destination#gulmarg" or "route#srinagar-jammu-nh44"
    destination_id: str
    status: OperationalStatus
    evidence_class: EvidenceClass
    affected_segment: str | None = None
    reason: str
    effective_from: datetime | None = None
    effective_to: datetime | None = None
    source_url: str
    source_authority: str
    source_published_at: datetime | None = None
    ingested_at: datetime
    last_checked_at: datetime
    confidence_score: float = Field(ge=0.0, le=1.0)
    raw_evidence_reference: str  # s3://RawEvidenceBucket/...
    parser_version: str
    extraction_method: Literal["cap_xml", "json_api", "html_notice", "pdf_notice", "ocr_image", "manual_review"]
```

---

## 3. Source Connectors (Tier 1 & Tier 2)

### 3.1 NDMA SACHET CAP Feed (`backend/app/connectors/sachet_cap.py`)
- Polls `https://sachet.ndma.gov.in/CapFeed` using `ETag` and `If-Modified-Since` stored in `SourceMonitorStateTable`.
- Stores the exact raw XML payload in `RawEvidenceBucket` before parsing.
- Parses CAP `<info>` blocks (`event`, `severity`, `urgency`, `certainty`, `effective`, `expires`, `areaDesc`, `polygon`/`geocode`) and emits normalized events to `IngestionQueue` with `evidence_class = "risk_alert"` (never `"confirmed"` closure).

```python
import hashlib
import xml.etree.ElementTree as ET
from urllib.request import Request, urlopen

CAP_FEED_URL = "https://sachet.ndma.gov.in/CapFeed"
CAP_NS = {"cap": "urn:oasis:names:tc:emergency:cap:1.2"}


def fetch_sachet_feed(etag: str | None, last_modified: str | None) -> tuple[bytes | None, dict[str, str]]:
    headers = {"User-Agent": "VAAYA-StatusMonitor/1.0"}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    req = Request(CAP_FEED_URL, headers=headers)
    with urlopen(req, timeout=10) as resp:
        if resp.status == 304:
            return None, {}
        body = resp.read()
        meta = {
            "etag": resp.headers.get("ETag", ""),
            "last_modified": resp.headers.get("Last-Modified", ""),
            "sha256": hashlib.sha256(body).hexdigest(),
        }
        return body, meta
```

### 3.2 IMD CAP RSS (`https://cap-sources.s3.amazonaws.com/in-imd-en/rss.xml`) & IMD API (`backend/app/connectors/imd_weather_alerts.py`)
- Ingests public IMD CAP RSS alerts as `risk_alert` (weather hazard layer only).
- Honors `expires` / `valid_until` timestamps so expired warnings automatically decay to `unknown` / expired.

### 3.3 Textract OCR Pipeline for Image Traffic Advisories (`backend/app/connectors/traffic_ocr.py`)
- Uses `textract:DetectDocumentText` (already permitted by `IngestionPipelineAccessPolicy` in `ingestion-pipeline.yaml`!) on stored advisory images in `RawEvidenceBucket`.
- Preserves original image S3 key + source URL, computes OCR line confidence average, and **requires human review or confidence >= 0.90 + regex match** on corridor keywords (`NH44`, `Rohtang`, `Atal Tunnel`, `closed`, `one-way`, `restricted`) before promoting to `confirmed` / `restricted`.

```python
import boto3


def extract_advisory_text(bucket: str, key: str) -> tuple[str, float]:
    client = boto3.client("textract")
    resp = client.detect_document_text(Document={"S3Object": {"Bucket": bucket, "Name": key}})
    lines = [b for b in resp.get("Blocks", []) if b.get("BlockType") == "LINE"]
    if not lines:
        return "", 0.0
    text = "\n".join(line.get("Text", "") for line in lines)
    avg_conf = sum(float(line.get("Confidence", 0.0)) for line in lines) / len(lines) / 100.0
    return text, round(avg_conf, 4)
```

---

## 4. Confidence & Rules Engine (`backend/app/services/status_engine.py`)

Implement the dossier formula and non-collapsing display rule:

```python
AUTHORITY_WEIGHT = {
    "district_order": 1.0,
    "traffic_police": 0.95,
    "operator_notice": 0.90,
    "ndma_sachet": 0.85,
    "imd_cap": 0.80,
    "secondary_aggregator": 0.45,
    "community_report": 0.40,
}


def compute_confidence(authority: str, freshness: float, directness: float, corroboration: float) -> float:
    base = AUTHORITY_WEIGHT.get(authority, 0.3)
    return round(max(0.0, min(1.0, base * freshness * directness * corroboration)), 3)


def resolve_display_status(events: list[dict]) -> tuple[str, str]:
    """Never average an official closure with a weather alert or stale report."""
    valid = [e for e in events if not e.get("expired")]
    if not valid:
        return "unknown", "unknown_stale"
    official_closures = [e for e in valid if e["evidence_class"] == "confirmed" and e["status"] == "closed"]
    if official_closures:
        return "closed", "confirmed"
    restrictions = [e for e in valid if e["evidence_class"] in {"confirmed", "restricted"} and e["status"] == "restricted"]
    if restrictions:
        return "restricted", "restricted"
    hazards = [e for e in valid if e["evidence_class"] == "risk_alert"]
    if hazards:
        return "at_risk", "risk_alert"
    return "open", "confirmed"
```

---

## 5. Wire FastAPI Status Routes & Scheduled Lambdas

1. **Add EventBridge Scheduler + Lambda definitions to `infra/aws/ingestion-pipeline.yaml`:**
   - `StatusPollerFunction` triggered every 10 minutes by `AWS::Scheduler::Schedule` (`rate(10 minutes)`).
   - `StatusWorkerFunction` triggered by `IngestionQueue` (`AWS::Lambda::EventSourceMapping`, `BatchSize: 5`).
   - Pass `StatusApiAccessPolicyArn`, table/bucket outputs and the conditional worker inputs into `infra/aws/api.yaml`; attach the full `IngestionAccessPolicyArn` only to the worker Lambdas, never the public API role.
2. **Add `backend/app/api/status.py` matching the Dossier API sketch:**
   - `GET /api/v1/destinations/{destination_id}/status`
   - `GET /api/v1/routes/{route_id}/status`
   - `GET /api/v1/alerts?destination_id=...`
   - `POST /api/v1/subscriptions` (writes to `AlertSubscriptionsTable` + rate-limited)
   - `GET /api/v1/evidence/{status_event_id}` (returns metadata + short-lived presigned read URL for `RawEvidenceBucket` snapshot)
3. **Update `TripPlanner.tsx`:**
   - Poll `GET /api/v1/destinations/{id}/status` alongside the existing `DEMO / SIMULATED` trigger so real SACHET/IMD alerts or confirmed closures automatically flag affected itinerary stops with live source citations, keeping simulated events clearly separated.
