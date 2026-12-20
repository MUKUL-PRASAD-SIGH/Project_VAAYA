from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import struct
import sys
import time
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import UUID, uuid4

from smoke_api import ApiSession, read_only_smoke
from verification import CheckFailed, require, validate_base_url


def staging_config(path: Path, base_url: str, enabled: bool) -> dict:
    require(enabled and os.getenv("VAAYA_SMOKE_WRITE_ENABLED") == "true", "Both write gates must be enabled")
    config = json.loads(path.read_text())
    target = validate_base_url(base_url)
    parsed = urlsplit(target)
    require(config["environment"] == "isolated-staging", "Only isolated-staging is accepted")
    require(config["api_base_url"] == target, "Target differs from approved staging URL")
    require(parsed.hostname in config["allowed_api_hosts"], "API host is not allowlisted")
    require(parsed.hostname not in config["production_api_hosts"], "Production target is forbidden")
    require(re.fullmatch(r"[a-z0-9]+\.execute-api\.[a-z0-9-]+\.amazonaws\.com", parsed.hostname or "") is not None, "Only explicitly approved API Gateway hosts are supported")
    require(parsed.port is None, "Custom ports are forbidden")
    require(bool(config["allowed_media_hosts"]), "Explicit staging media hosts are required")
    reference = urlsplit(config["test_permission_reference"])
    require(reference.scheme == "https" and bool(reference.hostname) and not reference.username and not reference.password and not reference.query and not reference.fragment, "Provide a nonsecret HTTPS test-approval reference")
    require(config["mission_template_id"] in {"goa-community-observation", "goa-public-space-cleanup"}, "Unsupported staging scenario")
    if config["mission_template_id"] == "goa-public-space-cleanup":
        require(config.get("test_handover_partner", "").startswith("TEST ONLY"), "Synthetic handover partner must be labelled TEST ONLY")
    return config


def synthetic_png(label: str) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    pixels = hashlib.sha256(label.encode()).digest()[:3]
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"tEXt", b"Description\x00TEST ONLY synthetic fixture " + label.encode())
            + chunk(b"IDAT", zlib.compress(b"\x00" + pixels)) + chunk(b"IEND", b""))


def checksum(data: bytes) -> str:
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def put_fixture(api: ApiSession, config: dict, intent: dict, data: bytes, prefix: str):
    parsed = urlsplit(intent["put_url"])
    require(parsed.scheme == "https" and parsed.hostname in config["allowed_media_hosts"], "Upload host is not allowlisted")
    require(not parsed.username and not parsed.password and parsed.port is None and not parsed.fragment, "Invalid upload URL")
    require(re.fullmatch(r"[a-z0-9][a-z0-9.-]+\.s3(?:[.-][a-z0-9-]+)?\.amazonaws\.com", parsed.hostname or "") is not None, "Only staging S3 virtual-host URLs are supported")
    require(unquote(parsed.path).startswith(prefix), "Unexpected incoming upload prefix")
    require(all(part not in {".", ".."} for part in unquote(parsed.path).split("/")), "Invalid upload object path")
    expected = {"content-type": "image/png", "x-amz-checksum-sha256": checksum(data)}
    require({key.lower(): value for key, value in intent["required_headers"].items()} == expected, "Unexpected signed upload headers")
    response = api.client.put(intent["put_url"], content=data, headers=intent["required_headers"])
    print(f"PUT <staging-media-redacted> status={response.status_code}")
    require(response.status_code == 200, "Synthetic upload failed")


def created(label: str, value: str) -> str:
    require(str(UUID(value)) == value, "Unexpected created ID format")
    print(f"CREATED TEST ONLY {label}={value}")
    return value


def eventually(read, predicate, *, attempts=8):
    for attempt in range(attempts):
        value = read()
        if predicate(value):
            return value
        if attempt + 1 < attempts:
            time.sleep(2)
    raise CheckFailed("Read-after-write state did not converge; do not replay writes")


