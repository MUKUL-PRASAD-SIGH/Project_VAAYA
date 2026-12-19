import contextlib
import copy
import io
import json
import os
import shutil
import struct
import tempfile
import zlib
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import URLError
from uuid import uuid4

from support import OfflineTest, ROOT
import httpx
from fastapi.testclient import TestClient

from app.main import app
from smoke_api import ApiSession, read_only_smoke
from staging_workflow import checksum, eventually, put_fixture, run_workflow, staging_config, synthetic_png
from validate_source_data import validate_data
from verification import CheckFailed, validate_base_url


BASE = "https://abc123test.execute-api.ap-south-1.amazonaws.com"
ORIGIN = "https://staging.example.test"
MEDIA = "test-only-bucket.s3.ap-south-1.amazonaws.com"


def config_record():
    return {"environment": "isolated-staging", "api_base_url": BASE, "frontend_origin": ORIGIN,
            "allowed_api_hosts": ["abc123test.execute-api.ap-south-1.amazonaws.com"],
            "production_api_hosts": [], "allowed_media_hosts": [MEDIA],
            "test_permission_reference": "https://example.invalid/test-only-approval",
            "mission_template_id": "goa-community-observation"}


class SourceValidatorTests(OfflineTest):
    def test_invalid_catalog_mutations_fail_closed(self):
        mutations = [
            ("places.json", lambda rows: rows[0].update(zone_id="goa-north-beach-belt")),
            ("places.json", lambda rows: rows[0].update(source_ids=["unknown-source"])),
            ("places.json", lambda rows: rows[0].update(osm_feature_ids=["way/not-an-id"])),
            ("places.json", lambda rows: rows[0].update(osm_feature_id="way/123")),
            ("places.json", lambda rows: rows[0].update(geography_status="verified")),
            ("places.json", lambda rows: rows[0].update(checked_at="2099-01-01")),
            ("places.json", lambda rows: rows.append(copy.deepcopy(rows[0]))),
            ("sources.json", lambda rows: rows[0].update(destination_ids=["unknown"])),
        ]
        for filename, mutate in mutations:
            with self.subTest(filename=filename, mutation=mutate), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary) / "data"
                shutil.copytree(ROOT / "data", directory)
                path = directory / filename
                rows = json.loads(path.read_text())
                mutate(rows)
                path.write_text(json.dumps(rows))
                with self.assertRaises((CheckFailed, KeyError)):
                    validate_data(directory, date(2026, 12, 19))


class SmokeTests(OfflineTest):
    def test_full_readonly_smoke_with_offline_api_and_mocked_storage(self):
        self.mock("app.api.destinations.get_destination_impact", side_effect=lambda destination_id: {
            "destination_id": destination_id, "as_of": datetime.now(timezone.utc).isoformat(), "approved_missions": 0,
            "verified_participations": 0, "verified_evidence_items": 0, "reviewed_handovers": 0,
            "handed_over_batches": 0, "reported_weight_kg": None, "impact_points_awarded": 0, "demo_voucher_redemptions": 0})
        self.mock("app.api.source_notes.list_public_source_notes", return_value=[])
        self.mock("app.api.missions.list_public_missions", return_value=[])
        self.mock("app.api.reports.list_public_reports", return_value=[])
        self.mock("app.services.weather_connector._fetch", side_effect=URLError("test-only outage"))
        client = self.stack.enter_context(TestClient(app))
        methods = []

        def handle(request):
            methods.append(request.method)
            if request.method == "OPTIONS":
                return httpx.Response(204, headers={"access-control-allow-origin": ORIGIN,
                    "access-control-allow-methods": "GET,POST", "access-control-allow-headers": "content-type,x-vaaya-reviewer-token"})
            response = client.request(request.method, request.url.raw_path.decode())
            return httpx.Response(response.status_code, json=response.json(), headers={"access-control-allow-origin": ORIGIN})

        transport = httpx.MockTransport(handle)
        api = ApiSession(BASE, ORIGIN, min_interval=0, client=httpx.Client(transport=transport))
        self.addCleanup(api.close)
        with contextlib.redirect_stdout(io.StringIO()):
            read_only_smoke(api)
        self.assertEqual(set(methods), {"GET", "OPTIONS"})
        self.assertGreater(len(methods), 40)

    def test_missing_cors_invalid_json_and_redirect_fail(self):
        for response in (httpx.Response(200, json={}), httpx.Response(200, text="<html>", headers={"access-control-allow-origin": ORIGIN}),
                         httpx.Response(302, headers={"location": "https://other.example.test", "access-control-allow-origin": ORIGIN})):
            with self.subTest(status=response.status_code):
                api = ApiSession(BASE, ORIGIN, min_interval=0, client=httpx.Client(transport=httpx.MockTransport(lambda _: response)))
                self.addCleanup(api.close)
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaises((CheckFailed, ValueError)):
                    api.request("GET", "/health")

    def test_logs_do_not_contain_headers_query_values_or_bodies(self):
        secret = "SECRET-SENTINEL-DO-NOT-LOG"
        api = ApiSession(BASE, ORIGIN, min_interval=0, client=httpx.Client(transport=httpx.MockTransport(
            lambda _: httpx.Response(500, json={"detail": secret}, headers={"access-control-allow-origin": ORIGIN})) ))
        self.addCleanup(api.close)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(CheckFailed):
            api.request("GET", "/api/v1/review/reports", headers={"X-VAAYA-Reviewer-Token": secret}, params={"secret": secret})
        self.assertNotIn(secret, output.getvalue())
        self.assertIn("status=500", output.getvalue())

    def test_undocumented_auth_failure_is_checked_without_inventing_openapi_schema(self):
        api = ApiSession(BASE, ORIGIN, min_interval=0, client=httpx.Client(transport=httpx.MockTransport(
            lambda _: httpx.Response(403, json={"detail": "test-only denied"}, headers={"access-control-allow-origin": ORIGIN})) ))
        self.addCleanup(api.close)
        api.document = app.openapi()
        with contextlib.redirect_stdout(io.StringIO()):
            api.request("GET", "/api/v1/review/reports", status=403)


