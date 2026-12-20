import copy
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from support import OfflineTest
from app.write_access import write_access_status


class WriteAccessTests(OfflineTest):
    def setUp(self):
        super().setUp()
        self.now = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
        self.mock("app.write_access._now", return_value=self.now)
        self.settings = {
            "AWS_LAMBDA_FUNCTION_NAME": "test-only-function",
            "VAAYA_API_ID": "test-only-api",
            "VAAYA_WRITE_ACCESS_MODE": "isolated-staging",
            "VAAYA_STAGING_WRITE_SOURCE_IPS": "192.0.2.10,2001:db8::1",
            "VAAYA_STAGING_WRITE_APPROVED_AT": self.now.isoformat(),
        }
        self.scope = {"type": "http", "method": "POST", "headers": [], "aws.event": {
            "version": "2.0", "requestContext": {"apiId": "test-only-api", "http": {"method": "POST", "sourceIp": "192.0.2.10"}}}}

    def test_approved_source_allowed_for_less_than_24_hours(self):
        with patch.dict(os.environ, self.settings):
            self.assertIsNone(write_access_status(self.scope))
            self.scope["aws.event"]["requestContext"]["http"]["sourceIp"] = "2001:0db8:0:0::1"
            self.assertIsNone(write_access_status(self.scope))

    def test_unapproved_source_blocked_even_with_spoofed_forwarding_headers(self):
        self.scope["aws.event"]["requestContext"]["http"]["sourceIp"] = "192.0.2.99"
        self.scope["headers"] = [(b"x-forwarded-for", b"192.0.2.10"), (b"forwarded", b"for=192.0.2.10")]
        with patch.dict(os.environ, self.settings):
            self.assertEqual(write_access_status(self.scope), 403)

    def test_disabled_unknown_or_missing_mode_fails_closed_in_lambda(self):
        for mode in ("", "disabled", "public", "local"):
            with self.subTest(mode=mode), patch.dict(os.environ, {**self.settings, "VAAYA_WRITE_ACCESS_MODE": mode}):
                self.assertEqual(write_access_status(self.scope), 503)

    def test_expired_future_naive_or_malformed_approval_rejected(self):
        approvals = [(self.now - timedelta(hours=24)).isoformat(), (self.now + timedelta(seconds=1)).isoformat(), "2026-12-19T12:00:00", "invalid", ""]
        for approval in approvals:
            with self.subTest(approval=approval), patch.dict(os.environ, {**self.settings, "VAAYA_STAGING_WRITE_APPROVED_AT": approval}):
                self.assertEqual(write_access_status(self.scope), 503)

    def test_missing_wrong_or_malformed_gateway_context_fails_closed(self):
        for event in (None, {}, {"version": "1.0"}, {"version": "2.0", "requestContext": {"apiId": "another-api", "http": {"method": "POST", "sourceIp": "192.0.2.10"}}}):
            with self.subTest(event=event), patch.dict(os.environ, self.settings):
                scope = {**self.scope, "aws.event": event}
                self.assertEqual(write_access_status(scope), 503)

    def test_invalid_or_overbroad_source_config_fails_closed(self):
        for value in ("", "192.0.2.0/24", "0.0.0.0/0", "not-an-ip", ",192.0.2.10", ",".join(f"192.0.2.{index}" for index in range(1, 22))):
            with self.subTest(value=value), patch.dict(os.environ, {**self.settings, "VAAYA_STAGING_WRITE_SOURCE_IPS": value}):
                self.assertEqual(write_access_status(self.scope), 503)

    def test_reads_and_preflight_still_work_when_writes_disabled(self):
        with patch.dict(os.environ, {**self.settings, "VAAYA_WRITE_ACCESS_MODE": "disabled"}):
            for method in ("GET", "HEAD", "OPTIONS"):
                self.assertIsNone(write_access_status({**self.scope, "method": method}))

    def test_local_dev_does_not_require_cloud_configuration(self):
        self.assertIsNone(write_access_status({"type": "http", "method": "POST"}))

    def test_mangum_gateway_scope_and_cors_integration(self):
        import json
        from handler import handler

        event = {"version": "2.0", "routeKey": "$default", "rawPath": "/api/v1/participants/profile", "rawQueryString": "",
                 "headers": {"host": "test-only.execute-api.ap-south-1.amazonaws.com", "origin": "http://localhost:5173"},
                 "requestContext": {"apiId": "test-only-api", "http": {"method": "POST", "sourceIp": "192.0.2.10", "path": "/api/v1/participants/profile", "protocol": "HTTP/1.1"}},
                 "body": "", "isBase64Encoded": False}
        with patch.dict(os.environ, {**self.settings, "VAAYA_WRITE_ACCESS_MODE": "disabled"}):
            response = handler(event, {})
        self.assertEqual(response["statusCode"], 503)
        self.assertEqual(response["headers"]["access-control-allow-origin"], "http://localhost:5173")
        create = self.mock("app.api.participants.create_participant_profile", return_value=({"participant_id": "test-only-profile", "created_at": self.now.isoformat()}, "test-only-token"))
        self.mock("app.rate_limit.check_and_increment", return_value=(True, 0))
        with patch.dict(os.environ, self.settings):
            response = handler(event, {})
        self.assertEqual(response["statusCode"], 201)
        create.assert_called_once()
        event["requestContext"]["http"]["sourceIp"] = "192.0.2.99"
        with patch.dict(os.environ, self.settings):
            self.assertEqual(handler(event, {})["statusCode"], 403)
        self.assertEqual(create.call_count, 1)
