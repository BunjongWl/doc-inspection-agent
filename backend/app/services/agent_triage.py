import base64
import binascii
import json
import re
from contextlib import closing
from datetime import datetime, timezone
from typing import Any

from backend.app.contracts import AgentStep
from backend.app.database import connect_database
from backend.app.profiles.registry import ProfileRegistry
from backend.app.repositories import SQLiteRepository
from backend.app.services.document_media import normalize_document_bytes
from backend.app.services.image_to_record import ImageToRecordService
from backend.app.services.image_vs_api import ImageVsAPIService
from backend.app.services.image_vs_image import ImageVsImageService

ALL_ROLES = ("billing_note", "invoice", "purchase_order", "equipment_return", "material_request")
BILLING_ROLES = ("billing_note", "invoice", "purchase_order")
FIXTURE_ROLES = {
    "auto_billing_3doc": ("billing_note", "invoice", "purchase_order"),
    "auto_billing_2doc_po_lookup": ("billing_note", "invoice"),
    "auto_equipment_return": ("equipment_return",),
    "auto_material_request": ("material_request",),
}
DEFAULT_ROLES = {
    1: ("material_request",),
    2: ("billing_note", "invoice"),
    3: ("billing_note", "invoice", "purchase_order"),
    4: ("billing_note", "invoice", "purchase_order", "material_request"),
    5: ("billing_note", "invoice", "purchase_order", "material_request", "equipment_return"),
}
BILLING_FIXTURE = "synthetic_set_1"
EQUIPMENT_FIXTURE = "matching"
EQUIPMENT_CONTRACT = "DEMO-CONTRACT-001"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _role_from_text(text: str) -> str | None:
    lowered = text.lower()
    if any(token in lowered for token in ("billing", "bill", "ใบวางบิล", "วางบิล")):
        return "billing_note"
    if any(token in lowered for token in ("purchase", "ใบสั่งซื้อ")) or re.search(r"(^|[^a-z])po([^a-z]|$)", lowered):
        return "purchase_order"
    if any(token in lowered for token in ("equipment", "return", "คืน")):
        return "equipment_return"
    if any(token in lowered for token in ("material", "requisition", "ขอซื้อ", "request")):
        return "material_request"
    if any(token in lowered for token in ("invoice", "inv", "ใบแจ้งหนี้", "ใบกำกับ")):
        return "invoice"
    return None


def _profile_for(roles: list[str]) -> str:
    if any(role in BILLING_ROLES for role in roles):
        return "IMAGE_VS_IMAGE"
    if "equipment_return" in roles:
        return "IMAGE_VS_API"
    return "IMAGE_TO_RECORD"


