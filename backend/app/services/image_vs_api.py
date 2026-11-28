from datetime import datetime, timezone
from pathlib import Path
import time
from uuid import uuid4

from backend.app.contracts import (
    CheckStatus,
    ChecklistItem,
    InspectionMode,
    InspectionResult,
    OverallStatus,
    ProfileDefinition,
    is_rule_enabled,
)
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.interfaces import OCRProvider
from backend.app.providers.mock import MockOCRProvider
from backend.app.providers.mock_reference import MockReferenceProvider
from backend.app.repositories import SQLiteRepository
from backend.app.services.agent_engine import InspectionAgentEngine, localize_checklist
from backend.app.services.document_media import normalize_document_bytes


class ImageVsAPIService:
    def __init__(
        self,
        repository: SQLiteRepository,
        profile_registry: ProfileRegistry,
        ocr_provider: OCRProvider | None = None,
        reference_provider: MockReferenceProvider | None = None,
        fixture_path: str | Path | None = None,
        provider_mode: str = "mock",
        reasoning_provider: object | None = None,
        agent_engine: InspectionAgentEngine | None = None,
    ):
        self.repository = repository
        self.profile_registry = profile_registry
        self.fixture_path = Path(fixture_path) if fixture_path is not None else Path(__file__).resolve().parents[2] / "data" / "fixtures" / "image_vs_api.json"
        self.ocr_provider = ocr_provider or MockOCRProvider(self.fixture_path)
        self.reference_provider = reference_provider or MockReferenceProvider(self.fixture_path)
        self.provider_mode = provider_mode
        self.reasoning_provider = reasoning_provider
        self.agent_engine = agent_engine or InspectionAgentEngine(
            repository=repository,
            reference_fixture_path=self.fixture_path,
            reasoning_provider=reasoning_provider,
            provider_mode=provider_mode,
        )

    def inspect(self, image_bytes: bytes, contract_no: str | None, fixture_id: str = "matching", locale: str = "en") -> dict[str, object]:
        started = time.perf_counter()
        image_bytes = normalize_document_bytes(image_bytes, "return form image")
        profile = self.profile_registry.load("IMAGE_VS_API")
        ocr_result = self.ocr_provider.extract(image_bytes, profile, fixture_id)
        extracted = ocr_result.extracted_data
        contract_number = contract_no.strip() if contract_no and contract_no.strip() else None
        if contract_number is None and self.provider_mode == "live":
            extracted_contract = extracted.get("contract_no")
            if isinstance(extracted_contract, str) and extracted_contract.strip():
                contract_number = extracted_contract.strip()
        reference = None
        reference_error = None
        if contract_number is not None:
            try:
                reference = self.reference_provider.lookup(contract_number)
            except Exception:
                reference_error = "mock reference provider is unavailable"
        checklist = self._checklist(extracted, reference, contract_number, reference_error, profile)
        provider_error = extracted.get("_provider_error")
        if provider_error:
            checklist.insert(
                0,
                ChecklistItem(
                    rule_name="ocr_provider_status",
                    doc_1_value=None,
                    reference_value=None,
                    status=CheckStatus.WARNING,
                    reason=f"Live OCR is unavailable; human review is required: {provider_error}",
                ),
            )
        overall_status = OverallStatus.READY_TO_APPROVE if all(item.status == CheckStatus.PASS for item in checklist) else OverallStatus.NEEDS_REVIEW
        checklist = localize_checklist(checklist, locale)
        live = self.provider_mode == "live"
        analysis = self.agent_engine.analyze(profile, extracted, checklist, locale=locale)
        checklist = checklist + analysis.policy_items
        overall_status = OverallStatus.READY_TO_APPROVE if checklist and all(item.status == CheckStatus.PASS for item in checklist) else OverallStatus.NEEDS_REVIEW
        result = InspectionResult(
            profile_id=profile.profile_id,
            mode=InspectionMode.IMAGE_VS_API,
            overall_status=overall_status,
            extracted_data=extracted,
            checklist=checklist,
            processing_node="live-ocr+mock-reference+deterministic-checks" if live else "mock-ocr+mock-reference+deterministic-checks",
            latency_sec=round(time.perf_counter() - started, 4),
            field_evidence=ocr_result.field_evidence,
            agent_steps=analysis.steps,
            anomalies=analysis.anomalies,
            executive_summary=analysis.executive_summary,
            recommended_action=analysis.recommended_action,
            draft_vendor_memo=analysis.draft_vendor_memo,
            risk_level=analysis.risk_level,
            executive_brief_lines=analysis.executive_brief_lines,
        )
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        inspection_id = str(uuid4())
        serialized = result.model_dump(mode="json")
        serialized["locale"] = locale
        self.repository.initialize()
        self.repository.create_inspection(
            {
                "inspection_id": inspection_id,
                "profile_id": profile.profile_id.value,
                "mode": profile.mode.value,
                "status": result.overall_status.value,
                "result": serialized,
                "created_at": now,
                "updated_at": now,
            }
        )
        return {
            **serialized,
            "inspection_id": inspection_id,
            "processing_source": "live-ocr" if live else ocr_result.provider,
            "reference_source": "mock_reference",
            "reference_status": "available" if reference is not None else "unavailable" if reference_error else "not_found" if contract_number else "missing_contract_reference",
        }

    def _checklist(self, extracted, reference, contract_no, reference_error, profile: ProfileDefinition | None = None):
        if not contract_no or not contract_no.strip():
            reason = "Contract reference is missing; reference lookup was not attempted"
            checklist = [self._warning("asset_id_match", extracted.get("asset_id"), None, reason), self._warning("returned_quantity_match", extracted.get("returned_quantity"), None, reason)]
        elif reference_error:
            checklist = [self._warning("asset_id_match", extracted.get("asset_id"), None, reference_error), self._warning("returned_quantity_match", extracted.get("returned_quantity"), None, reference_error)]
        elif reference is None:
            reason = "Contract reference was not found in the mock reference data"
            checklist = [self._warning("asset_id_match", extracted.get("asset_id"), None, reason), self._warning("returned_quantity_match", extracted.get("returned_quantity"), None, reason)]
        else:
            checklist = [
                self._compare("asset_id_match", "asset_id", extracted.get("asset_id"), reference.get("asset_id")),
                self._compare("returned_quantity_match", "returned quantity", extracted.get("returned_quantity"), reference.get("returned_quantity")),
            ]
        if profile is None:
            return checklist
        return [item for item in checklist if is_rule_enabled(profile, item.rule_name)]

    def _compare(self, rule_name, label, document_value, reference_value):
        if document_value is None or reference_value is None:
            return self._warning(rule_name, document_value, reference_value, f"{label} is missing from the document or mock reference")
        if document_value == reference_value:
            return ChecklistItem(rule_name=rule_name, doc_1_value=document_value, reference_value=reference_value, status=CheckStatus.PASS, reason=f"{label} matches mock reference data")
        return ChecklistItem(rule_name=rule_name, doc_1_value=document_value, reference_value=reference_value, status=CheckStatus.FAIL, reason=f"{label} does not match mock reference data")

    def _warning(self, rule_name, document_value, reference_value, reason):
        return ChecklistItem(rule_name=rule_name, doc_1_value=document_value, reference_value=reference_value, status=CheckStatus.WARNING, reason=reason)
