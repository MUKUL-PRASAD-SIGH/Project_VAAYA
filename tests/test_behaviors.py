import base64
import io
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from urllib.error import URLError

from support import OfflineTest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas.report import CreateReportRequest, ReviewDecision, UploadIntentRequest
from app.schemas.mission_evidence import HandoverRequest
from app.services import media_storage, mission_repository as missions, mission_evidence_repository as evidence
from app.services import moderation_assist, reward_repository as rewards, weather_connector as weather
from app.services.destination_catalog import get_destination


CHECKSUM = base64.b64encode(bytes(32)).decode()


def mission_record(**changes):
    now = datetime.now(timezone.utc)
    return {"mission_id": "test-mission", "organizer_id": "test-steward", "status": "active",
            "destination_id": "goa", "permission_status": "confirmed", "permission_reference": "https://example.invalid/test-only-approval",
            "safety_class": "low", "steward_safety_plan": "TEST ONLY isolated synthetic scenario",
            "starts_at": (now - timedelta(minutes=1)).isoformat(), "ends_at": (now + timedelta(minutes=10)).isoformat(),
            "meeting_latitude": 0, "meeting_longitude": 0, "checkin_radius_m": 25,
            "requires_handover": True, "handover_partner": "TEST ONLY", "participant_count": 1, "batch_count": 1, **changes}


def evidence_records():
    return [{"record_type": "evidence", "stage": stage} for stage in ("baseline", "baseline", "during", "after", "after")]


class MediaTests(OfflineTest):
    def test_bad_checksums_and_media_constraints(self):
        base = {"destination_id": "goa", "zone_id": "goa-north-beach-belt", "content_type": "image/png", "size_bytes": 15, "checksum_sha256": CHECKSUM}
        UploadIntentRequest(**base)
        for changes in ({"checksum_sha256": "bad"}, {"checksum_sha256": "YQ=="}, {"size_bytes": 0},
                        {"size_bytes": 15 * 1024 * 1024 + 1}, {"content_type": "text/html"}):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                UploadIntentRequest(**{**base, **changes})
        UploadIntentRequest(**{**base, "content_type": "video/mp4", "size_bytes": 25 * 1024 * 1024})
        with self.assertRaises(ValidationError):
            UploadIntentRequest(**{**base, "content_type": "video/mp4", "size_bytes": 25 * 1024 * 1024 + 1})

    def test_consent_and_rejection_reason_required(self):
        with self.assertRaises(ValidationError):
            CreateReportRequest(upload_id="test", category="cleanliness", headline="TEST ONLY", description="Synthetic staging test", media_public_consent=False)
        with self.assertRaises(ValidationError):
            ReviewDecision(decision="rejected", reason=" ")

    def test_s3_metadata_and_signature_must_agree(self):
        record = {"object_key": "test-only", "size_bytes": 8, "content_type": "image/png", "checksum_sha256": CHECKSUM}
        client = self.mock("app.services.media_storage.s3_client").return_value
        self.mock("app.services.media_storage.media_bucket", return_value="test-only-bucket")
        good_head = {"ContentLength": 8, "ContentType": "image/png", "ChecksumSHA256": CHECKSUM}
        client.head_object.return_value = good_head
        client.get_object.return_value = {"Body": io.BytesIO(b"\x89PNG\r\n\x1a\n")}
        media_storage.verify_uploaded_media(record)
        for changes in ({"ContentLength": 9}, {"ContentType": "image/jpeg"}, {"ChecksumSHA256": "bad"}):
            with self.subTest(changes=changes), self.assertRaises(media_storage.InvalidUploadedMediaError):
                client.head_object.return_value = {**good_head, **changes}
                media_storage.verify_uploaded_media(record)
        client.head_object.return_value = good_head
        client.get_object.return_value = {"Body": io.BytesIO(b"<html>not-media</html>")}
        with self.assertRaises(media_storage.InvalidUploadedMediaError):
            media_storage.verify_uploaded_media(record)

    def test_report_upload_replay_rejected_before_storage(self):
        from app.api import reports
        self.mock("app.api.reports.get_upload_session", return_value={"status": "completed"})
        verify = self.mock("app.api.reports.verify_uploaded_media")
        payload = CreateReportRequest(upload_id="test", category="cleanliness", headline="TEST ONLY", description="Synthetic staging test", media_public_consent=True)
        with self.assertRaises(reports.UploadSessionConflictError):
            reports._complete_report(payload)
        verify.assert_not_called()

    def test_duplicate_hash_blocks_upload_intent(self):
        from app.api import reports
        self.mock("app.api.reports.get_report", return_value={"report_id": "test-only-existing"})
        create = self.mock("app.api.reports.create_upload_url")
        payload = UploadIntentRequest(destination_id="goa", zone_id="goa-north-beach-belt", content_type="image/png", size_bytes=8, checksum_sha256=CHECKSUM)
        with self.assertRaises(reports.DuplicateReportError):
            reports._create_upload_intent(payload)
        create.assert_not_called()