class StagingGateTests(OfflineTest):
    def setUp(self):
        super().setUp()
        temporary = self.stack.enter_context(tempfile.TemporaryDirectory())
        self.path = Path(temporary) / "staging.json"
        self.config = config_record()
        self.save()

    def save(self):
        self.path.write_text(json.dumps(self.config))

    def test_both_explicit_write_gates_required(self):
        for enabled, value in ((False, "true"), (True, ""), (True, "1"), (False, "")):
            with self.subTest(enabled=enabled, value=value), patch.dict(os.environ, {"VAAYA_SMOKE_WRITE_ENABLED": value}):
                with self.assertRaises(CheckFailed):
                    staging_config(self.path, BASE, enabled)
        with patch.dict(os.environ, {"VAAYA_SMOKE_WRITE_ENABLED": "true"}):
            self.assertEqual(staging_config(self.path, BASE, True), self.config)

    def test_unknown_and_production_targets_rejected(self):
        for changes in ({"environment": "production"}, {"allowed_api_hosts": []},
                        {"production_api_hosts": ["abc123test.execute-api.ap-south-1.amazonaws.com"]},
                        {"api_base_url": "https://other.example.test"}, {"allowed_media_hosts": []}):
            self.config = {**config_record(), **changes}
            self.save()
            with self.subTest(changes=changes), patch.dict(os.environ, {"VAAYA_SMOKE_WRITE_ENABLED": "true"}):
                with self.assertRaises(CheckFailed):
                    staging_config(self.path, BASE, True)

    def test_url_credentials_and_query_rejected(self):
        for url in ("http://example.test", "https://user:password@example.test", "https://example.test?token=secret", "https://example.test/#secret", "https://example.test/../prod"):
            with self.subTest(url=url), self.assertRaises(CheckFailed):
                validate_base_url(url)

    def test_upload_cannot_exfiltrate_to_unknown_host_or_send_role_headers(self):
        api = MagicMock()
        data = synthetic_png("TEST ONLY fixture")
        headers = {"Content-Type": "image/png", "x-amz-checksum-sha256": checksum(data)}
        for url, extra in (("https://unknown.example.test/community-reports/incoming/test", {}),
                           (f"https://{MEDIA}/unexpected-prefix/test", {}),
                           (f"https://{MEDIA}/community-reports/incoming/test", {"Authorization": "secret"})):
            with self.subTest(url=url), self.assertRaises(CheckFailed):
                put_fixture(api, self.config, {"put_url": url, "required_headers": {**headers, **extra}}, data, "/community-reports/incoming/")
        api.client.put.assert_not_called()

    def test_valid_upload_logs_no_signed_url(self):
        api = MagicMock()
        api.client.put.return_value.status_code = 200
        data = synthetic_png("TEST ONLY fixture")
        url = f"https://{MEDIA}/community-reports/incoming/test?X-Amz-Signature=SECRET-SENTINEL"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            put_fixture(api, self.config, {"put_url": url, "required_headers": {"Content-Type": "image/png", "x-amz-checksum-sha256": checksum(data)}}, data, "/community-reports/incoming/")
        self.assertNotIn("SECRET-SENTINEL", output.getvalue())
        self.assertNotIn(MEDIA, output.getvalue())

    def test_fixture_is_unique_valid_png_not_contributor_media(self):
        first = synthetic_png("TEST ONLY first")
        self.assertNotEqual(first, synthetic_png("TEST ONLY second"))
        self.assertTrue(first.startswith(b"\x89PNG\r\n\x1a\n"))
        offset = 8
        kinds = []
        while offset < len(first):
            size = struct.unpack(">I", first[offset:offset + 4])[0]
            kind = first[offset + 4:offset + 8]
            payload = first[offset + 8:offset + 8 + size]
            crc = struct.unpack(">I", first[offset + 8 + size:offset + 12 + size])[0]
            self.assertEqual(crc, zlib.crc32(kind + payload) & 0xFFFFFFFF)
            kinds.append(kind)
            offset += size + 12
        self.assertEqual(kinds, [b"IHDR", b"tEXt", b"IDAT", b"IEND"])

    def test_eventual_reads_are_bounded(self):
        read = MagicMock(side_effect=[[], [{"id": "test"}]])
        with patch("staging_workflow.time.sleep"):
            self.assertEqual(eventually(read, bool), [{"id": "test"}])
        with patch("staging_workflow.time.sleep"), self.assertRaises(CheckFailed):
            eventually(lambda: [], bool, attempts=2)

    def test_both_workflow_drivers_offline(self):
        for cleanup in (False, True):
            with self.subTest(cleanup=cleanup):
                api = MagicMock()
                api.client.put.return_value.status_code = 200
                report_id, participant_id, mission_id, member_id, batch_id = [str(uuid4()) for _ in range(5)]
                state = {"evidence": [], "batches": [], "handovers": [], "joined": False, "scanned": False}

                def request(method, route, **options):
                    body = options.get("body", {})
                    if options.get("status", 200) >= 400:
                        return {"detail": "TEST ONLY expected rejection"}
                    if route.endswith("/upload-url"):
                        prefix = "/community-reports/incoming/" if route == "/api/v1/media/upload-url" else f"/mission-evidence/incoming/{mission_id}/"
                        return {"upload_id": str(uuid4()), "put_url": f"https://{MEDIA}{prefix}test?X-Amz-Signature=NEVER-LOG",
                                "required_headers": {"Content-Type": "image/png", "x-amz-checksum-sha256": body["checksum_sha256"]}}
                    if route == "/api/v1/reports":
                        if method == "POST":
                            self.assertFalse(body["automated_moderation_consent"])
                            self.assertTrue(body["headline"].startswith("TEST ONLY"))
                            return {"report_id": report_id, "moderation_status": "pending_review"}
                        return [{"report_id": report_id}]
                    if route == "/api/v1/review/reports":
                        return [{"report_id": report_id, "moderation_assist_status": "not_requested"}]
                    if route == "/api/v1/participants/profile":
                        return {"participant_id": participant_id, "participant_profile_token": "PROFILE-SECRET-SENTINEL"}
                    if route == "/api/v1/missions":
                        self.assertTrue(body["title"].startswith("TEST ONLY"))
                        self.assertEqual((body["meeting_latitude"], body["meeting_longitude"]), (0, 0))
                        return {"mission_id": mission_id, "requires_handover": cleanup}
                    if route.endswith("/join"):
                        already = state["joined"]
                        state["joined"] = True
                        return {"member_id": member_id, "already_joined": already}
                    if route.endswith("/roster"):
                        return [{"member_id": member_id}]
                    if route.endswith("/records"):
                        return state
                    if route.endswith("/start"):
                        return {"status": "active"}
                    if route == "/api/v1/review/missions/{mission_id}":
                        return {"status": "recruiting"}
                    if route == "/api/v1/missions/{mission_id}/evidence":
                        state["evidence"].append(body)
                        return {"evidence_id": str(uuid4())}
                    if route.endswith("/batches"):
                        state["batches"].append({"status": "collected"})
                        return {"batch_id": batch_id, "label_code": "TESTONLY"}
                    if route.endswith("/batch-scans"):
                        already = state["scanned"]
                        state["scanned"] = True
                        return {"record_id": "test-only-scan", "already_scanned": already}
                    if route.endswith("/handover"):
                        self.assertNotIn("measured_weight_kg", body)
                        state["handovers"].append(body)
                        state["batches"][0]["status"] = "handed_over"
                        return {}
                    if route.endswith("/evidence/submit"):
                        return {"status": "independent_review"}
                    if route == "/api/v1/review/missions/{mission_id}/evidence":
                        return {"status": "approved_complete"}
                    if route == "/api/v1/rewards/me":
                        return {"recent_ledger": [{"mission_id": mission_id, "ledger_id": "test-only-ledger", "points_awarded": 10, "xp_awarded": 25}]}
                    return {}

                api.request.side_effect = request
                config = {**config_record(), "mission_template_id": "goa-public-space-cleanup" if cleanup else "goa-community-observation",
                          "test_handover_partner": "TEST ONLY synthetic handover"}
                output = io.StringIO()
                with patch("staging_workflow.read_only_smoke") as read_smoke, patch("staging_workflow.time.sleep"), contextlib.redirect_stdout(output):
                    run_workflow(api, config)
                read_smoke.assert_called_once_with(api)
                self.assertEqual(len(state["evidence"]), 5)
                self.assertEqual(len(state["handovers"]), int(cleanup))
                self.assertNotIn("PROFILE-SECRET-SENTINEL", output.getvalue())
                self.assertNotIn("NEVER-LOG", output.getvalue())
                self.assertTrue(all(call.args[0] in {"GET", "POST"} for call in api.request.call_args_list))
