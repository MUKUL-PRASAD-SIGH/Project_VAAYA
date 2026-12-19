import os
import re
from datetime import date
from unittest.mock import patch

from support import OfflineTest, ROOT
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from app.main import app
from app.services.destination_catalog import list_destinations
from app.services.place_catalog import list_places, list_sources
from app.services.zone_catalog import list_zones
from verification import DESTINATIONS, contract, expected_contract, validate_response
from validate_source_data import validate_data


class ContractTests(OfflineTest):
    def setUp(self):
        super().setUp()
        self.client = self.stack.enter_context(TestClient(app))
        self.document = app.openapi()

    def test_full_contract_snapshot(self):
        self.assertEqual(contract(self.document), expected_contract(), "Review contract changes; do not blindly regenerate the snapshot")
        for schema in self.document["components"]["schemas"].values():
            Draft202012Validator.check_schema(schema)

    def test_independent_runbook_inventory(self):
        text = (ROOT / "docs/INTEGRATION_AND_DEMO_RUNBOOK.md").read_text()
        inventory = {(method, path.split("?")[0]) for method, path in re.findall(r"`(GET|POST) (/[^`\s]+)`", text)}
        inventory.discard(("GET", "/openapi.json"))
        inventory.discard(("GET", "/api/v1/destinations/goa/transit-feed"))
        inventory.add(("GET", "/api/v1/destinations/{destination_id}/transit-feed"))
        actual = {(method.upper(), path) for path, methods in self.document["paths"].items() for method in methods}
        self.assertEqual(actual, inventory)

    def test_required_query_parameters(self):
        for route in ("missions", "mission-templates", "reports"):
            with self.subTest(route=route):
                self.assertEqual(self.client.get(f"/api/v1/{route}").status_code, 422)

    def test_all_role_get_routes_reject_missing_and_bad_tokens(self):
        self.mock("app.services.participant_profiles._table").return_value.get_item.return_value = {}
        self.mock("app.services.mission_evidence_repository.get_member", return_value=None)
        checked = 0
        for path, operations in self.document["paths"].items():
            operation = operations.get("get", {})
            headers = [item["name"] for item in operation.get("parameters", []) if item["in"] == "header"]
            if not headers:
                continue
            route = re.sub(r"\{[^}]+\}", "test-only-id", path)
            for provided in ({}, {name: "invalid-test-only-token" for name in headers}):
                with self.subTest(path=path, provided=bool(provided)):
                    response = self.client.get(route, params={"destination_id": "goa"}, headers=provided)
                    self.assertEqual(response.status_code, 403)
            checked += 1
        self.assertGreaterEqual(checked, 10)

    def test_catalog_responses_match_models_and_scope(self):
        for destination in list_destinations():
            values = {"": destination.model_dump(mode="json"),
                      "/zones": [item.model_dump(mode="json") for item in list_zones(destination.id)],
                      "/places": [item.model_dump(mode="json") for item in list_places(destination.id)],
                      "/sources": [item.model_dump(mode="json") for item in list_sources(destination.id)]}
            for suffix, expected in values.items():
                with self.subTest(destination=destination.id, suffix=suffix):
                    route = "/api/v1/destinations/{destination_id}" + suffix
                    response = self.client.get(route.format(destination_id=destination.id))
                    self.assertEqual(response.status_code, 200)
                    validate_response(self.document, "GET", route, 200, response.json())
                    self.assertEqual(response.json(), expected)

    def test_all_protected_post_routes_reject_missing_and_invalid_headers(self):
        self.mock("app.services.participant_profiles._table").return_value.get_item.return_value = {}
        bodies = {
            "ReviewDecision": {"decision": "approved"},
            "MissionCreateRequest": {"destination_id": "goa", "zone_id": "goa-north-beach-belt", "template_id": "goa-community-observation",
                                     "title": "TEST ONLY", "description": "TEST ONLY synthetic", "public_safety_instructions": "TEST ONLY synthetic safety instructions",
                                     "steward_safety_plan": "TEST ONLY synthetic safety plan"},
            "MissionReviewDecision": {"decision": "approve"},
            "MissionBatchCreateRequest": {"material_category": "mixed_non_hazardous"},
            "HandoverRequest": {"batch_ids": ["test-only"]},
            "MissionEvidenceReviewDecision": {"decision": "approve"},
            "DemoVoucherRedeemRequest": {"code": "TEST-ONLY-VOUCHER-CODE"},
            "SourceNoteCreateRequest": {"destination_id": "goa", "source_id": "test-only", "summary": "TEST ONLY synthetic source note"},
            "SourceNoteReviewDecision": {"decision": "approved"},
        }
        checked = 0
        for path, operations in self.document["paths"].items():
            operation = operations.get("post", {})
            headers = [item["name"] for item in operation.get("parameters", []) if item["in"] == "header"]
            if not headers:
                continue
            schema = operation.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema", {})
            body = bodies[schema["$ref"].split("/")[-1]] if "$ref" in schema else None
            route = re.sub(r"\{[^}]+\}", "test-only-id", path)
            for provided in ({}, {name: "invalid-test-only-token" for name in headers}):
                with self.subTest(path=path, provided=bool(provided)):
                    self.assertEqual(self.client.post(route, json=body, headers=provided).status_code, 403)
            checked += 1
        self.assertGreaterEqual(checked, 15)

    def test_catalog_validation(self):
        result = validate_data(ROOT / "data", date(2026, 12, 19))
        self.assertEqual(result["destinations"], 4)
        self.assertEqual(result["places"], 40)
        self.assertEqual(result["osm_candidates"], 2)

    def test_destination_and_zone_validation_precedes_storage(self):
        payload = {"destination_id": "goa", "zone_id": "gulmarg-town", "content_type": "image/png",
                   "size_bytes": 10, "checksum_sha256": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="}
        self.assertEqual(self.client.post("/api/v1/media/upload-url", json=payload).status_code, 404)
        for route in ("/api/v1/destinations/unknown", "/api/v1/missions?destination_id=unknown"):
            self.assertEqual(self.client.get(route).status_code, 404)

    def test_default_ai_status_and_disabled_request(self):
        self.assertEqual(self.client.get("/api/v1/trip-impact/explanation/status").json(), {"enabled": False})
        payload = {"destination_id": "goa", "impacted_place_id": list_places("goa")[0].id, "event_label": "DEMO / SIMULATED"}
        self.assertEqual(self.client.post("/api/v1/trip-impact/explanation", json=payload).status_code, 503)
        payload["event_label"] = "OFFICIAL LIVE CHANGE"
        self.assertEqual(self.client.post("/api/v1/trip-impact/explanation", json=payload).status_code, 422)

    def test_expired_transit_withholds_predictions(self):
        response = self.client.get("/api/v1/destinations/goa/transit-feed")
        self.assertEqual(response.status_code, 200)
        validate_response(self.document, "GET", "/api/v1/destinations/{destination_id}/transit-feed", 200, response.json())
        self.assertEqual(response.json()["data_status"], "expired")
        self.assertEqual(response.json()["loaded_route_count"], 0)
        self.assertFalse(response.json()["realtime_available"])

    def test_same_steward_reviewer_identity_is_configuration_failure(self):
        with patch.dict(os.environ, {"VAAYA_STEWARD_ID": "test-reviewer"}):
            response = self.client.get("/api/v1/steward/missions", headers={"X-VAAYA-Steward-Token": os.environ["VAAYA_STEWARD_TOKEN"]})
            self.assertEqual(response.status_code, 503)

    def test_public_mission_view_excludes_private_fields(self):
        from app.api.missions import _public_view
        from smoke_api import PRIVATE_MISSION_FIELDS
        record = {"mission_id": "test", "destination_id": "goa", "zone_id": "goa-north-beach-belt",
                  "title": "TEST ONLY", "description": "TEST ONLY synthetic record", "mission_type": "cleanup",
                  "status": "recruiting", "safety_class": "low", "public_safety_instructions": "TEST ONLY",
                  "permission_status": "confirmed", "requires_handover": True,
                  "created_at": "2026-12-19T00:00:00Z", "updated_at": "2026-12-19T00:00:00Z",
                  **{field: "private-test-only" for field in PRIVATE_MISSION_FIELDS}}
        self.assertFalse(PRIVATE_MISSION_FIELDS.intersection(_public_view(record).model_dump()))