def run_workflow(api: ApiSession, config: dict, *, sender=None, delay=60, title=None):
    send_fixture = sender or put_fixture
    tokens = {role: os.getenv(f"VAAYA_{role.upper()}_TOKEN", "") for role in ("reviewer", "steward")}
    require(all(tokens.values()) and tokens["reviewer"] != tokens["steward"], "Distinct staging operator credentials required")
    reviewer = {"X-VAAYA-Reviewer-Token": tokens["reviewer"]}
    steward = {"X-VAAYA-Steward-Token": tokens["steward"]}
    read_only_smoke(api)
    for route, header in (("/api/v1/review/reports", "X-VAAYA-Reviewer-Token"), ("/api/v1/steward/missions", "X-VAAYA-Steward-Token")):
        for headers in ({}, {header: "deliberately-invalid-TEST-ONLY"}):
            api.request("GET", route, headers=headers, status=403)
    api.request("GET", "/api/v1/review/reports", headers=reviewer)
    api.request("GET", "/api/v1/steward/missions", headers=steward)
    run_id = "TEST ONLY " + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + " " + uuid4().hex[:12]
    run_id = title or run_id
    print(run_id)
    data = synthetic_png(run_id + " report")
    intent_body = {"destination_id": "goa", "zone_id": "goa-north-beach-belt", "content_type": "image/png", "size_bytes": len(data), "checksum_sha256": checksum(data)}
    api.request("POST", "/api/v1/media/upload-url", body={**intent_body, "checksum_sha256": "invalid"}, status=422)
    intent = api.request("POST", "/api/v1/media/upload-url", body=intent_body, status=201)
    created("report-upload", intent["upload_id"])
    send_fixture(api, config, intent, data, "/community-reports/incoming/")
    report_body = {"upload_id": intent["upload_id"], "category": "cleanliness", "headline": run_id,
                   "description": run_id + ": synthetic fixture, not an actual destination observation.",
                   "media_public_consent": True, "automated_moderation_consent": False}
    report = api.request("POST", "/api/v1/reports", body=report_body, status=201)
    report_id = created("report", report["report_id"])
    require(report["moderation_status"] == "pending_review", "Report must await review")
    api.request("POST", "/api/v1/reports", body=report_body, status=409)
    queue = eventually(lambda: api.request("GET", "/api/v1/review/reports", headers=reviewer), lambda records: any(item["report_id"] == report_id for item in records))
    queued = next(item for item in queue if item["report_id"] == report_id)
    require(queued["moderation_assist_status"] == "not_requested", "Unrequested AI assistance must not run")
    api.request("POST", "/api/v1/review/reports/{report_id}", values={"report_id": report_id}, headers=reviewer, body={"decision": "approved"})
    eventually(lambda: api.request("GET", "/api/v1/reports", params={"destination_id": "goa"}), lambda records: any(item["report_id"] == report_id for item in records))

    profile = api.request("POST", "/api/v1/participants/profile", status=201)
    participant_id = created("participant", profile["participant_id"])
    participant = {"participant_id": participant_id, "participant_profile_token": profile["participant_profile_token"]}
    participant_headers = {"X-VAAYA-Participant-ID": participant_id, "X-VAAYA-Participant-Profile-Token": participant["participant_profile_token"]}
    starts_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
    mission_body = {"destination_id": "goa", "zone_id": "goa-north-beach-belt", "template_id": config["mission_template_id"],
                    "title": run_id, "description": run_id + ": synthetic staging workflow, no real activity or impact.",
                    "starts_at": starts_at.isoformat(), "ends_at": (starts_at + timedelta(minutes=20)).isoformat(),
                    "safety_class": "low", "public_safety_instructions": "TEST ONLY synthetic API test; no real-world activity or travel.",
                    "steward_safety_plan": "TEST ONLY isolated staging; synthetic media and coordinates, no real participants.",
                    "permission_status": "confirmed", "permission_reference": config["test_permission_reference"],
                    "meeting_latitude": 0, "meeting_longitude": 0, "checkin_radius_m": 25,
                    "handover_partner": config.get("test_handover_partner")}
    mission = api.request("POST", "/api/v1/missions", body=mission_body, headers=steward, status=201)
    mission_id = created("mission", mission["mission_id"])
    values = {"mission_id": mission_id}
    api.request("POST", "/api/v1/missions/{mission_id}/submit", values=values, headers=steward)
    api.request("POST", "/api/v1/review/missions/{mission_id}", values=values, headers=steward, body={"decision": "approve"}, status=403)
    approved = api.request("POST", "/api/v1/review/missions/{mission_id}", values=values, headers=reviewer, body={"decision": "approve"})
    require(approved["status"] == "recruiting", "Mission proposal was not independently approved")
    join_body = {**participant, "display_name": "TEST ONLY synthetic", "safety_acknowledged": True}
    api.request("POST", "/api/v1/missions/{mission_id}/join", values=values, body={**join_body, "safety_acknowledged": False}, status=422)
    member = api.request("POST", "/api/v1/missions/{mission_id}/join", values=values, body=join_body, status=201)
    member_id = created("member", member["member_id"])
    replay = api.request("POST", "/api/v1/missions/{mission_id}/join", values=values, body=join_body, status=201)
    require(replay["member_id"] == member_id and replay["already_joined"], "Join replay was not idempotent")
    eventually(lambda: api.request("GET", "/api/v1/missions/{mission_id}/roster", values=values, headers=steward),
               lambda records: len(records) == 1 and records[0]["member_id"] == member_id)
    remaining = (starts_at - datetime.now(timezone.utc)).total_seconds()
    if remaining > 0:
        print("Waiting for the approved synthetic mission window (at most 60 seconds).")
        time.sleep(min(remaining + 1, 61))
    active = api.request("POST", "/api/v1/missions/{mission_id}/start", values=values, headers=steward)
    require(active["status"] == "active", "Mission did not start")
    credentials = {**participant, "member_id": member_id}
    api.request("POST", "/api/v1/missions/{mission_id}/checkins", values=values,
                body={**credentials, "checkpoint": "arrival", "latitude": 0, "longitude": 0, "accuracy_m": 1}, status=201)
    api.request("POST", "/api/v1/missions/{mission_id}/evidence/submit", values=values, headers=steward, status=409)
    for index, stage in enumerate(("baseline", "baseline", "during", "after", "after")):
        if index == 3:
            api.request("POST", "/api/v1/missions/{mission_id}/checkins", values=values,
                        body={**credentials, "checkpoint": "departure", "latitude": 0, "longitude": 0, "accuracy_m": 1}, status=201)
        data = synthetic_png(f"{run_id} {stage} {index}")
        upload = api.request("POST", "/api/v1/missions/{mission_id}/evidence/upload-url", values=values,
                             body={**credentials, "stage": stage, "content_type": "image/png", "size_bytes": len(data),
                                   "checksum_sha256": checksum(data), "private_evidence_consent": True}, status=201)
        created("evidence-upload", upload["upload_id"])
        send_fixture(api, config, upload, data, f"/mission-evidence/incoming/{mission_id}/")
        completed = api.request("POST", "/api/v1/missions/{mission_id}/evidence", values=values,
                                body={**credentials, "upload_id": upload["upload_id"], "headline": f"{run_id} {stage} {index}",
                                      "notes": "TEST ONLY synthetic fixture; not evidence of a real activity."}, status=201)
        created("evidence", completed["evidence_id"])
        eventually(lambda: api.request("GET", "/api/v1/steward/missions/{mission_id}/records", values=values, headers=steward),
                   lambda records: len(records["evidence"]) == index + 1)
    if mission["requires_handover"]:
        batch = api.request("POST", "/api/v1/missions/{mission_id}/batches", values=values, headers=steward,
                            body={"material_category": "mixed_non_hazardous", "label": "TEST ONLY synthetic batch"}, status=201)
        created("batch", batch["batch_id"])
        eventually(lambda: api.request("GET", "/api/v1/steward/missions/{mission_id}/records", values=values, headers=steward),
                   lambda records: len(records["batches"]) == 1)
        scan_body = {**credentials, "qr_payload": f"VAAYA:BATCH:1:{mission_id}:{batch['label_code']}"}
        scan = api.request("POST", "/api/v1/missions/{mission_id}/batch-scans", values=values, body=scan_body, status=201)
        replay = api.request("POST", "/api/v1/missions/{mission_id}/batch-scans", values=values, body=scan_body, status=201)
        require(scan["record_id"] == replay["record_id"] and replay["already_scanned"], "Batch scan replay was not idempotent")
        api.request("POST", "/api/v1/missions/{mission_id}/evidence/submit", values=values, headers=steward, status=409)
        api.request("POST", "/api/v1/missions/{mission_id}/handover", values=values, headers=steward,
                    body={"batch_ids": [batch["batch_id"]], "receipt_reference": "TEST ONLY no real handover or receipt"}, status=201)
        eventually(lambda: api.request("GET", "/api/v1/steward/missions/{mission_id}/records", values=values, headers=steward),
                   lambda records: len(records["handovers"]) == 1 and all(item["status"] == "handed_over" for item in records["batches"]))
    eventually(lambda: api.request("GET", "/api/v1/steward/missions/{mission_id}/records", values=values, headers=steward), lambda records: len(records["evidence"]) == 5)
    submitted = api.request("POST", "/api/v1/missions/{mission_id}/evidence/submit", values=values, headers=steward)
    require(submitted["status"] == "independent_review", "Evidence did not enter independent review")
    completion = api.request("POST", "/api/v1/review/missions/{mission_id}/evidence", values=values, headers=reviewer, body={"decision": "approve"})
    require(completion["status"] == "approved_complete", "Evidence was not independently approved")
    wallet = eventually(lambda: api.request("GET", "/api/v1/rewards/me", headers=participant_headers),
                        lambda record: any(item["mission_id"] == mission_id for item in record["recent_ledger"]))
    before = [(item["ledger_id"], item["points_awarded"], item["xp_awarded"]) for item in wallet["recent_ledger"] if item["mission_id"] == mission_id]
    require(len(before) == 1, "Expected exactly one mission ledger entry")
    api.request("POST", "/api/v1/steward/missions/{mission_id}/rewards/reconcile", values=values, headers=steward)
    after = api.request("GET", "/api/v1/rewards/me", headers=participant_headers)
    require([(item["ledger_id"], item["points_awarded"], item["xp_awarded"]) for item in after["recent_ledger"] if item["mission_id"] == mission_id] == before, "Reward reconciliation changed or duplicated ledger credit")
    print("PASS: synthetic staging workflow; all created records retained for AWS-owner review. No cleanup deletes issued.")


def main():
    parser = argparse.ArgumentParser(description="Opt-in synthetic staging writes. Billable resources and records may result.")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--enable-writes", action="store_true")
    args = parser.parse_args()
    api = None
    try:
        config = staging_config(args.config, args.base_url, args.enable_writes)
        api = ApiSession(config["api_base_url"], config["frontend_origin"])
        run_workflow(api, config)
        return 0
    except CheckFailed as error:
        print(f"FAIL: {error}. Reconcile created IDs before rerunning.", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"FAIL ({type(error).__name__}); sensitive details withheld. Inspect created IDs and sanitized AWS logs before rerunning.", file=sys.stderr)
        return 1
    finally:
        if api:
            api.close()


if __name__ == "__main__":
    raise SystemExit(main())
