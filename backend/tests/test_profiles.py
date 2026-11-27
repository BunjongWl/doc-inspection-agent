import pytest
from pydantic import ValidationError

from backend.app.contracts import InspectionResult, ProfileDefinition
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
