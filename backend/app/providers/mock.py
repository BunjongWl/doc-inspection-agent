import json
from pathlib import Path

from backend.app.contracts import (
    CheckStatus,
    ChecklistItem,
    InspectionResult,
    OverallStatus,
    ProfileDefinition,
    is_rule_enabled,
)
from backend.app.providers.interfaces import OCRResult


class MockOCRProvider:
    def __init__(self, fixture_path: str | Path | None = None):
        default_path = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "ocr_samples.json"
        self.fixture_path = Path(fixture_path) if fixture_path is not None else default_path

    def extract(
        self,
        image_bytes: bytes,
        profile: ProfileDefinition,
        fixture_id: str | None = None,
    ) -> OCRResult:
        if not image_bytes:
            raise ValueError("image input is empty")
        selected_fixture = fixture_id or profile.profile_id.value
        data = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        sample = data.get("samples", {}).get(selected_fixture)
        if sample is None:
            raise ValueError(f"unknown fixture_id: {selected_fixture}")
        result = OCRResult.model_validate(sample)
        if result.profile_id != profile.profile_id:
            raise ValueError("fixture profile_id does not match selected profile")
        return result


def _is_present(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict, set, frozenset)):
        return len(value) > 0
    return True


class MockReasoningProvider:
    def evaluate(self, profile: ProfileDefinition, ocr_result: OCRResult) -> InspectionResult:
        if ocr_result.profile_id != profile.profile_id:
            raise ValueError("OCR result profile_id does not match selected profile")
        required_fields = self._required_fields(profile)
        checklist = []
        if is_rule_enabled(profile, "required_fields_present"):
            for field_name in required_fields:
                value = ocr_result.extracted_data.get(field_name)
                present = _is_present(value)
                status = CheckStatus.PASS if present else CheckStatus.WARNING
                reason = "Synthetic extracted value is present" if present else "Required value is missing"
                checklist.append(
                    ChecklistItem(
                        rule_name=f"{field_name}_required",
                        doc_1_value=value,
                        reference_value=None,
                        status=status,
                        reason=reason,
                    )
                )
        signature_rule = next((rule for rule in profile.rules if rule.rule_name == "signature_review"), None)
        if signature_rule is not None and is_rule_enabled(profile, "signature_review"):
            signature_value = ocr_result.extracted_data.get("signature_present")
            signature_present = signature_value is True
            checklist.append(
                ChecklistItem(
                    rule_name="signature_review",
                    doc_1_value=signature_value,
                    reference_value=True,
                    status=CheckStatus.PASS if signature_present else CheckStatus.WARNING,
                    reason="Signature is present" if signature_present else "Signature is missing or unclear; human review is required",
                )
            )
        overall_status = (
            OverallStatus.READY_TO_APPROVE
            if checklist and all(item.status == CheckStatus.PASS for item in checklist)
            else OverallStatus.NEEDS_REVIEW
        )
        return InspectionResult(
            profile_id=profile.profile_id,
            mode=profile.mode,
            overall_status=overall_status,
            extracted_data=ocr_result.extracted_data,
            checklist=checklist,
            processing_node="mock-reasoning",
            latency_sec=0,
            field_evidence=ocr_result.field_evidence,
        )

    def _required_fields(self, profile: ProfileDefinition) -> list[str]:
        for rule in profile.rules:
            required_fields = rule.model_dump().get("required_fields")
            if required_fields:
                return list(required_fields)
        return list(profile.fields)