class WeatherTests(OfflineTest):
    def setUp(self):
        super().setUp()
        weather._cache.clear()
        self.addCleanup(weather._cache.clear)
        self.destination = get_destination("goa")

    def test_unavailable_without_invented_values(self):
        self.mock("app.services.weather_connector._fetch", side_effect=URLError("test-only outage"))
        result = weather.get_destination_weather(self.destination)
        self.assertEqual(result.status, "unavailable")
        self.assertIsNone(result.temperature)
        self.assertIsNone(result.observed_at)
        self.assertTrue(result.attribution)

    def test_stale_retains_last_timestamp(self):
        cached = weather.CachedWeather({"observed_at": "2026-12-19T00:00", "temperature": {"value": 20, "unit": "°C"}}, datetime.now(timezone.utc) - timedelta(hours=1))
        weather._cache["goa"] = cached
        self.mock("app.services.weather_connector._fetch", side_effect=URLError("test-only outage"))
        result = weather.get_destination_weather(self.destination)
        self.assertEqual(result.status, "stale")
        self.assertEqual(result.fetched_at, cached.fetched_at)
        self.assertEqual(result.temperature.value, 20)

    def test_fresh_cache_does_not_refetch(self):
        weather._cache["goa"] = weather.CachedWeather({}, datetime.now(timezone.utc))
        fetch = self.mock("app.services.weather_connector._fetch")
        self.assertEqual(weather.get_destination_weather(self.destination).status, "fresh")
        fetch.assert_not_called()


