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