class AgentTriageService:
    def __init__(
        self,
        repository: SQLiteRepository,
        profile_registry: ProfileRegistry,
        image_vs_image_service: ImageVsImageService | None = None,
        image_vs_api_service: ImageVsAPIService | None = None,
        image_to_record_service: ImageToRecordService | None = None,
        ocr_provider: Any | None = None,
        reasoning_provider: Any | None = None,
        provider_mode: str = "mock",
    ):
        self.repository = repository
        self.profile_registry = profile_registry
        self.image_vs_image_service = image_vs_image_service
        self.image_vs_api_service = image_vs_api_service
        self.image_to_record_service = image_to_record_service
        self.ocr_provider = ocr_provider
        self.reasoning_provider = reasoning_provider
        self.provider_mode = provider_mode

    def triage(
        self,
        documents: list[dict[str, Any]],
        hint_text: str | None = None,
        fixture_id: str | None = None,
        locale: str = "en",
    ) -> dict[str, Any]:
        if not documents:
            raise ValueError("at least one document is required")
        if len(documents) > 5:
            raise ValueError("at most five documents are accepted")
        decoded = [self._decode(document) for document in documents]
        classified = self._classify(documents, decoded, hint_text, fixture_id)
        roles = [item["detected_role"] for item in classified]
        profile_id = _profile_for(roles)
        staged, auto_lookup_used, routing_reason = self._stage(profile_id, decoded, classified, fixture_id, locale)
        step = AgentStep(
            step_index=1,
            step_type="classify",
            summary=(
                f"จัดประเภทเอกสารที่ยังไม่ระบุ {len(classified)} ฉบับและส่งต่อไปยัง {profile_id}"
                if locale == "th"
                else f"Classified {len(classified)} unlabelled document(s) and routed them to {profile_id}"
            ),
            input_summary=", ".join(f"{item['filename']}={item['detected_role']}" for item in classified),
            output_summary=(
                f"โปรไฟล์ {profile_id}; การค้นหาข้อมูลอ้างอิงอัตโนมัติ"
                f"{'ถูกใช้' if auto_lookup_used else 'ไม่ถูกใช้'}; {routing_reason}"
                if locale == "th"
                else (
                    f"profile {profile_id}; automatic reference lookup "
                    f"{'used' if auto_lookup_used else 'not used'}; {routing_reason}"
                )
            ),
        )
        steps = self._prepend_classify_step(staged["inspection_id"], step)
        return {
            **staged,
            "agent_steps": steps,
            "triage": {
                "detected_profile_id": profile_id,
                "classified_documents": classified,
                "auto_lookup_used": auto_lookup_used,
                "routing_reason": routing_reason,
            },
        }

    def _decode(self, document: dict[str, Any]) -> bytes:
        payload = document.get("data_base64")
        if not isinstance(payload, str) or not payload.strip():
            raise ValueError("every document needs non-empty base64 data")
        try:
            raw = base64.b64decode(payload, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ValueError("a document carries invalid base64 data") from error
        filename = document.get("filename") or "document"
        return normalize_document_bytes(raw, f"document {filename}", strict_png_chunks=True)

    def _classify(
        self,
        documents: list[dict[str, Any]],
        decoded: list[bytes],
        hint_text: str | None,
        fixture_id: str | None,
    ) -> list[dict[str, str]]:
        if self.provider_mode == "live":
            live = self._live_classification(documents, decoded, hint_text)
            if live is not None:
                return live
        if fixture_id in FIXTURE_ROLES:
            return self._fixture_classification(documents, fixture_id)
        return self._cue_classification(documents, hint_text)

    def _live_classification(
        self,
        documents: list[dict[str, Any]],
        decoded: list[bytes],
        hint_text: str | None,
    ) -> list[dict[str, str]] | None:
        classify = getattr(self.reasoning_provider, "classify_documents", None)
        if not callable(classify) or self.ocr_provider is None:
            return None
        try:
            profile = self.profile_registry.load("IMAGE_TO_RECORD")
            excerpts = []
            for document, content in zip(documents, decoded):
                ocr = self.ocr_provider.extract(content, profile, None)
                text = ocr.raw_text or json.dumps(ocr.extracted_data, ensure_ascii=False)
                excerpts.append({"filename": str(document.get("filename") or "document"), "text": text})
            raw = classify(excerpts, hint_text)
        except Exception:
            return None
        if not isinstance(raw, list) or len(raw) != len(documents):
            return None
        classified = []
        for document, entry in zip(documents, raw):
            role = entry.get("detected_role") if isinstance(entry, dict) else None
            if role not in ALL_ROLES:
                return None
            classified.append({"filename": str(document.get("filename") or "document"), "detected_role": role})
        return classified

    def _fixture_classification(self, documents: list[dict[str, Any]], fixture_id: str) -> list[dict[str, str]]:
        base = list(FIXTURE_ROLES[fixture_id])
        while len(base) < len(documents):
            base.append("material_request")
        return [
            {"filename": str(document.get("filename") or "document"), "detected_role": base[index]}
            for index, document in enumerate(documents)
        ]

    def _cue_classification(self, documents: list[dict[str, Any]], hint_text: str | None) -> list[dict[str, str]]:
        hint_role = _role_from_text(hint_text or "")
        roles: list[str | None] = []
        for document in documents:
            roles.append(_role_from_text(str(document.get("filename") or "")) or hint_role)
        defaults = list(DEFAULT_ROLES[len(documents)])
        used = {role for role in roles if role is not None}
        available = [role for role in defaults if role not in used]
        for index, role in enumerate(roles):
            if role is not None:
                continue
            roles[index] = available.pop(0) if available else "material_request"
        return [
            {"filename": str(document.get("filename") or "document"), "detected_role": str(roles[index])}
            for index, document in enumerate(documents)
        ]

    def _stage(
        self,
        profile_id: str,
        decoded: list[bytes],
        classified: list[dict[str, str]],
        fixture_id: str | None,
        locale: str = "en",
    ) -> tuple[dict[str, Any], bool, str]:
        if profile_id == "IMAGE_VS_IMAGE":
            return self._stage_billing(decoded, classified, fixture_id, locale)
        if profile_id == "IMAGE_VS_API":
            return self._stage_equipment(decoded, locale)
        return self._stage_material(decoded, locale)

    def _stage_billing(
        self,
        decoded: list[bytes],
        classified: list[dict[str, str]],
        fixture_id: str | None,
        locale: str = "en",
    ) -> tuple[dict[str, Any], bool, str]:
        if self.image_vs_image_service is None:
            raise ValueError("the IMAGE_VS_IMAGE service is unavailable")
        by_role: dict[str, bytes] = {}
        for content, item in zip(decoded, classified):
            by_role.setdefault(item["detected_role"], content)
        invoice = by_role.get("invoice") or decoded[0]
        purchase_order = by_role.get("purchase_order")
        billing_note = by_role.get("billing_note")
        result = self.image_vs_image_service.inspect(
            invoice,
            purchase_order,
            BILLING_FIXTURE,
            billing_note,
            locale=locale,
        )
        auto_lookup_used = purchase_order is None and result.get("reference_source") == "mock_po_etl"
        roles = ", ".join(item["detected_role"] for item in classified)
        if locale == "th":
            reason = (
                f"เอกสาร {len(classified)} ฉบับจัดประเภทเป็น {roles} และส่งต่อไปยัง IMAGE_VS_IMAGE"
                + (" โดยค้นหาใบสั่งซื้อที่ขาดด้วย Mock PO ETL" if auto_lookup_used else "")
            )
        else:
            reason = (
                f"{len(classified)} document(s) classified as {roles} route to IMAGE_VS_IMAGE"
                + (" with the missing purchase order fetched by the Mock PO ETL lookup" if auto_lookup_used else "")
            )
        return result, auto_lookup_used, reason

    def _stage_equipment(self, decoded: list[bytes], locale: str = "en") -> tuple[dict[str, Any], bool, str]:
        if self.image_vs_api_service is None:
            raise ValueError("the IMAGE_VS_API service is unavailable")
        result = self.image_vs_api_service.inspect(decoded[0], EQUIPMENT_CONTRACT, EQUIPMENT_FIXTURE, locale)
        return (
            result,
            False,
            "แบบฟอร์มคืนอุปกรณ์ส่งต่อไปยัง IMAGE_VS_API พร้อมข้อมูลสัญญาจำลอง"
            if locale == "th"
            else "an equipment return form routes to IMAGE_VS_API with the mock contract reference",
        )

    def _stage_material(self, decoded: list[bytes], locale: str = "en") -> tuple[dict[str, Any], bool, str]:
        if self.image_to_record_service is None:
            raise ValueError("the IMAGE_TO_RECORD service is unavailable")
        result = self.image_to_record_service.inspect(decoded[0], locale)
        return (
            result,
            False,
            "แบบฟอร์มขอซื้อวัสดุส่งต่อไปยัง IMAGE_TO_RECORD"
            if locale == "th"
            else "a material request form routes to IMAGE_TO_RECORD",
        )

    def _prepend_classify_step(self, inspection_id: str, step: AgentStep) -> list[dict[str, Any]]:
        record = self.repository.get_inspection(inspection_id)
        if record is None:
            raise ValueError("the staged inspection could not be found")
        stored = record["result"]
        existing = stored.get("agent_steps") or []
        steps = [step.model_dump(mode="json")]
        for index, item in enumerate(existing):
            steps.append({**item, "step_index": index + 2})
        stored["agent_steps"] = steps
        with closing(connect_database(self.repository.database_path)) as connection:
            connection.execute(
                "UPDATE inspections SET result_json = ?, updated_at = ? WHERE inspection_id = ?",
                (
                    json.dumps(stored, ensure_ascii=False, sort_keys=True),
                    _now(),
                    inspection_id,
                ),
            )
            connection.commit()
        return steps


def build_triage_service(
    repository: SQLiteRepository,
    profile_registry: ProfileRegistry,
    image_vs_image_service: ImageVsImageService | None,
    image_vs_api_service: ImageVsAPIService | None,
    image_to_record_service: ImageToRecordService | None,
    ocr_provider: Any | None,
    reasoning_provider: Any | None,
    provider_mode: str,
) -> AgentTriageService:
    return AgentTriageService(
        repository=repository,
        profile_registry=profile_registry,
        image_vs_image_service=image_vs_image_service,
        image_vs_api_service=image_vs_api_service,
        image_to_record_service=image_to_record_service,
        ocr_provider=ocr_provider,
        reasoning_provider=reasoning_provider,
        provider_mode=provider_mode,
    )