class MissionTests(OfflineTest):
    def setUp(self):
        super().setUp()
        self.current = mission_record()
        self.mock("app.services.mission_repository.get_mission", side_effect=lambda _: self.current)
        self.mock("app.services.mission_evidence_repository._require_steward", side_effect=lambda *_: self.current)
        self.mock("app.services.mission_evidence_repository._require_mission", side_effect=lambda *_: self.current)

    def test_valid_submission_and_independent_review_transitions(self):
        self.current = mission_record(status="draft", starts_at=(datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat())
        update = self.mock("app.services.mission_repository._update_status", return_value={"status": "submitted_for_review"})
        missions.submit_mission("test-mission", "test-steward")
        self.assertEqual(update.call_args.args[1:3], ("draft", "submitted_for_review"))
        missions.review_mission("test-mission", "approve", "test-reviewer", None)
        self.assertEqual(update.call_args.args[1:3], ("submitted_for_review", "recruiting"))

    def test_unsafe_or_unpermitted_drafts_cannot_submit(self):
        self.mock("app.services.mission_repository._update_status", side_effect=AssertionError("Must not write"))
        for changes in ({"permission_status": "pending"}, {"safety_class": "high"}, {"handover_partner": None}, {"starts_at": None}):
            with self.subTest(changes=changes), self.assertRaises(missions.MissionConflictError):
                self.current = mission_record(starts_at=(datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(), **changes) if "starts_at" not in changes else mission_record(**changes)
                missions.submit_mission("test-mission", "test-steward")

    def test_wrong_organizer_and_self_review_rejected(self):
        with self.assertRaises(missions.MissionPermissionError):
            missions.submit_mission("test-mission", "another-steward")
        with self.assertRaises(missions.MissionPermissionError):
            missions.review_mission("test-mission", "approve", "test-steward", None)
        with self.assertRaises(missions.MissionPermissionError):
            evidence.review_mission_evidence("test-mission", "approve", "test-steward", None)

    def test_start_only_inside_schedule(self):
        update = self.mock("app.services.mission_repository._update_status")
        missions.start_mission("test-mission", "test-steward")
        self.assertEqual(update.call_args.args[1:3], ("recruiting", "active"))
        self.current = mission_record(starts_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat())
        with self.assertRaises(missions.MissionConflictError):
            missions.start_mission("test-mission", "test-steward")

    def test_evidence_stage_minimums(self):
        self.assertTrue(evidence._has_required_evidence(evidence_records()))
        for index in (0, 2, 3):
            records = evidence_records()
            records.pop(index)
            self.assertFalse(evidence._has_required_evidence(records))

    def test_cleanup_requires_complete_handover_and_every_member_checkin(self):
        records = evidence_records() + [{"record_type": "batch", "batch_id": "test-batch", "status": "collected"}]
        self.mock("app.services.mission_evidence_repository._mission_records", side_effect=lambda _: records)
        self.mock("app.services.mission_evidence_repository.list_mission_roster", return_value=[{"member_id": "test-member"}])
        checkin = self.mock("app.services.mission_evidence_repository._has_checkin", return_value=True)
        transition = self.mock("app.services.mission_evidence_repository.transition_mission", return_value={"status": "independent_review"})
        with self.assertRaises(missions.MissionConflictError):
            evidence.submit_mission_evidence("test-mission", "test-steward")
        transition.assert_not_called()
        records[-1]["status"] = "handed_over"
        records.append({"record_type": "handover"})
        evidence.submit_mission_evidence("test-mission", "test-steward")
        self.assertEqual(transition.call_args.args[2], "independent_review")
        checkin.return_value = False
        with self.assertRaises(missions.MissionConflictError):
            evidence.submit_mission_evidence("test-mission", "test-steward")

    def test_handover_manifest_cannot_omit_batches(self):
        self.mock("app.services.mission_evidence_repository._mission_records", return_value=evidence_records() + [{"record_type": "batch", "batch_id": "expected"}])
        with self.assertRaises(missions.MissionConflictError):
            evidence.create_handover("test-mission", "test-steward", HandoverRequest(batch_ids=["wrong"]))

    def test_evidence_review_changes_and_approval(self):
        self.current = mission_record(status="independent_review")
        transition = self.mock("app.services.mission_evidence_repository.transition_mission")
        evidence.review_mission_evidence("test-mission", "request_changes", "test-reviewer", "TEST ONLY missing evidence")
        self.assertEqual(transition.call_args.args[2], "evidence_changes_requested")
        self.assertNotIn("reward_issue_status", transition.call_args.args[3])
        evidence.review_mission_evidence("test-mission", "approve", "test-reviewer", None)
        self.assertEqual(transition.call_args.args[2], "approved_complete")
        self.assertEqual(transition.call_args.args[3]["reward_issue_status"], "pending")

    def test_state_transition_uses_atomic_prior_state_condition(self):
        table = MagicMock()
        self.mock("app.services.mission_repository._tables", return_value=(table, None, "test-missions", "test-members"))
        table.update_item.return_value = {"Attributes": {"status": "active"}}
        self.assertEqual(missions.transition_mission("test-mission", "recruiting", "active", {}), {"status": "active"})
        request = table.update_item.call_args.kwargs
        self.assertIn("#prior_status = :prior_status", request["ConditionExpression"])
        self.assertEqual(request["ExpressionAttributeValues"][":prior_status"], "recruiting")
        table.update_item.side_effect = ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
        with self.assertRaises(missions.MissionConflictError):
            missions.transition_mission("test-mission", "recruiting", "active", {})


class RewardTests(OfflineTest):
    def test_nonapproved_mission_never_rewards(self):
        for status in ("rejected", "active", "independent_review", "evidence_changes_requested"):
            with self.subTest(status=status), patch("app.services.reward_repository.get_mission", return_value=mission_record(status=status)):
                with self.assertRaises(rewards.RewardIssuanceConflictError):
                    rewards.issue_mission_rewards("test-mission")

    def test_idempotent_ledger_and_monthly_cap(self):
        ledger, caps = MagicMock(), MagicMock()
        self.mock("app.services.reward_repository.transaction_client", return_value=ledger.meta.client)
        ledger.get_item.side_effect = [{}, {"Item": {"ledger_id": "already-written"}}]
        caps.get_item.return_value = {"Item": {"points_awarded": 48, "xp_awarded": 245}}
        policy = {"monthly_points_cap": 50, "points_per_mission": 10, "monthly_xp_cap": 250, "xp_per_mission": 25}
        args = (mission_record(status="approved_complete"), "test-participant", policy, ledger, caps, "test-ledger", "test-caps")
        self.assertTrue(rewards._issue_participant_reward(*args))
        self.assertFalse(rewards._issue_participant_reward(*args))
        ledger.meta.client.transact_write_items.assert_called_once()
        transaction = ledger.meta.client.transact_write_items.call_args.kwargs["TransactItems"]
        item = transaction[-1]["Put"]
        self.assertEqual(item["ConditionExpression"], "attribute_not_exists(ledger_id)")
        self.assertEqual(item["Item"]["points_awarded"], {"N": "2"})
        self.assertEqual(item["Item"]["xp_awarded"], {"N": "5"})

    def test_concurrent_retry_does_not_duplicate_reward(self):
        ledger, caps = MagicMock(), MagicMock()
        self.mock("app.services.reward_repository.transaction_client", return_value=ledger.meta.client)
        ledger.get_item.side_effect = [{}, {"Item": {"ledger_id": "concurrent-winner"}}]
        caps.get_item.return_value = {}
        ledger.meta.client.transact_write_items.side_effect = ClientError({"Error": {"Code": "TransactionCanceledException"}}, "TransactWriteItems")
        self.assertFalse(rewards._issue_participant_reward(mission_record(), "test-participant", rewards.reward_policy(), ledger, caps, "ledger", "caps"))
        ledger.meta.client.transact_write_items.assert_called_once()


class OptionalAITests(OfflineTest):
    def test_enabled_bedrock_uses_only_simulated_curated_context(self):
        from app.services import trip_explanation
        client = self.mock("app.services.trip_explanation._bedrock_client").return_value
        client.converse.return_value = {"output": {"message": {"content": [{"text": "TEST ONLY simulated explanation."}]}}}
        with patch.dict(os.environ, {"VAAYA_ENABLE_BEDROCK_TRIP_EXPLANATIONS": "true", "VAAYA_BEDROCK_MODEL_ID": "test-only-model"}):
            with TestClient(app) as local:
                response = local.post("/api/v1/trip-impact/explanation", json={"destination_id": "goa", "impacted_place_id": "goa-arambol-beach", "event_label": "DEMO / SIMULATED"})
        self.assertEqual(response.status_code, 200)
        prompt = client.converse.call_args.kwargs
        self.assertIn("explicitly simulated", prompt["system"][0]["text"])
        context = prompt["messages"][0]["content"][0]["text"]
        self.assertIn("DEMO / SIMULATED", context)
        self.assertNotIn("saved_trip", context)

    def test_no_optin_and_disabled_never_create_client(self):
        client = self.mock("app.services.moderation_assist._rekognition_client")
        args = {"bucket": "test-only", "object_key": "test-only", "content_type": "image/png", "report_id": "test-only"}
        self.assertEqual(moderation_assist.begin_assist(**args, opted_in=True)["status"], "disabled")
        with patch.dict(os.environ, {"VAAYA_ENABLE_REKOGNITION_MODERATION": "true"}):
            self.assertEqual(moderation_assist.begin_assist(**args, opted_in=False)["status"], "not_requested")
        client.assert_not_called()

    def test_enabled_optin_results_are_reviewer_only(self):
        from app.api.reports import _report_view
        client = self.mock("app.services.moderation_assist._rekognition_client").return_value
        client.detect_moderation_labels.return_value = {"ModerationLabels": [{"Name": "TEST ONLY label", "Confidence": 80}]}
        with patch.dict(os.environ, {"VAAYA_ENABLE_REKOGNITION_MODERATION": "true"}):
            assist = moderation_assist.begin_assist(bucket="test-only", object_key="test-only", content_type="image/png", report_id="test-only", opted_in=True)
        self.assertEqual(assist["status"], "completed")
        self.mock("app.api.reports.create_media_view_url", return_value="https://example.invalid/test-only")
        record = {"report_id": "test", "destination_id": "goa", "zone_id": "goa-north-beach-belt", "category": "cleanliness",
                  "headline": "TEST ONLY", "description": "TEST ONLY", "content_type": "image/png", "size_bytes": 8,
                  "capture_session_id": "test", "received_at": datetime.now(timezone.utc).isoformat(), "moderation_status": "pending_review",
                  "trust_status": "community_reported", "object_key": "test", "moderation_assist_status": assist["status"], "moderation_assist_labels": assist["labels"]}
        self.assertEqual(_report_view(record).moderation_assist_labels, [])
        self.assertEqual(len(_report_view(record, include_moderation_assist=True).moderation_assist_labels), 1)

    def test_disabled_opted_in_report_still_completes_without_model(self):
        from app.api.reports import _complete_report
        self.mock("app.api.reports.get_upload_session", return_value={"status": "pending", "expires_at": int(datetime.now(timezone.utc).timestamp()) + 60,
                  "destination_id": "goa", "zone_id": "goa-north-beach-belt", "content_type": "image/png", "size_bytes": 8,
                  "checksum_sha256": CHECKSUM, "capture_session_id": "test", "object_key": "test"})
        for name in ("verify_uploaded_media", "discard_media_object", "complete_report_transaction"):
            self.mock("app.api.reports." + name)
        self.mock("app.api.reports.promote_uploaded_media", return_value="test-record")
        self.mock("app.api.reports.media_bucket", return_value="test-only")
        self.mock("app.api.reports.create_media_view_url", return_value="https://example.invalid/test-only")
        updated = self.mock("app.api.reports.update_moderation_assist", return_value=None)
        model = self.mock("app.services.moderation_assist._rekognition_client")
        result = _complete_report(CreateReportRequest(upload_id="test", category="cleanliness", headline="TEST ONLY", description="Synthetic staging test", media_public_consent=True, automated_moderation_consent=True))
        self.assertEqual(result.moderation_status, "pending_review")
        self.assertEqual(updated.call_args.args[1]["status"], "disabled")
        model.assert_not_called()
