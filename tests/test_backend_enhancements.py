import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

from support import OfflineTest
from app.connectors.common import UnsafeFeedError, validate_feed_url
from app.connectors.imd_weather_alerts import parse_imd_rss_events
from app.connectors.sachet_cap import parse_sachet_cap_events
from app.connectors.traffic_ocr import classify_ocr_advisory, extract_advisory_text
from app.main import app
from app.services import (
    demo_voucher_repository as vouchers,
    reward_repository as rewards,
    status_engine,
    status_repository,
    weather_connector as weather,
)
from app.workers import ingestion_worker


class BackendReliabilityEnhancementTests(OfflineTest):
    def test_destination_impact_reads_preaggregated_counter_without_n_plus_one(self):
        ledger_table = MagicMock()
        caps_table = MagicMock()
        caps_table.get_item.return_value = {
            "Item": {
                "participant_month_id": "impact#goa",
                "counter_version": 1,
                "approved_missions": 4,
                "verified_participations": 12,
                "verified_evidence_items": 20,
                "reviewed_handovers": 4,
                "handed_over_batches": 8,
                "reported_weight_kg": Decimal("42.5"),
                "impact_points_awarded": 120,
                "demo_voucher_redemptions": 3,
            }
        }
        self.mock("app.services.reward_repository._reward_tables", return_value=(ledger_table, caps_table, "ledger", "caps"))
        boto_res = self.mock("app.services.reward_repository.boto3.resource")
        with patch.dict("os.environ", {"VAAYA_MISSIONS_TABLE": "missions"}):
            impact = rewards.get_destination_impact("goa")

        self.assertEqual(impact["approved_missions"], 4)
        self.assertEqual(impact["verified_participations"], 12)
        self.assertEqual(impact["reported_weight_kg"], 42.5)
        self.assertEqual(impact["impact_points_awarded"], 120)
        self.assertEqual(impact["demo_voucher_redemptions"], 3)
        boto_res.assert_not_called()
        ledger_table.query.assert_not_called()

        caps_table.get_item.return_value["Item"].pop("reported_weight_kg")
        with patch.dict("os.environ", {"VAAYA_MISSIONS_TABLE": "missions"}):
            impact_no_weight = rewards.get_destination_impact("goa")
        self.assertIsNone(impact_no_weight["reported_weight_kg"])

    def test_destination_impact_recomputes_with_indexed_query_and_seeds_counter(self):
        ledger_table = MagicMock()
        ledger_table.query.return_value = {"Items": [{"points_awarded": 10}, {"points_awarded": 20}]}
        caps_table = MagicMock()
        caps_table.get_item.return_value = {}
        missions_table = MagicMock()
        missions_table.query.return_value = {
            "Items": [{"mission_id": "m1", "destination_id": "goa", "status": "approved_complete"}]
        }

        self.mock("app.services.reward_repository._reward_tables", return_value=(ledger_table, caps_table, "ledger", "caps"))
        self.mock("app.services.reward_repository.boto3.resource").return_value.Table.return_value = missions_table
        self.mock("app.services.reward_repository.list_mission_roster", return_value=[{"member_id": "u1"}])
        self.mock("app.services.reward_repository.list_mission_records", return_value=[
            {"record_type": "evidence"},
            {"record_type": "batch", "status": "handed_over"},
            {"record_type": "handover"},
        ])
        self.mock("app.services.reward_repository.count_demo_voucher_redemptions", return_value=2)

        with patch.dict("os.environ", {"VAAYA_MISSIONS_TABLE": "missions"}):
            impact = rewards.get_destination_impact("goa")

        self.assertEqual(impact["approved_missions"], 1)
        self.assertEqual(impact["verified_participations"], 1)
        self.assertEqual(impact["verified_evidence_items"], 1)
        self.assertEqual(impact["reviewed_handovers"], 1)
        self.assertEqual(impact["handed_over_batches"], 1)
        self.assertIsNone(impact["reported_weight_kg"])
        self.assertEqual(impact["impact_points_awarded"], 30)
        self.assertEqual(impact["demo_voucher_redemptions"], 2)
        self.assertEqual(missions_table.query.call_args.kwargs["IndexName"], "destination-missions-index")
        self.assertNotIn("FilterExpression", missions_table.query.call_args.kwargs)
        caps_table.update_item.assert_called_once()
        self.assertIn("attribute_not_exists(counter_version)", caps_table.update_item.call_args.kwargs["ConditionExpression"])

    def test_destination_impact_seed_aborts_if_marking_mission_fails(self):
        ledger_table = MagicMock()
        ledger_table.query.return_value = {"Items": []}
        caps_table = MagicMock()
        caps_table.get_item.return_value = {}
        missions_table = MagicMock()
        missions_table.query.return_value = {
            "Items": [{"mission_id": "m1", "destination_id": "goa", "status": "approved_complete"}]
        }
        missions_table.update_item.side_effect = ClientError(
            {"Error": {"Code": "AccessDeniedException"}}, "UpdateItem"
        )
        self.mock("app.services.reward_repository._reward_tables", return_value=(ledger_table, caps_table, "ledger", "caps"))
        self.mock("app.services.reward_repository.boto3.resource").return_value.Table.return_value = missions_table
        self.mock("app.services.reward_repository.list_mission_roster", return_value=[])
        self.mock("app.services.reward_repository.list_mission_records", return_value=[])
        self.mock("app.services.reward_repository.count_demo_voucher_redemptions", return_value=0)

        with patch.dict("os.environ", {"VAAYA_MISSIONS_TABLE": "missions"}):
            impact = rewards.get_destination_impact("goa")

        self.assertEqual(impact["approved_missions"], 1)
        caps_table.update_item.assert_not_called()

    def test_destination_impact_seed_returns_fresh_counter_if_seed_condition_fails(self):
        ledger_table = MagicMock()
        ledger_table.query.return_value = {"Items": [{"points_awarded": 10}]}
        caps_table = MagicMock()
        fresh_counter = {
            "participant_month_id": "impact#goa",
            "counter_version": 1,
            "approved_missions": 7,
            "verified_participations": 21,
            "verified_evidence_items": 42,
            "reviewed_handovers": 7,
            "handed_over_batches": 12,
            "reported_weight_kg": Decimal("18.25"),
            "impact_points_awarded": 70,
            "demo_voucher_redemptions": 4,
        }
        caps_table.get_item.side_effect = [{}, {"Item": fresh_counter}]
        caps_table.update_item.side_effect = ClientError(
            {"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem"
        )
        missions_table = MagicMock()
        missions_table.query.return_value = {
            "Items": [{"mission_id": "m1", "destination_id": "goa", "status": "approved_complete"}]
        }
        self.mock("app.services.reward_repository._reward_tables", return_value=(ledger_table, caps_table, "ledger", "caps"))
        self.mock("app.services.reward_repository.boto3.resource").return_value.Table.return_value = missions_table
        self.mock("app.services.reward_repository.list_mission_roster", return_value=[])
        self.mock("app.services.reward_repository.list_mission_records", return_value=[])
        self.mock("app.services.reward_repository.count_demo_voucher_redemptions", return_value=0)

        with patch.dict("os.environ", {"VAAYA_MISSIONS_TABLE": "missions"}):
            impact = rewards.get_destination_impact("goa")

        self.assertEqual(impact["approved_missions"], 7)
        self.assertEqual(impact["verified_evidence_items"], 42)
        self.assertEqual(impact["reported_weight_kg"], 18.25)
        self.assertEqual(impact["demo_voucher_redemptions"], 4)

    def test_record_mission_impact_is_idempotent_and_increments_atomically(self):
        ledger_table = MagicMock()
        caps_table = MagicMock()
        caps_table.get_item.return_value = {"Item": {"counter_version": 1}}
        self.mock("app.services.reward_repository._reward_tables", return_value=(ledger_table, caps_table, "ledger", "caps"))
        self.mock("app.services.reward_repository.list_mission_roster", return_value=[{"member_id": "u1"}, {"member_id": "u2"}])
        self.mock("app.services.reward_repository.list_mission_records", return_value=[
            {"record_type": "evidence"},
            {"record_type": "handover", "measured_weight_kg": Decimal("14.25")},
            {"record_type": "batch", "status": "handed_over"},
        ])

        mission = {"mission_id": "m-1", "destination_id": "goa", "status": "approved_complete"}
        with patch.dict("os.environ", {"VAAYA_MISSIONS_TABLE": "missions"}):
            written = rewards.record_mission_impact("m-1", mission=mission)
            self.assertTrue(written)
            caps_table.meta.client.transact_write_items.assert_called_once()
            tx_items = caps_table.meta.client.transact_write_items.call_args.kwargs["TransactItems"]
            self.assertIn("impact_counted", tx_items[0]["Update"]["UpdateExpression"])
            self.assertIn("reported_weight_kg :wt", tx_items[1]["Update"]["UpdateExpression"])

            self.assertFalse(rewards.record_mission_impact("m-1", mission={**mission, "impact_counted": True}))

            caps_table.meta.client.transact_write_items.side_effect = ClientError(
                {"Error": {"Code": "TransactionCanceledException"}}, "TransactWriteItems"
            )
            self.assertFalse(rewards.record_mission_impact("m-1", mission=mission))

    def test_redeem_demo_voucher_increments_impact_only_on_first_redemption(self):
        table = MagicMock()
        table.get_item.return_value = {
            "Item": {
                "record_id": "voucher#CODE-1",
                "record_type": "issue",
                "participant_id": "p1",
                "destination_id": "goa",
                "offer_id": "goa-refill-stop",
                "status": "issued",
            }
        }
        self.mock("app.services.demo_voucher_repository._records_table", return_value=(table, "vouchers"))
        inc = self.mock("app.services.reward_repository.increment_demo_voucher_redemption_impact")

        first = vouchers.redeem_demo_voucher("code-1")
        self.assertFalse(first["already_redeemed"])
        inc.assert_called_once_with("goa")

        inc.reset_mock()
        table.get_item.return_value = {
            "Item": {
                "record_id": "voucher#CODE-1",
                "record_type": "issue",
                "destination_id": "goa",
                "status": "redeemed",
                "redeemed_at": "2026-12-20T00:00:00+00:00",
            }
        }
        replay = vouchers.redeem_demo_voucher("code-1")
        self.assertTrue(replay["already_redeemed"])
        inc.assert_not_called()

    def test_weather_shared_cache_writes_ttl(self):
        weather._cache.clear()
        table = MagicMock()
        fresh = weather.CachedWeather(payload={"temp": 22}, fetched_at=datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc))
        self.mock("app.services.weather_connector.dynamodb_resource").return_value.Table.return_value = table
        with patch.dict("os.environ", {"VAAYA_WEATHER_CACHE_TABLE": "dest-status"}):
            weather._write_shared_cache("goa", fresh)
        put_item = table.put_item.call_args.kwargs["Item"]
        self.assertEqual(put_item["entity_key"], "weather#goa")
        self.assertIsInstance(put_item["expires_at"], int)


