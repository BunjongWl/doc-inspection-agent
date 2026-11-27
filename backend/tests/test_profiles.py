import json
import os
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import backend.app.profiles.registry as profile_registry_module
from backend.app.config import Settings
from backend.app.contracts import InspectionResult, ProfileDefinition
from backend.app.main import create_app
from backend.app.profiles.registry import ProfileRegistry


def test_inspection_result_accepts_base_contract_without_optional_evidence():
    result = InspectionResult.model_validate(
        {
            "profile_id": "IMAGE_TO_RECORD",
            "mode": "IMAGE_TO_RECORD",
            "overall_status": "NEEDS_REVIEW",
            "extracted_data": {"requester": "Sample User"},
            "checklist": [
                {
                    "rule_name": "requester_required",
                    "doc_1_value": "Sample User",
                    "reference_value": None,
                    "status": "PASS",
                    "reason": "Requester value is present",
                }
            ],
            "processing_node": "mock",
            "latency_sec": 0.01,
        }
    )

    assert result.field_evidence == {}


def test_inspection_result_rejects_unknown_overall_status():
    with pytest.raises(ValidationError):
        InspectionResult.model_validate(
            {
                "profile_id": "IMAGE_TO_RECORD",
                "mode": "IMAGE_TO_RECORD",
                "overall_status": "APPROVED",
                "extracted_data": {},
                "checklist": [],
                "processing_node": "mock",
                "latency_sec": 0,
            }
        )


def test_ready_to_approve_requires_a_non_empty_all_pass_checklist():
    with pytest.raises(ValidationError, match="READY_TO_APPROVE requires"):
        InspectionResult.model_validate(
            {
                "profile_id": "IMAGE_TO_RECORD",
                "mode": "IMAGE_TO_RECORD",
                "overall_status": "READY_TO_APPROVE",
                "extracted_data": {"requester": "Sample User"},
                "checklist": [
                    {
                        "rule_name": "item_match",
                        "doc_1_value": "Sample Item",
                        "reference_value": None,
                        "status": "WARNING",
                        "reason": "Needs human review",
                    }
                ],
                "processing_node": "mock",
                "latency_sec": 0.01,
            }
        )


def test_profile_registry_rejects_unknown_id():
    registry = ProfileRegistry()

    with pytest.raises(ValueError, match="unknown profile_id"):
        registry.load("UNKNOWN_PROFILE")


def test_profile_definition_rejects_missing_required_fields():
    with pytest.raises(ValidationError):
        ProfileDefinition.model_validate({"profile_id": "IMAGE_TO_RECORD"})


def test_profile_definition_rejects_a_profile_with_every_rule_disabled():
    payload = ProfileRegistry().load("IMAGE_TO_RECORD").model_dump(mode="json")
    for rule in payload["rules"]:
        rule["enabled"] = False

    with pytest.raises(ValidationError, match="at least one profile rule must be enabled"):
        ProfileDefinition.model_validate(payload)


def test_profile_definition_normalizes_a_blank_export_endpoint_to_none():
    payload = ProfileRegistry().load("IMAGE_TO_RECORD").model_dump(mode="json")
    payload["export_endpoint"] = "   "

    profile = ProfileDefinition.model_validate(payload)

    assert profile.export_endpoint is None
    assert ProfileDefinition.model_validate(payload | {"export_endpoint": None}).export_endpoint is None


def test_profile_definition_rejects_blank_and_duplicate_lookup_api_entries():
    payload = ProfileRegistry().load("IMAGE_TO_RECORD").model_dump(mode="json")

    with pytest.raises(ValidationError, match="lookup_api entries must not be empty"):
        ProfileDefinition.model_validate(payload | {"lookup_api": ["/api/mock-etl/purchase-orders", "  "]})

    with pytest.raises(ValidationError, match="duplicate entry in profile lookup_api"):
        ProfileDefinition.model_validate(
            payload | {"lookup_api": ["/api/mock-etl/purchase-orders", " /api/mock-etl/purchase-orders "]}
        )


def test_export_endpoint_round_trips_through_the_profile_routes(tmp_path):
    sample_directory = Path(ProfileRegistry().profile_directory)
    profile_directory = tmp_path / "profiles"
    profile_directory.mkdir()
    for file_name in ("image_vs_image.json", "image_vs_api.json", "image_to_record.json"):
        shutil.copy(sample_directory / file_name, profile_directory / file_name)
    settings = Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        profile_directory=str(profile_directory),
    )
    client = TestClient(create_app(settings=settings))
    body = json.loads((profile_directory / "image_to_record.json").read_text(encoding="utf-8"))
    body["export_endpoint"] = "  /api/exports/confirmed.json  "
    body["lookup_api"] = ["/api/mock-etl/purchase-orders/{purchase_order_number}"]

    update_response = client.put("/api/profiles/IMAGE_TO_RECORD", json=body)
    detail_response = client.get("/api/profiles/IMAGE_TO_RECORD")

    assert update_response.status_code == 200
    assert update_response.json()["export_endpoint"] == "/api/exports/confirmed.json"
    assert detail_response.status_code == 200
    assert detail_response.json()["export_endpoint"] == "/api/exports/confirmed.json"
    assert detail_response.json()["lookup_api"] == ["/api/mock-etl/purchase-orders/{purchase_order_number}"]
    saved = json.loads((profile_directory / "image_to_record.json").read_text(encoding="utf-8"))
    assert saved["export_endpoint"] == "/api/exports/confirmed.json"

    body["export_endpoint"] = "   "
    normalized_response = client.put("/api/profiles/IMAGE_TO_RECORD", json=body)

    assert normalized_response.status_code == 200
    assert normalized_response.json()["export_endpoint"] is None


def test_profile_registry_retries_a_transient_permission_error_on_replace(tmp_path, monkeypatch):
    profile_directory = tmp_path / "profiles"
    registry = ProfileRegistry(profile_directory)
    payload = ProfileRegistry().load("IMAGE_TO_RECORD").model_dump(mode="json")
    real_replace = os.replace
    calls = {"count": 0}

    def flaky_replace(source, target):
        calls["count"] += 1
        if calls["count"] < 3:
            raise PermissionError("WinError 5")
        return real_replace(source, target)

    monkeypatch.setattr(profile_registry_module.os, "replace", flaky_replace)

    saved = registry.save("IMAGE_TO_RECORD", payload)

    assert saved.profile_id == payload["profile_id"]
    assert calls["count"] == 3
    assert list(profile_directory.glob("*.tmp")) == []
    assert json.loads((profile_directory / "image_to_record.json").read_text(encoding="utf-8"))["profile_id"] == "IMAGE_TO_RECORD"
