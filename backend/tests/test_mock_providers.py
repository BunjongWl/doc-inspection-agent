import json

import pytest
from pydantic import ValidationError

from backend.app.contracts import (
    InspectionMode,
    InspectionResult,
    ProfileDefinition,
    ProfileId,
    ProfileRule,
)
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.interfaces import OCRResult
from backend.app.providers.mock import MockOCRProvider, MockReasoningProvider

VALID_EXTRACTED_DATA = {
    "date": "2026-11-26",
    "requester": "Sample Requester",
    "items": ["Sample Cable"],
    "quantity": [2],
    "unit": ["pieces"],
}


def build_ocr_result(profile: ProfileDefinition, extracted_data: dict[str, object]) -> OCRResult:
    return OCRResult(
        profile_id=profile.profile_id,
        raw_text="Synthetic text",
        extracted_data=extracted_data,
        field_evidence={},
        provider="mock-ocr",
    )


def test_mock_ocr_returns_stable_fixture_values_and_label():
    profile = ProfileRegistry().load("IMAGE_TO_RECORD")
    result = MockOCRProvider().extract(b"synthetic-png-bytes", profile)

    assert result.provider == "mock-ocr"
    assert result.extracted_data["requester"] == "Sample Requester"
    assert result.profile_id.value == "IMAGE_TO_RECORD"


def test_mock_reasoning_returns_schema_valid_mock_result():
    profile = ProfileRegistry().load("IMAGE_TO_RECORD")
    ocr_result = MockOCRProvider().extract(b"synthetic-png-bytes", profile)
    result = MockReasoningProvider().evaluate(profile, ocr_result)

    assert isinstance(result, InspectionResult)
    assert result.processing_node == "mock-reasoning"
    assert result.overall_status.value == "READY_TO_APPROVE"
    assert [item.rule_name for item in result.checklist] == [
        "date_required",
        "requester_required",
        "items_required",
        "quantity_required",
        "unit_required",
        "signature_review",
    ]
    assert all(item.status.value == "PASS" for item in result.checklist)


def test_unknown_fixture_id_returns_controlled_error():
    profile = ProfileRegistry().load("IMAGE_TO_RECORD")

    with pytest.raises(ValueError, match="unknown fixture_id"):
        MockOCRProvider().extract(b"synthetic-png-bytes", profile, fixture_id="missing")


def test_invalid_structured_fixture_is_rejected(tmp_path):
    fixture_path = tmp_path / "invalid.json"
    fixture_path.write_text(
        json.dumps(
            {
                "samples": {
                    "broken": {
                        "profile_id": "IMAGE_TO_RECORD",
                        "raw_text": "Synthetic text",
                        "extracted_data": [],
                        "field_evidence": {},
                        "provider": "mock-ocr",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    profile = ProfileRegistry().load("IMAGE_TO_RECORD")

    with pytest.raises(ValidationError):
        MockOCRProvider(fixture_path).extract(b"synthetic-png-bytes", profile, fixture_id="broken")


@pytest.mark.parametrize(
    ("field_name", "empty_value"),
    [
        pytest.param("date", None, id="none"),
        pytest.param("date", "", id="empty-string"),
        pytest.param("date", "   ", id="whitespace-string"),
        pytest.param("items", [], id="empty-list"),
        pytest.param("quantity", {}, id="empty-object"),
    ],
)
def test_empty_required_value_shapes_need_review(field_name, empty_value):
    profile = ProfileRegistry().load("IMAGE_TO_RECORD")
    extracted_data = dict(VALID_EXTRACTED_DATA)
    extracted_data[field_name] = empty_value

    result = MockReasoningProvider().evaluate(profile, build_ocr_result(profile, extracted_data))

    item = next(item for item in result.checklist if item.rule_name == f"{field_name}_required")
    assert item.status.value == "WARNING"
    assert item.reason == "Required value is missing"
    assert result.overall_status.value == "NEEDS_REVIEW"


def test_zero_and_false_are_treated_as_present():
    profile = ProfileDefinition(
        profile_id=ProfileId.IMAGE_TO_RECORD,
        name="Sample falsey profile",
        department="Sample Department",
        mode=InspectionMode.IMAGE_TO_RECORD,
        input_types=["material_request:image/png"],
        fields=["quantity", "signature_present"],
        rules=[
            ProfileRule(
                rule_name="required_fields_present",
                required_fields=["quantity", "signature_present"],
            )
        ],
        action_label="Review sample request",
    )

    result = MockReasoningProvider().evaluate(
        profile,
        build_ocr_result(profile, {"quantity": 0, "signature_present": False}),
    )

    assert all(item.status.value == "PASS" for item in result.checklist)
    assert result.overall_status.value == "READY_TO_APPROVE"
    assert result.checklist[0].doc_1_value == 0
    assert result.checklist[1].doc_1_value is False


def test_disabled_signature_review_is_removed_from_the_mock_checklist():
    payload = ProfileRegistry().load("IMAGE_TO_RECORD").model_dump(mode="json")
    for rule in payload["rules"]:
        if rule["rule_name"] == "signature_review":
            rule["enabled"] = False
    profile = ProfileDefinition.model_validate(payload)
    ocr_result = MockOCRProvider().extract(b"synthetic-png-bytes", profile)

    result = MockReasoningProvider().evaluate(profile, ocr_result)

    assert "signature_review" not in [item.rule_name for item in result.checklist]
    assert all(item.status.value == "PASS" for item in result.checklist)
    assert result.overall_status.value == "READY_TO_APPROVE"