class RealtimeStatusPipelineTests(OfflineTest):
    def test_status_engine_non_collapsing_precedence_and_expiry(self):
        now = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
        future = (now + timedelta(hours=4)).isoformat()
        past = (now - timedelta(hours=1)).isoformat()

        closure = {
            "status": "closed",
            "evidence_class": "confirmed",
            "confidence_score": 0.95,
            "ingested_at": now.isoformat(),
            "effective_to": future,
            "reason": "Official closure",
        }
        alert = {
            "status": "at_risk",
            "evidence_class": "risk_alert",
            "confidence_score": 0.85,
            "ingested_at": now.isoformat(),
            "effective_to": future,
            "reason": "IMD heavy rain alert",
        }
        restriction = {
            "status": "restricted",
            "evidence_class": "restricted",
            "confidence_score": 0.9,
            "ingested_at": now.isoformat(),
            "effective_to": future,
            "reason": "One-way convoy restriction",
        }
        expired_closure = {**closure, "effective_to": past}

        self.assertEqual(status_engine.resolve_display_status([alert, restriction, closure], now)[:2], ("closed", "confirmed"))
        self.assertEqual(status_engine.resolve_display_status([alert, restriction, expired_closure], now)[:2], ("restricted", "restricted"))
        self.assertEqual(status_engine.resolve_display_status([alert, expired_closure], now)[:2], ("at_risk", "risk_alert"))
        self.assertEqual(status_engine.resolve_display_status([expired_closure], now)[:2], ("unknown", "unknown_stale"))

        conf = status_engine.compute_confidence("ndma_sachet", freshness=1.0, directness=0.9, corroboration=1.0)
        self.assertEqual(conf, 0.765)

    def test_sachet_cap_and_imd_rss_parsers_and_xxe_safety(self):
        now = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
        future = (now + timedelta(hours=6)).isoformat()
        past = (now - timedelta(hours=2)).isoformat()

        cap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
        <feed>
          <alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
            <identifier>CAP-ACTIVE-1</identifier>
            <sender>NDMA-SACHET</sender>
            <sent>{now.isoformat()}</sent>
            <info>
              <event>Heavy Snowfall</event>
              <severity>Severe</severity>
              <urgency>Expected</urgency>
              <effective>{now.isoformat()}</effective>
              <expires>{future}</expires>
              <headline>Snow accumulation alert for Tangmarg and Gulmarg</headline>
              <description>Slippery road conditions near Tangmarg.</description>
              <web>https://sachet.ndma.gov.in/</web>
              <area><areaDesc>Baramulla / Tangmarg / Gulmarg</areaDesc></area>
            </info>
          </alert>
          <alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
            <identifier>CAP-EXPIRED</identifier>
            <sent>{past}</sent>
            <info>
              <event>Old Alert</event>
              <expires>{past}</expires>
              <headline>Expired Goa advisory</headline>
              <area><areaDesc>Goa</areaDesc></area>
            </info>
          </alert>
        </feed>""".encode("utf-8")

        cap_events = parse_sachet_cap_events(cap_xml, "s3://raw-bucket/raw/sachet/snap.xml", fetched_at=now)
        self.assertTrue(cap_events)
        self.assertTrue(all(e["source_authority"] == "ndma_sachet" and e["evidence_class"] == "risk_alert" for e in cap_events))
        self.assertTrue(any(e["entity_key"] == "route#tangmarg-gulmarg" for e in cap_events))
        self.assertFalse(any("Expired Goa" in e["reason"] for e in cap_events))

        imd_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0" xmlns:cap="urn:oasis:names:tc:emergency:cap:1.2">
          <channel>
            <item>
              <title>Heavy Rain Warning for North Goa</title>
              <description>Squally weather expected along Panaji coast.</description>
              <link>https://cap-sources.s3.amazonaws.com/in-imd-en/item1.xml</link>
              <pubDate>{now.isoformat()}</pubDate>
              <cap:expires>{future}</cap:expires>
            </item>
          </channel>
        </rss>""".encode("utf-8")
        imd_events = parse_imd_rss_events(imd_xml, "s3://raw-bucket/raw/imd/snap.xml", fetched_at=now)
        self.assertTrue(imd_events)
        self.assertEqual(imd_events[0]["source_authority"], "imd_cap")
        self.assertEqual(imd_events[0]["destination_id"], "goa")

        with self.assertRaises(UnsafeFeedError):
            parse_sachet_cap_events(b'<!DOCTYPE foo [<!ENTITY xxe "bad">]><feed/>', "s3://raw/x.xml", fetched_at=now)
        with self.assertRaises(UnsafeFeedError):
            validate_feed_url("http://sachet.ndma.gov.in/CapFeed")
        with self.assertRaises(UnsafeFeedError):
            validate_feed_url("https://example.invalid/feed.xml")

    def test_traffic_ocr_promotion_requires_threshold_corridor_and_authority(self):
        client = MagicMock()
        client.detect_document_text.return_value = {
            "Blocks": [
                {"BlockType": "LINE", "Text": "NH-44 Tangmarg-Gulmarg road closed due to fresh snow.", "Confidence": 96.0},
                {"BlockType": "LINE", "Text": "Only cleared emergency vehicles permitted.", "Confidence": 94.0},
            ]
        }
        text, conf = extract_advisory_text("raw-bucket", "raw/traffic/notice.png", client=client)
        self.assertEqual(conf, 0.95)

        promoted = classify_ocr_advisory(
            text,
            conf,
            source_authority="traffic_police",
            source_url="https://example.invalid/notice",
            raw_evidence_reference="s3://raw-bucket/raw/traffic/notice.png",
        )
        self.assertTrue(promoted)
        self.assertEqual(promoted[0]["status"], "closed")
        self.assertEqual(promoted[0]["evidence_class"], "confirmed")
        self.assertFalse(promoted[0]["requires_manual_review"])

        low_conf = classify_ocr_advisory(
            text,
            0.72,
            source_authority="traffic_police",
            source_url="https://example.invalid/notice",
            raw_evidence_reference="s3://raw-bucket/raw/traffic/notice.png",
        )
        self.assertEqual(low_conf[0]["status"], "unknown")
        self.assertEqual(low_conf[0]["evidence_class"], "unverified_report")
        self.assertTrue(low_conf[0]["requires_manual_review"])

        untrusted_source = classify_ocr_advisory(
            text,
            0.97,
            source_authority="community_report",
            source_url="https://example.invalid/notice",
            raw_evidence_reference="s3://raw-bucket/raw/traffic/notice.png",
        )
        self.assertEqual(untrusted_source[0]["evidence_class"], "unverified_report")

    def test_poller_and_sqs_worker_handlers(self):
        sqs = MagicMock()
        s3 = MagicMock()
        self.mock("app.workers.ingestion_worker.boto3.client", side_effect=lambda svc, **_: sqs if svc == "sqs" else s3)
        self.mock("app.workers.ingestion_worker.get_source_monitor_state", return_value={"etag": "e1"})
        save_state = self.mock("app.workers.ingestion_worker.save_source_monitor_state")
        self.mock("app.workers.ingestion_worker.fetch_sachet_feed", return_value=(None, {"not_modified": "true"}))
        self.mock("app.workers.ingestion_worker.fetch_imd_feed", return_value=(b"<rss><channel/></rss>", {"etag": "e2", "sha256": "abc"}))
        self.mock("app.workers.ingestion_worker.parse_imd_rss_events", return_value=[{"status_event_id": "imd-1"}])

        with patch.dict("os.environ", {"VAAYA_RAW_EVIDENCE_BUCKET": "raw-bkt", "VAAYA_INGESTION_QUEUE_URL": "https://sqs.test/q"}):
            result = ingestion_worker.poller_handler()

        self.assertEqual([r["status"] for r in result["polled"]], ["not_modified", "ok"])
        s3.put_object.assert_called_once()
        sqs.send_message.assert_called_once()
        self.assertEqual(save_state.call_count, 2)

        save_event = self.mock("app.workers.ingestion_worker.save_ingested_event", return_value=True)
        sqs_result = ingestion_worker.sqs_worker_handler({
            "Records": [
                {"messageId": "m-ok", "body": json.dumps({"kind": "status_event", "event": {"status_event_id": "ev-1"}})},
                {"messageId": "m-bad", "body": "{not-json"},
            ]
        })
        self.assertEqual(sqs_result["processed_events"], 1)
        self.assertEqual(sqs_result["batchItemFailures"], [{"itemIdentifier": "m-bad"}])
        save_event.assert_called_once()

    def test_poller_fetch_error_preserves_monitor_validators(self):
        self.mock("app.workers.ingestion_worker.get_source_monitor_state", return_value={
            "etag": "e1",
            "last_modified": "lm1",
            "content_sha256": "sha1",
        })
        save_state = self.mock("app.workers.ingestion_worker.save_source_monitor_state")
        self.mock("app.workers.ingestion_worker.fetch_sachet_feed", side_effect=TimeoutError("upstream timeout"))

        result = ingestion_worker._poll_source(
            "ndma_sachet_cap",
            ingestion_worker.fetch_sachet_feed,
            ingestion_worker.parse_sachet_cap_events,
            bucket="raw-bkt",
            queue_url="https://sqs.test/q",
            sqs_client=MagicMock(),
            s3_client=MagicMock(),
        )

        self.assertEqual(result, {"source_id": "ndma_sachet_cap", "status": "fetch_error", "queued": 0})
        save_state.assert_called_once_with(
            "ndma_sachet_cap",
            status="fetch_error",
            etag="e1",
            last_modified="lm1",
            content_sha256="sha1",
            detail="TimeoutError",
        )

    def test_status_api_routes_and_storage_errors(self):
        client = self.stack.enter_context(TestClient(app))

        self.assertEqual(client.get("/api/v1/destinations/unknown/status").status_code, 404)
        self.assertEqual(client.get("/api/v1/routes/unknown-route/status").status_code, 404)
        self.assertEqual(client.get("/api/v1/alerts").status_code, 422)
        self.assertEqual(client.get("/api/v1/destinations/goa/status").status_code, 503)

        self.mock("app.api.status.get_entity_status", return_value={
            "entity_key": "destination#goa",
            "destination_id": "goa",
            "label": "Goa",
            "status": "at_risk",
            "evidence_class": "risk_alert",
            "reason": "IMD coastal squall alert",
            "confidence_score": 0.76,
            "last_checked_at": "2026-12-20T09:00:00+00:00",
            "effective_from": "2026-12-20T09:00:00+00:00",
            "effective_to": "2026-12-20T18:00:00+00:00",
            "source_url": "https://cap-sources.s3.amazonaws.com/in-imd-en/rss.xml",
            "source_authority": "imd_cap",
            "active_alerts_count": 1,
            "recent_events": [],
        })
        self.assertEqual(client.get("/api/v1/destinations/goa/status").json()["status"], "at_risk")
        self.assertEqual(client.get("/api/v1/routes/tangmarg-gulmarg/status").status_code, 200)

        self.mock("app.api.status.list_active_alerts", return_value=[])
        self.assertEqual(client.get("/api/v1/alerts", params={"destination_id": "goa"}).json(), [])

        self.mock("app.api.status.get_status_evidence", return_value=None)
        self.assertEqual(client.get("/api/v1/evidence/missing-id").status_code, 404)

        self.mock("app.api.status.get_status_evidence", return_value={
            "status_event_id": "sachet-1",
            "entity_key": "destination#gulmarg",
            "destination_id": "gulmarg",
            "status": "at_risk",
            "evidence_class": "risk_alert",
            "affected_segment": "Tangmarg",
            "reason": "Snowfall alert",
            "source_url": "https://sachet.ndma.gov.in/CapFeed",
            "source_authority": "ndma_sachet",
            "confidence_score": 0.81,
            "extraction_method": "cap_xml",
            "parser_version": "sachet_cap/1.0",
            "ingested_at": "2026-12-20T09:00:00+00:00",
            "effective_from": None,
            "effective_to": None,
            "raw_evidence_reference": "s3://raw-bucket/raw/sachet.xml",
            "presigned_evidence_url": "https://example.invalid/signed-snapshot",
            "source_published_at": None,
            "last_checked_at": "2026-12-20T09:00:00+00:00",
            "payload_sha256": "deadbeef",
        })
        ev_resp = client.get("/api/v1/evidence/sachet-1")
        self.assertEqual(ev_resp.status_code, 200)
        self.assertEqual(ev_resp.json()["raw_evidence_reference"], "s3://raw-bucket/raw/sachet.xml")

        self.mock("app.api.status.create_alert_subscription", return_value={
            "subscription_id": "sub-1",
            "entity_key": "route#tangmarg-gulmarg",
            "destination_id": "gulmarg",
            "channel": "webhook_digest",
            "status": "pending_confirmation",
            "created_at": "2026-12-20T09:00:00+00:00",
        })
        sub_resp = client.post("/api/v1/subscriptions", json={
            "entity_key": "route#tangmarg-gulmarg",
            "destination_id": "gulmarg",
            "channel": "webhook_digest",
            "endpoint_label": "alerts@example.invalid",
        })
        self.assertEqual(sub_resp.status_code, 201)
        self.assertEqual(sub_resp.json()["status"], "pending_confirmation")

    def test_status_repository_presigns_only_configured_raw_bucket(self):
        events_table = MagicMock()
        events_table.get_item.return_value = {
            "Item": {
                "status_event_id": "ev-1",
                "entity_key": "destination#goa",
                "destination_id": "goa",
                "status": "at_risk",
                "evidence_class": "risk_alert",
                "reason": "Wind alert",
                "source_url": "https://sachet.ndma.gov.in/CapFeed",
                "source_authority": "ndma_sachet",
                "confidence_score": Decimal("0.8"),
                "extraction_method": "cap_xml",
                "ingested_at": "2026-12-20T09:00:00+00:00",
                "raw_evidence_reference": "s3://raw-bucket/raw/sachet/1.xml",
            }
        }
        s3_client = MagicMock()
        s3_client.generate_presigned_url.return_value = "https://example.invalid/raw"
        self.mock("app.services.status_repository._events_table", return_value=events_table)
        self.mock("app.services.status_repository.boto3.client", return_value=s3_client)

        with patch.dict("os.environ", {"VAAYA_RAW_EVIDENCE_BUCKET": "raw-bucket"}):
            detail = status_repository.get_status_evidence("ev-1")
            self.assertEqual(detail["presigned_evidence_url"], "https://example.invalid/raw")

        with patch.dict("os.environ", {"VAAYA_RAW_EVIDENCE_BUCKET": "different-bucket"}):
            blocked = status_repository.get_status_evidence("ev-1")
            self.assertIsNone(blocked["presigned_evidence_url"])


