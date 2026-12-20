import io
import json
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from urllib.error import URLError

from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from PIL import Image

from support import OfflineTest
from app.main import app
from app.rate_limit import RateRule, check_and_increment, match_rate_rule
from app.services import media_storage, mission_evidence_repository as evidence, mission_repository as missions, report_repository as reports, weather_connector as weather
from app.services.destination_catalog import get_destination


class SecurityAndReliabilityTests(OfflineTest):
    def test_presigned_upload_url_binds_content_length(self):
        client = self.mock("app.services.media_storage.s3_client").return_value
        self.mock("app.services.media_storage.media_bucket", return_value="test-only-bucket")
        client.generate_presigned_url.return_value = "https://example.invalid/put"
        record = {
            "object_key": "community-reports/incoming/goa/test",
            "content_type": "image/png",
            "size_bytes": 1234,
            "checksum_sha256": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
        }
        url = media_storage.create_upload_url(record)
        self.assertEqual(url, "https://example.invalid/put")
        params = client.generate_presigned_url.call_args.kwargs["Params"]
        self.assertEqual(params["ContentLength"], 1234)
        self.assertEqual(params["ContentType"], "image/png")

    def test_sanitize_image_bytes_strips_exif_and_rejects_corrupt_payload(self):
        buf = io.BytesIO()
        img = Image.new("RGB", (8, 8), color=(10, 20, 30))
        exif = img.getexif()
        exif[271] = "TestCamera"
        exif[0x8825] = {1: "N", 2: (15.0, 30.0, 0.0)}
        img.save(buf, format="JPEG", exif=exif.tobytes())

        cleaned = media_storage.sanitize_image_bytes(buf.getvalue(), "image/jpeg")
        with Image.open(io.BytesIO(cleaned)) as out:
            self.assertEqual(len(out.getexif()), 0)

        with self.assertRaises(media_storage.InvalidUploadedMediaError):
            media_storage.sanitize_image_bytes(b"\xff\xd8\xffnot-a-valid-jpeg", "image/jpeg")

    def test_promote_uploaded_media_sanitizes_image_and_preserves_key(self):
        buf = io.BytesIO()
        Image.new("RGB", (4, 4), color=(255, 0, 0)).save(buf, format="PNG")
        raw = buf.getvalue()
        client = self.mock("app.services.media_storage.s3_client").return_value
        self.mock("app.services.media_storage.media_bucket", return_value="test-only-bucket")
        client.get_object.return_value = {"Body": io.BytesIO(raw)}
        record = {
            "destination_id": "goa",
            "object_key": "community-reports/incoming/goa/u1",
            "content_type": "image/png",
            "size_bytes": len(raw),
            "checksum_sha256": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
        }
        key = media_storage.promote_uploaded_media(record, "r1")
        self.assertEqual(key, "community-reports/records/goa/r1")
        client.put_object.assert_called_once()
        client.copy_object.assert_not_called()

    def test_rate_limiter_matches_exact_and_parameterized_routes(self):
        self.assertIsNotNone(match_rate_rule("POST", "/api/v1/media/upload-url"))
        self.assertIsNotNone(match_rate_rule("POST", "/api/v1/missions/m-123/join"))
        self.assertIsNotNone(match_rate_rule("POST", "/api/v1/missions/m-123/evidence"))
        self.assertIsNone(match_rate_rule("GET", "/api/v1/destinations"))

    def test_rate_limiter_enforces_limit_and_fails_closed(self):
        table = MagicMock()
        resource = self.mock("app.rate_limit.dynamodb_resource").return_value
        resource.Table.return_value = table
        rule = RateRule("upload-intent", limit=2, window_seconds=60)
        with patch.dict(os.environ, {"VAAYA_RATE_LIMITS_TABLE": "rate-limits-test"}):
            allowed, retry_after = check_and_increment(rule, "192.0.2.10", now_epoch=125)
            self.assertTrue(allowed)
            self.assertEqual(retry_after, 0)

            table.update_item.side_effect = ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
            allowed, retry_after = check_and_increment(rule, "192.0.2.10", now_epoch=125)
            self.assertFalse(allowed)
            self.assertEqual(retry_after, 55)

    def test_rate_limit_middleware_blocks_unapproved_burst_with_429(self):
        table = MagicMock()
        table.update_item.side_effect = ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
        self.mock("app.rate_limit.dynamodb_resource").return_value.Table.return_value = table
        with patch.dict(os.environ, {"VAAYA_RATE_LIMITS_TABLE": "rate-limits-test"}):
            with TestClient(app) as client:
                response = client.post("/api/v1/participants/profile")
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response.headers)

    def test_security_headers_and_operator_token_uniqueness(self):
        with TestClient(app) as client:
            health = client.get("/health")
            self.assertEqual(health.headers.get("x-content-type-options"), "nosniff")
            self.assertEqual(health.headers.get("x-frame-options"), "DENY")
            self.assertEqual(health.headers.get("referrer-policy"), "strict-origin-when-cross-origin")

            with patch.dict(os.environ, {"VAAYA_STEWARD_TOKEN": os.environ["VAAYA_REVIEWER_TOKEN"]}):
                resp = client.get("/api/v1/review/reports", headers={"X-VAAYA-Reviewer-Token": os.environ["VAAYA_REVIEWER_TOKEN"]})
                self.assertEqual(resp.status_code, 503)

    def test_list_public_missions_uses_status_prefix_queries_and_pagination(self):
        table = MagicMock()
        table.query.side_effect = [
            {"Items": [{"mission_id": "m1", "starts_at": "2026-12-21T00:00:00+00:00"}], "LastEvaluatedKey": {"k": 1}},
            {"Items": [{"mission_id": "m2", "starts_at": "2026-12-20T00:00:00+00:00"}]},
            {"Items": []},
            {"Items": []},
            {"Items": []},
        ]
        self.mock("app.services.mission_repository._tables", return_value=(table, None, "m", "mm"))
        items = missions.list_public_missions("goa")
        self.assertEqual([item["mission_id"] for item in items], ["m2", "m1"])
        self.assertEqual(table.query.call_count, 5)

    def test_list_public_reports_paginates_when_zone_filtered(self):
        table = MagicMock()
        table.query.side_effect = [
            {"Items": [{"report_id": "r1"}], "LastEvaluatedKey": {"k": 1}},
            {"Items": [{"report_id": "r2"}]},
        ]
        self.mock("app.services.report_repository._tables", return_value=(table, None, "r", "u"))
        items = reports.list_public_reports("goa", "goa-north-beach-belt", limit=2)
        self.assertEqual([item["report_id"] for item in items], ["r1", "r2"])
        self.assertEqual(table.query.call_count, 2)

    def test_record_checkin_rejects_missing_meeting_point_cleanly(self):
        from app.schemas.mission_evidence import MissionCheckinRequest

        self.mock("app.services.mission_evidence_repository._require_mission", return_value={
            "mission_id": "m1",
            "status": "active",
            "starts_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
            "ends_at": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat(),
            "meeting_latitude": None,
            "meeting_longitude": None,
            "checkin_radius_m": None,
        })
        self.mock("app.services.mission_evidence_repository._require_member")
        req = MissionCheckinRequest(
            member_id="mem-1",
            participant_id="p" * 32,
            participant_profile_token="t" * 32,
            checkpoint="arrival",
            latitude=15.5,
            longitude=73.8,
            accuracy_m=10.0,
        )
        with self.assertRaises(missions.MissionConflictError):
            evidence.record_checkin("m1", req)

    def test_weather_shared_cache_serves_stale_when_upstream_fails(self):
        weather._cache.clear()
        self.addCleanup(weather._cache.clear)
        table = MagicMock()
        stale_time = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        table.get_item.return_value = {
            "Item": {
                "entity_key": "weather#goa",
                "fetched_at": stale_time,
                "payload": json.dumps({
                    "observed_at": "2026-12-19T12:00",
                    "temperature": {"value": 24.5, "unit": "°C"},
                }),
            }
        }
        self.mock("app.services.weather_connector.dynamodb_resource").return_value.Table.return_value = table
        self.mock("app.services.weather_connector._fetch", side_effect=URLError("outage"))
        with patch.dict(os.environ, {"VAAYA_WEATHER_CACHE_TABLE": "weather-cache-test"}):
            result = weather.get_destination_weather(get_destination("goa"))
        self.assertEqual(result.status, "stale")
        self.assertEqual(result.temperature.value, 24.5)

    def test_weather_shared_cache_item_does_not_pollute_status_index(self):
        weather._cache.clear()
        self.addCleanup(weather._cache.clear)
        table = MagicMock()
        fresh = weather.CachedWeather(payload={"temp": 22}, fetched_at=datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc))
        self.mock("app.services.weather_connector.dynamodb_resource").return_value.Table.return_value = table
        with patch.dict(os.environ, {"VAAYA_WEATHER_CACHE_TABLE": "weather-cache-test"}):
            weather._write_shared_cache("goa", fresh)
        item = table.put_item.call_args.kwargs["Item"]
        self.assertEqual(item["entity_key"], "weather#goa")
        self.assertNotIn("status", item)
        self.assertNotIn("last_checked_at", item)
        self.assertIsInstance(item["expires_at"], int)

    def test_rate_limiter_fails_closed_in_deployed_staging_without_table(self):
        from app.rate_limit import _limiter_required

        with patch.dict(
            os.environ,
            {
                "AWS_LAMBDA_FUNCTION_NAME": "vaaya-api-test",
                "VAAYA_WRITE_ACCESS_MODE": "isolated-staging",
                "VAAYA_RATE_LIMITS_TABLE": "",
            },
            clear=False,
        ):
            self.assertTrue(_limiter_required())
            with self.assertRaises(RuntimeError):
                check_and_increment(RateRule("profile-create", limit=5, window_seconds=3600), "203.0.113.5", now_epoch=100)
        with patch.dict(
            os.environ,
            {
                "AWS_LAMBDA_FUNCTION_NAME": "",
                "VAAYA_API_ID": "test-only-api",
                "VAAYA_WRITE_ACCESS_MODE": "isolated-staging",
                "VAAYA_RATE_LIMITS_TABLE": "",
            },
            clear=False,
        ):
            self.assertTrue(_limiter_required())
            with self.assertRaises(RuntimeError):
                check_and_increment(RateRule("profile-create", limit=5, window_seconds=3600), "203.0.113.5", now_epoch=100)