class EndToEndBackendScenarioTests(OfflineTest):
    def test_mangum_handler_status_routes_and_gated_subscription_rate_limit(self):
        from handler import handler

        self.mock("app.api.status.get_entity_status", return_value={
            "entity_key": "destination#goa",
            "destination_id": "goa",
            "label": "Goa",
            "status": "at_risk",
            "evidence_class": "risk_alert",
            "reason": "Wind alert",
            "confidence_score": 0.78,
            "last_checked_at": "2026-12-20T09:00:00+00:00",
            "effective_from": None,
            "effective_to": None,
            "source_url": "https://sachet.ndma.gov.in/CapFeed",
            "source_authority": "ndma_sachet",
            "active_alerts_count": 1,
            "recent_events": [],
        })
        self.mock("app.api.status.create_alert_subscription", return_value={
            "subscription_id": "sub-gw-1",
            "entity_key": "destination#goa",
            "destination_id": "goa",
            "channel": "webhook_digest",
            "status": "pending_confirmation",
            "created_at": "2026-12-20T09:00:00+00:00",
        })

        def api_v2_event(method: str, path: str, *, source_ip: str = "198.51.100.10", body: dict | None = None, headers: dict | None = None):
            req_headers = {"origin": "http://localhost:5173", **(headers or {})}
            if body is not None:
                req_headers["content-type"] = "application/json"
            return {
                "version": "2.0",
                "routeKey": "$default",
                "rawPath": path,
                "rawQueryString": "",
                "headers": req_headers,
                "requestContext": {
                    "apiId": "test-api-id",
                    "http": {
                        "method": method,
                        "path": path,
                        "protocol": "HTTP/1.1",
                        "sourceIp": source_ip,
                        "userAgent": "pytest-mangum",
                    },
                },
                "body": json.dumps(body) if body is not None else None,
                "isBase64Encoded": False,
            }

        now_iso = datetime.now(timezone.utc).isoformat()
        sub_body = {
            "entity_key": "destination#goa",
            "destination_id": "goa",
            "channel": "webhook_digest",
            "endpoint_label": "ops@example.invalid",
        }
        base_env = {
            "AWS_LAMBDA_FUNCTION_NAME": "vaaya-api-test",
            "VAAYA_API_ID": "test-api-id",
            "VAAYA_ALLOWED_ORIGINS": "http://localhost:5173",
        }

        with patch.dict("os.environ", {**base_env, "VAAYA_WRITE_ACCESS_MODE": "disabled"}):
            read_resp = handler(api_v2_event("GET", "/api/v1/destinations/goa/status"), None)
            self.assertEqual(read_resp["statusCode"], 200)
            self.assertEqual(read_resp["headers"]["x-content-type-options"], "nosniff")
            self.assertEqual(read_resp["headers"]["x-frame-options"], "DENY")
            blocked = handler(api_v2_event("POST", "/api/v1/subscriptions", body=sub_body), None)
            self.assertEqual(blocked["statusCode"], 503)

        rate_table = MagicMock()
        with patch.dict(
            "os.environ",
            {
                **base_env,
                "VAAYA_WRITE_ACCESS_MODE": "isolated-staging",
                "VAAYA_STAGING_WRITE_SOURCE_IPS": "203.0.113.5",
                "VAAYA_STAGING_WRITE_APPROVED_AT": now_iso,
                "VAAYA_RATE_LIMITS_TABLE": "rate-limits",
            },
        ), patch("app.rate_limit.dynamodb_resource") as rate_res:
            rate_res.return_value.Table.return_value = rate_table
            spoofed = handler(
                api_v2_event(
                    "POST",
                    "/api/v1/subscriptions",
                    source_ip="198.51.100.99",
                    headers={"x-forwarded-for": "203.0.113.5"},
                    body=sub_body,
                ),
                None,
            )
            self.assertEqual(spoofed["statusCode"], 403)

            allowed = handler(api_v2_event("POST", "/api/v1/subscriptions", source_ip="203.0.113.5", body=sub_body), None)
            self.assertEqual(allowed["statusCode"], 201)

            rate_table.update_item.side_effect = ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem"
            )
            throttled = handler(api_v2_event("POST", "/api/v1/subscriptions", source_ip="203.0.113.5", body=sub_body), None)
            self.assertEqual(throttled["statusCode"], 429)

    def test_end_to_end_ingestion_poller_worker_api_and_expiry_lifecycle(self):
        now = datetime.now(timezone.utc)
        future = (now + timedelta(hours=4)).isoformat()

        monitor_store: dict[str, dict] = {}
        events_store: dict[str, dict] = {}
        status_store: dict[str, dict] = {}
        s3_objects: dict[tuple[str, str], bytes] = {}
        queued_messages: list[dict] = []
        sns_publishes: list[dict] = []

        class FakeTable:
            def __init__(self, name: str):
                self.name = name

            def get_item(self, Key):
                if self.name == "monitor":
                    item = monitor_store.get(Key["source_id"])
                    return {"Item": dict(item)} if item else {}
                if self.name == "status":
                    item = status_store.get(Key["entity_key"])
                    return {"Item": dict(item)} if item else {}
                if self.name == "events":
                    item = events_store.get(Key["status_event_id"])
                    return {"Item": dict(item)} if item else {}
                return {}

            def put_item(self, Item, ConditionExpression=None):
                if self.name == "monitor":
                    monitor_store[Item["source_id"]] = dict(Item)
                elif self.name == "status":
                    status_store[Item["entity_key"]] = dict(Item)
                elif self.name == "events":
                    if ConditionExpression and Item["status_event_id"] in events_store:
                        raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem")
                    events_store[Item["status_event_id"]] = dict(Item)

            def query(self, **kwargs):
                if self.name == "events":
                    expr = kwargs.get("KeyConditionExpression")
                    _, target_key = expr._values if hasattr(expr, "_values") else (None, None)
                    matched = [dict(v) for v in events_store.values() if v["entity_key"] == target_key]
                    matched.sort(key=lambda item: item["ingested_at"], reverse=True)
                    return {"Items": matched[: kwargs.get("Limit", 20)]}
                return {"Items": []}

        class FakeS3:
            def put_object(self, Bucket, Key, Body, **_kwargs):
                s3_objects[(Bucket, Key)] = Body

            def generate_presigned_url(self, _op, Params, ExpiresIn=300):
                return f"https://example.invalid/{Params['Bucket']}/{Params['Key']}?ttl={ExpiresIn}"

        class FakeSQS:
            def send_message(self, QueueUrl, MessageBody):
                queued_messages.append({"messageId": f"msg-{len(queued_messages) + 1}", "body": MessageBody})

        class FakeSNS:
            def publish(self, **kwargs):
                sns_publishes.append(kwargs)

        fake_s3 = FakeS3()
        fake_sqs = FakeSQS()
        fake_sns = FakeSNS()

        def fake_boto_client(svc, **_kwargs):
            return {"s3": fake_s3, "sqs": fake_sqs, "sns": fake_sns}[svc]

        cap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
        <feed><alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
          <identifier>E2E-GUL-1</identifier><sender>NDMA</sender><sent>{now.isoformat()}</sent>
          <info><event>Snow</event><severity>Severe</severity><urgency>Immediate</urgency>
            <effective>{now.isoformat()}</effective><expires>{future}</expires>
            <headline>Snow accumulation along Tangmarg and Gulmarg road</headline>
            <area><areaDesc>Tangmarg / Gulmarg</areaDesc></area>
          </info>
        </alert></feed>""".encode("utf-8")

        env = {
            "VAAYA_RAW_EVIDENCE_BUCKET": "raw-bucket",
            "VAAYA_INGESTION_QUEUE_URL": "https://sqs.example.invalid/ingest",
            "VAAYA_DESTINATION_STATUS_TABLE": "status",
            "VAAYA_STATUS_EVENTS_TABLE": "events",
            "VAAYA_SOURCE_MONITOR_STATE_TABLE": "monitor",
            "VAAYA_STATUS_ALERTS_TOPIC_ARN": "arn:aws:sns:ap-south-1:000000000000:alerts",
        }
        with (
            patch.dict("os.environ", env),
            patch("app.workers.ingestion_worker.boto3.client", side_effect=fake_boto_client),
            patch("app.services.status_repository.boto3.client", side_effect=fake_boto_client),
            patch("app.services.status_repository._dynamo") as fake_ddb,
            patch("app.workers.ingestion_worker.fetch_sachet_feed", side_effect=[
                (cap_xml, {"etag": "e-1", "sha256": "s1"}),
                (None, {"not_modified": "true"}),
            ]),
            patch("app.workers.ingestion_worker.fetch_imd_feed", return_value=(None, {"not_modified": "true"})),
        ):
            fake_ddb.return_value.Table.side_effect = FakeTable

            poll1 = ingestion_worker.poller_handler()
            self.assertEqual(poll1["polled"][0]["status"], "ok")
            self.assertGreaterEqual(len(queued_messages), 1)
            self.assertEqual(len(s3_objects), 1)

            worker1 = ingestion_worker.sqs_worker_handler({"Records": queued_messages})
            self.assertEqual(worker1["batchItemFailures"], [])
            self.assertGreaterEqual(len(sns_publishes), 1)

            first_sns_count = len(sns_publishes)
            poll2 = ingestion_worker.poller_handler()
            self.assertEqual(poll2["polled"][0]["status"], "not_modified")
            self.assertEqual(len(sns_publishes), first_sns_count)

            ocr_msg = {
                "messageId": "msg-ocr",
                "body": json.dumps({
                    "kind": "ocr_advisory",
                    "bucket": "raw-bucket",
                    "key": "raw/traffic/tangmarg-closure.png",
                    "entity_key": "route#tangmarg-gulmarg",
                    "destination_id": "gulmarg",
                    "source_authority": "traffic_police",
                    "source_url": "https://example.invalid/traffic-order",
                }),
            }
            with patch("app.workers.ingestion_worker.extract_advisory_text", return_value=(
                "Traffic Police Order: Tangmarg-Gulmarg NH-44 road closed until snow clearance.", 0.96
            )):
                worker2 = ingestion_worker.sqs_worker_handler({"Records": [ocr_msg]})
            self.assertEqual(worker2["processed_events"], 1)

            client = self.stack.enter_context(TestClient(app))
            route_status = client.get("/api/v1/routes/tangmarg-gulmarg/status").json()
            self.assertEqual(route_status["status"], "closed")
            self.assertEqual(route_status["evidence_class"], "confirmed")

            alerts = client.get("/api/v1/alerts", params={"destination_id": "gulmarg"}).json()
            self.assertGreaterEqual(len(alerts), 2)
            ev_id = alerts[0]["status_event_id"]
            evidence = client.get(f"/api/v1/evidence/{ev_id}").json()
            self.assertIn("https://example.invalid/raw-bucket/", evidence["presigned_evidence_url"])

            for ev in events_store.values():
                if ev["entity_key"] == "route#tangmarg-gulmarg":
                    ev["effective_to"] = (now - timedelta(minutes=5)).isoformat()
            decayed = client.get("/api/v1/routes/tangmarg-gulmarg/status").json()
            self.assertEqual(decayed["status"], "unknown")
            self.assertEqual(decayed["evidence_class"], "unknown_stale")

    def test_mission_approval_rewards_and_voucher_impact_counter_lifecycle(self):
        caps_items: dict[str, dict] = {}
        missions_items: dict[str, dict] = {
            "m-approved": {
                "mission_id": "m-approved",
                "destination_id": "goa",
                "status": "approved_complete",
                "destination_start_time": "approved_complete#2026-12-20T08:00:00+00:00",
            }
        }
        ledger_items: dict[str, dict] = {}
        voucher_items: dict[str, dict] = {
            "voucher#V-E2E": {
                "record_id": "voucher#V-E2E",
                "record_type": "issue",
                "participant_id": "p-1",
                "destination_id": "goa",
                "offer_id": "goa-refill-stop",
                "status": "issued",
            }
        }

        class FakeImpactTable:
            def __init__(self, name: str):
                self.name = name
                self.meta = MagicMock()

                def _tx(TransactItems):
                    for action in TransactItems:
                        if "Update" in action:
                            upd = action["Update"]
                            tbl = upd["TableName"]
                            if tbl == "missions":
                                mid = upd["Key"]["mission_id"]["S"]
                                if missions_items[mid].get("impact_counted"):
                                    raise ClientError({"Error": {"Code": "TransactionCanceledException"}}, "Tx")
                                missions_items[mid]["impact_counted"] = True
                            elif tbl == "caps":
                                key = upd["Key"]["participant_month_id"]["S"]
                                row = caps_items.setdefault(key, {"participant_month_id": key})
                                vals = upd["ExpressionAttributeValues"]
                                if key.startswith("impact#"):
                                    for attr, vname in (
                                        ("approved_missions", ":one"),
                                        ("verified_participations", ":parts"),
                                        ("verified_evidence_items", ":ev"),
                                        ("reviewed_handovers", ":ho"),
                                        ("handed_over_batches", ":ba"),
                                    ):
                                        if vname in vals:
                                            row[attr] = int(row.get(attr, 0)) + int(vals[vname]["N"])
                                    if ":wt" in vals:
                                        row["reported_weight_kg"] = Decimal(str(row.get("reported_weight_kg", 0))) + Decimal(vals[":wt"]["N"])
                                else:
                                    if ":points_award" in vals:
                                        row["points_awarded"] = int(row.get("points_awarded", 0)) + int(vals[":points_award"]["N"])
                                    if ":xp_award" in vals:
                                        row["xp_awarded"] = int(row.get("xp_awarded", 0)) + int(vals[":xp_award"]["N"])
                        elif "Put" in action:
                            put = action["Put"]
                            if put["TableName"] == "ledger":
                                lid = put["Item"]["ledger_id"]["S"]
                                if lid in ledger_items:
                                    raise ClientError({"Error": {"Code": "TransactionCanceledException"}}, "Tx")
                                ledger_items[lid] = {
                                    "ledger_id": lid,
                                    "destination_id": put["Item"]["destination_id"]["S"],
                                    "points_awarded": int(put["Item"]["points_awarded"]["N"]),
                                }

                self.meta.client.transact_write_items.side_effect = _tx

            def get_item(self, Key, ConsistentRead=False):
                if "participant_month_id" in Key:
                    row = caps_items.get(Key["participant_month_id"])
                    return {"Item": dict(row)} if row else {}
                if "ledger_id" in Key:
                    row = ledger_items.get(Key["ledger_id"])
                    return {"Item": dict(row)} if row else {}
                if "mission_id" in Key:
                    row = missions_items.get(Key["mission_id"])
                    return {"Item": dict(row)} if row else {}
                if "record_id" in Key:
                    row = voucher_items.get(Key["record_id"])
                    return {"Item": dict(row)} if row else {}
                return {}

            def update_item(self, Key, UpdateExpression, ConditionExpression=None, ExpressionAttributeValues=None, **_kwargs):
                vals = ExpressionAttributeValues or {}
                if "mission_id" in Key:
                    mission = missions_items[Key["mission_id"]]
                    if ConditionExpression == "attribute_not_exists(impact_counted)" and mission.get("impact_counted"):
                        raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
                    if "impact_counted = :counted" in UpdateExpression:
                        mission["impact_counted"] = bool(vals.get(":counted", True))
                    return
                if "participant_month_id" in Key:
                    k = Key["participant_month_id"]
                    if ConditionExpression == "attribute_not_exists(counter_version)" and k in caps_items and "counter_version" in caps_items[k]:
                        raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
                    if ConditionExpression == "attribute_exists(counter_version)" and "counter_version" not in caps_items.get(k, {}):
                        raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
                    row = caps_items.setdefault(k, {"participant_month_id": k})
                    if "counter_version = :version" in UpdateExpression:
                        row.update({
                            "counter_version": int(vals[":version"]),
                            "approved_missions": int(vals[":am"]),
                            "verified_participations": int(vals[":vp"]),
                            "verified_evidence_items": int(vals[":ve"]),
                            "reviewed_handovers": int(vals[":rh"]),
                            "handed_over_batches": int(vals[":hb"]),
                            "impact_points_awarded": int(vals[":pts"]),
                            "demo_voucher_redemptions": int(vals[":dvr"]),
                        })
                        if ":wt" in vals:
                            row["reported_weight_kg"] = Decimal(str(vals[":wt"]))
                    elif "impact_points_awarded :pts" in UpdateExpression:
                        row["impact_points_awarded"] = int(row.get("impact_points_awarded", 0)) + int(vals[":pts"])
                    elif "demo_voucher_redemptions :one" in UpdateExpression:
                        row["demo_voucher_redemptions"] = int(row.get("demo_voucher_redemptions", 0)) + int(vals[":one"])

            def query(self, **kwargs):
                if self.name == "missions":
                    return {"Items": [dict(item) for item in missions_items.values() if item.get("status") == "approved_complete"]}
                if self.name == "ledger":
                    return {"Items": list(ledger_items.values())}
                if self.name == "vouchers":
                    return {"Count": sum(1 for v in voucher_items.values() if v.get("record_type") == "redemption")}
                return {"Items": []}

        tables = {n: FakeImpactTable(n) for n in ("ledger", "caps", "missions", "vouchers")}

        env = {
            "VAAYA_REWARD_LEDGER_TABLE": "ledger",
            "VAAYA_REWARD_MONTHLY_CAPS_TABLE": "caps",
            "VAAYA_MISSIONS_TABLE": "missions",
            "VAAYA_DEMO_VOUCHER_RECORDS_TABLE": "vouchers",
        }
        with (
            patch.dict("os.environ", env),
            patch("app.services.reward_repository.boto3.resource") as r_ddb,
            patch("app.services.mission_repository._tables", return_value=(tables["missions"], MagicMock(), "missions", "members")),
            patch("app.services.reward_repository.list_mission_roster", return_value=[{"member_id": "mem-1", "participant_id": "p-1"}]),
            patch("app.services.reward_repository.list_mission_records", return_value=[{"record_type": "evidence"}, {"record_type": "handover", "measured_weight_kg": Decimal("9.5")}]),
            patch("app.services.demo_voucher_repository._records_table", return_value=(tables["vouchers"], "vouchers")),
        ):
            r_ddb.return_value.Table.side_effect = lambda name: tables[name]

            def _redeem_tx(TransactItems):
                voucher_items["voucher#V-E2E"]["status"] = "redeemed"
                voucher_items["voucher#V-E2E"]["redeemed_at"] = "2026-12-20T09:05:00+00:00"
                voucher_items["redeemed#V-E2E"] = {"record_id": "redeemed#V-E2E", "record_type": "redemption", "destination_id": "goa"}

            tables["vouchers"].meta.client.transact_write_items.side_effect = _redeem_tx

            initial = rewards.get_destination_impact("goa")
            self.assertEqual(initial["approved_missions"], 1)
            self.assertEqual(initial["verified_participations"], 1)
            self.assertEqual(caps_items["impact#goa"]["counter_version"], 1)
            self.assertTrue(missions_items["m-approved"].get("impact_counted"))

            payout = rewards.issue_mission_rewards("m-approved")
            self.assertEqual(payout["participants_credited"], 1)

            vouchers.redeem_demo_voucher("V-E2E")
            vouchers.redeem_demo_voucher("V-E2E")

            after = rewards.get_destination_impact("goa")
            self.assertEqual(after["approved_missions"], 1)
            self.assertEqual(after["verified_participations"], 1)
            self.assertEqual(after["verified_evidence_items"], 1)
            self.assertEqual(after["reviewed_handovers"], 1)
            self.assertEqual(after["reported_weight_kg"], 9.5)
            self.assertEqual(after["impact_points_awarded"], 10)
            self.assertEqual(after["demo_voucher_redemptions"], 1)

            reconcile = rewards.issue_mission_rewards("m-approved")
            self.assertEqual(reconcile["participants_credited"], 0)
            after_retry = rewards.get_destination_impact("goa")
            self.assertEqual(after_retry["approved_missions"], 1)
            self.assertEqual(after_retry["verified_participations"], 1)
            self.assertEqual(after_retry["verified_evidence_items"], 1)
            self.assertEqual(after_retry["reviewed_handovers"], 1)
            self.assertEqual(after_retry["reported_weight_kg"], 9.5)
            self.assertEqual(after_retry["impact_points_awarded"], 10)
            self.assertEqual(after_retry["demo_voucher_redemptions"], 1)

    def test_regression_fixes_sort_key_naive_dates_ssrf_redirect_hash_lock_and_pagination(self):
        from app.connectors.common import _SafeFeedRedirectHandler
        from app.services import mission_evidence_repository as evidence, mission_repository as missions, report_repository as reports

        # 1. Mission state transitions preserve starts_at in destination_start_time.
        table = MagicMock()
        table.update_item.return_value = {"Attributes": {"status": "active"}}
        with patch("app.services.mission_repository._tables", return_value=(table, MagicMock(), "missions", "members")):
            missions.transition_mission("m1", "recruiting", "active", {}, starts_at="2026-12-25T10:00:00+00:00")
        values = table.update_item.call_args.kwargs["ExpressionAttributeValues"]
        self.assertIn("active#2026-12-25T10:00:00+00:00", values.values())

        # 2. Naive/Z timestamps handled safely in start_mission & list_public_missions.
        self.assertIsNotNone(missions._parse_aware_utc("2026-12-25T10:00:00Z"))
        self.assertIsNone(missions._parse_aware_utc("2026-12-25T10:00:00"))
        with patch("app.services.mission_repository.get_mission", return_value={
            "mission_id": "m1", "organizer_id": "stew-1", "starts_at": "2026-12-25T10:00:00", "ends_at": None
        }):
            with self.assertRaises(missions.MissionConflictError):
                missions.start_mission("m1", "stew-1")

        # 3. Missing VAAYA_MISSIONS_TABLE raises MissionStorageNotConfiguredError instead of empty TableName.
        with patch.dict("os.environ", {"VAAYA_MISSIONS_TABLE": ""}):
            with self.assertRaises(missions.MissionStorageNotConfiguredError):
                evidence._missions_table_name()

        # 4. Reviewing a content_hash_lock row returns None (404) instead of KeyError (500).
        reports_tbl = MagicMock()
        with (
            patch("app.services.report_repository._tables", return_value=(reports_tbl, MagicMock(), "reports", "uploads")),
            patch("app.services.report_repository.get_report", return_value={"report_id": "hash-lock#abc", "record_type": "content_hash_lock"}),
        ):
            self.assertIsNone(reports.review_report("hash-lock#abc", "approved", "rev-1", None))

        # 5. Feed redirect handler blocks redirects to unallowlisted hosts or HTTP metadata endpoints.
        redirect_handler = _SafeFeedRedirectHandler()
        with self.assertRaises(UnsafeFeedError):
            redirect_handler.redirect_request(None, None, 302, "Found", {}, "http://169.254.169.254/latest/meta-data/")
        with self.assertRaises(UnsafeFeedError):
            redirect_handler.redirect_request(None, None, 302, "Found", {}, "https://attacker.example.invalid/feed")

        # 6. list_active_alerts paginates past expired events to return active ones on page 2.
        now = datetime.now(timezone.utc)
        expired = {"status_event_id": "old", "entity_key": "destination#goa", "destination_id": "goa", "status": "at_risk", "evidence_class": "risk_alert", "reason": "old", "source_url": "https://sachet.ndma.gov.in/", "source_authority": "ndma_sachet", "confidence_score": 0.7, "extraction_method": "cap_xml", "ingested_at": (now - timedelta(hours=5)).isoformat(), "effective_to": (now - timedelta(hours=1)).isoformat()}
        active = {**expired, "status_event_id": "fresh", "reason": "fresh", "ingested_at": now.isoformat(), "effective_to": (now + timedelta(hours=3)).isoformat()}
        ev_tbl = MagicMock()
        ev_tbl.query.side_effect = [
            {"Items": [expired], "LastEvaluatedKey": {"status_event_id": "old"}},
            {"Items": [active]},
        ]
        found = status_repository._query_entity_events(ev_tbl, "destination#goa", limit=1, now=now, active_only=True)
        self.assertEqual([item["status_event_id"] for item in found], ["fresh"])
