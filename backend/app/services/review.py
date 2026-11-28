import copy
from datetime import datetime, timezone
from typing import Any

from backend.app.contracts import CheckStatus, ChecklistItem, ProfileDefinition
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.interfaces import OCRResult, ReasoningProvider
from backend.app.providers.mock import MockReasoningProvider
from backend.app.repositories import SQLiteRepository
from backend.app.services.agent_engine import InspectionAgentEngine, localize_reason, localize_rule_name
from backend.app.services.image_vs_api import ImageVsAPIService
from backend.app.services.image_vs_image import ImageVsImageService


class ReviewError(ValueError):
    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code


def _field_parts(field: str) -> list[str]:
    parts = field.split(".")
    if len(parts) > 2 or any(not part for part in parts):
        raise ReviewError("field is not part of the inspection result", 422)
    return parts


def read_field_value(extracted_data: dict[str, Any], field: str) -> Any:
    parts = _field_parts(field)
    if len(parts) == 1:
        if parts[0] not in extracted_data:
            raise ReviewError("field is not part of the inspection result", 422)
        return extracted_data[parts[0]]
    document = extracted_data.get(parts[0])
    if not isinstance(document, dict) or parts[1] not in document:
        raise ReviewError("field is not part of the inspection result", 422)
    return document[parts[1]]


def write_field_value(extracted_data: dict[str, Any], field: str, value: Any) -> None:
    parts = _field_parts(field)
    if len(parts) == 1:
        extracted_data[parts[0]] = value
        return
    document = extracted_data.get(parts[0])
    if not isinstance(document, dict) or parts[1] not in document:
        raise ReviewError("field is not part of the inspection result", 422)
    document[parts[1]] = value


def apply_field_edits(original_values: dict[str, Any], events: list[dict[str, Any]]) -> dict[str, Any]:
    values = copy.deepcopy(original_values)
    for event in events:
        if event["event_type"] == "field_edited":
            details = event["details"]
            write_field_value(values, details["field"], copy.deepcopy(details["edited_value"]))
    return values


VALUE_FIELDS = (
    "invoice_number",
    "purchase_order_number",
    "billing_note_number",
    "contract_no",
    "asset_id",
    "returned_quantity",
    "date",
    "requester",
    "total",
    "is_tax_invoice",
    "signed",
    "approver_signed",
    "signature_present",
)


def _document_numbers(extracted_data: dict[str, Any]) -> dict[str, str]:
    numbers: dict[str, str] = {}
    for key in ("invoice_number", "purchase_order_number", "billing_note_number", "contract_no"):
        value = extracted_data.get(key)
        if isinstance(value, str) and value.strip():
            numbers.setdefault(key, value.strip())
    for value in extracted_data.values():
        if not isinstance(value, dict):
            continue
        for key in ("invoice_number", "purchase_order_number", "billing_note_number", "contract_no"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                numbers.setdefault(key, candidate.strip())
    return numbers


def _document_label(extracted_data: dict[str, Any]) -> str:
    labels = []
    for value in extracted_data.values():
        if not isinstance(value, dict):
            continue
        for key in ("invoice_number", "purchase_order_number", "billing_note_number", "contract_no"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                labels.append(candidate.strip())
                break
    if labels:
        return ", ".join(dict.fromkeys(labels))
    numbers = _document_numbers(extracted_data)
    if numbers:
        return ", ".join(f"{name} {value}" for name, value in numbers.items())
    return "this record"


def _value_summary(extracted_data: dict[str, Any], limit: int = 8) -> list[str]:
    values: list[str] = []
    for name, value in extracted_data.items():
        if isinstance(value, dict):
            for key in VALUE_FIELDS:
                candidate = value.get(key)
                if candidate is None or candidate == "" or isinstance(candidate, (dict, list)):
                    continue
                values.append(f"{name}.{key}={candidate}")
                if len(values) >= limit:
                    return values
            continue
        if value is None or value == "" or isinstance(value, (dict, list)):
            continue
        values.append(f"{name}={value}")
        if len(values) >= limit:
            return values
    return values


def _check_summary(checklist: list[dict[str, Any]]) -> tuple[int, int, list[dict[str, Any]]]:
    passed = [item for item in checklist if item.get("status") == "PASS"]
    unresolved = [item for item in checklist if item.get("status") != "PASS"]
    return len(passed), len(checklist), unresolved


def _issue_lines(checklist: list[dict[str, Any]], locale: str) -> list[str]:
    if locale == "th":
        return [
            f"{localize_rule_name(str(item.get('rule_name') or ''), locale)}: "
            f"{localize_reason(str(item.get('reason') or ''), locale)}"
            for item in checklist
        ]
    return [f"{item['rule_name']}: {item['reason']}" for item in checklist]


def _thai_brief_line(line: str) -> str:
    text = line.strip()
    if text.startswith("Risk "):
        return f"ความเสี่ยง {text[len('Risk '):]}"
    if text.startswith("Primary finding: "):
        return f"ข้อค้นพบหลัก: {text[len('Primary finding: '):]}"
    if text.startswith("Approver action before confirm: "):
        return f"การดำเนินการก่อนยืนยัน: {text[len('Approver action before confirm: '):]}"
    if any("\u0e00" <= character <= "\u0e7f" for character in text):
        return text
    return f"ข้อค้นพบ: {text}"


class ReviewService:
    def __init__(
        self,
        repository: SQLiteRepository,
        profile_registry: ProfileRegistry,
        reasoning_provider: ReasoningProvider | None = None,
        image_vs_image_service: ImageVsImageService | None = None,
        image_vs_api_service: ImageVsAPIService | None = None,
        agent_engine: InspectionAgentEngine | None = None,
    ):
        self.repository = repository
        self.profile_registry = profile_registry
        self.reasoning_provider = reasoning_provider or MockReasoningProvider()
        self.image_vs_image_service = image_vs_image_service or ImageVsImageService(repository, profile_registry)
        self.image_vs_api_service = image_vs_api_service or ImageVsAPIService(repository, profile_registry)
        self.agent_engine = agent_engine or InspectionAgentEngine(
            repository=repository,
            reasoning_provider=self.reasoning_provider,
            provider_mode="mock",
        )

    def get(self, inspection_id: str) -> dict[str, Any]:
        record = self._record_or_404(inspection_id)
        events = self.repository.list_audit_events(inspection_id)
        human_values = self._human_values(record["result"]["extracted_data"], events)
        return {
            "inspection_id": inspection_id,
            "profile_id": record["profile_id"],
            "status": record["status"],
            "original_result": record["result"],
            "human_values": human_values,
            "audit_events": events,
        }

    def edit(self, inspection_id: str, field: str, value: Any, actor: str, reason: str) -> dict[str, Any]:
        record = self._record_or_404(inspection_id)
        original_values = record["result"].get("extracted_data", {})
        original_value = read_field_value(original_values, field)
        self._require_label(actor, "actor")
        self._require_label(reason, "reason")
        self._append_event(
            inspection_id,
            "field_edited",
            actor,
            {"field": field, "original_value": original_value, "edited_value": value, "reason": reason},
        )
        return self.get(inspection_id)

    def recheck(self, inspection_id: str, actor: str, locale: str | None = None) -> dict[str, Any]:
        record = self._record_or_404(inspection_id)
        self._require_label(actor, "actor")
        active_locale = locale or self._record_locale(record)
        original_values = record["result"].get("extracted_data", {})
        events = self.repository.list_audit_events(inspection_id)
        effective_values = self._human_values(original_values, events)
        profile = self.profile_registry.load(record["profile_id"])
        unresolved_fields = [field for field in self._required_fields(profile, record["mode"]) if self._missing(effective_values.get(field))]
        checklist = self._recalculated_checklist(record, profile, effective_values, events, active_locale)
        unresolved_checks = [item["rule_name"] for item in checklist if item["status"] != "PASS"]
        status = "NEEDS_REVIEW" if unresolved_fields or unresolved_checks else "READY_TO_APPROVE"
        self.repository.set_inspection_status(inspection_id, status, self._now())
        self._append_event(
            inspection_id,
            "rechecked",
            actor,
            {
                "status": status,
                "unresolved_fields": unresolved_fields,
                "unresolved_checks": unresolved_checks,
                "checklist": checklist,
            },
        )
        review = self.get(inspection_id)
        review["checklist"] = checklist
        return review

    def confirm(self, inspection_id: str, actor: str, action: str, reason: str) -> dict[str, Any]:
        record = self._record_or_404(inspection_id)
        self._require_label(actor, "actor")
        self._require_label(reason, "reason")
        if action != "confirm":
            raise ReviewError("explicit action 'confirm' is required", 422)
        original_values = record["result"].get("extracted_data", {})
        events = self.repository.list_audit_events(inspection_id)
        effective_values = self._human_values(original_values, events)
        profile = self.profile_registry.load(record["profile_id"])
        unresolved = [field for field in self._required_fields(profile, record["mode"]) if self._missing(effective_values.get(field))]
        if unresolved:
            raise ReviewError(f"required values are unresolved: {', '.join(unresolved)}", 409)
        checklist = self._recalculated_checklist(
            record, profile, effective_values, events, self._record_locale(record)
        )
        unresolved_checks = [item["rule_name"] for item in checklist if item["status"] != "PASS"]
        if unresolved_checks:
            raise ReviewError(f"checks are unresolved: {', '.join(unresolved_checks)}", 409)
        self.repository.set_inspection_status(inspection_id, "CONFIRMED", self._now())
        self._append_event(inspection_id, "decision", actor, {"decision": "confirmed", "reason": reason})
        review = self.get(inspection_id)
        review["checklist"] = checklist
        return review

    def list_recent(self, limit: int = 20) -> dict[str, Any]:
        records = self.repository.list_inspections(limit)
        return {"count": len(records), "inspections": [self._summary(record) for record in records]}

    def ask_copilot(self, inspection_id: str, actor: str, message: str, locale: str = "th") -> dict[str, Any]:
        record = self._record_or_404(inspection_id)
        self._require_label(actor, "actor")
        text = message.strip() if isinstance(message, str) else ""
        if not text or len(text) > 1000:
            raise ReviewError("message must be 1 to 1000 non-blank characters", 422)
        if locale not in {"th", "en"}:
            raise ReviewError("locale must be th or en", 422)
        effective_values, checklist, anomalies = self._review_context(record)
        tools_used, findings = self._copilot_tool_findings(record, effective_values)
        payload = self._inspection_payload(record, effective_values, checklist, anomalies)
        answer = None
        followups: list[str] = []
        answer_copilot = getattr(self.reasoning_provider, "answer_copilot", None)
        if callable(answer_copilot):
            try:
                live = answer_copilot(payload, text, locale, findings)
                if isinstance(live, dict) and isinstance(live.get("answer"), str) and live["answer"].strip():
                    answer = live["answer"].strip()
                    raw_followups = live.get("suggested_followups")
                    if isinstance(raw_followups, list):
                        followups = [item.strip() for item in raw_followups if isinstance(item, str) and item.strip()]
            except Exception:
                answer = None
        if answer is None:
            answer, followups = self._mock_copilot_answer(inspection_id, effective_values, checklist, findings, locale)
        self._append_event(
            inspection_id,
            "agent_copilot",
            actor,
            {"question": text, "answer": answer, "tools_used": tools_used},
        )
        return {
            "inspection_id": inspection_id,
            "answer": answer,
            "tools_used": tools_used,
            "suggested_followups": followups,
            "audit_events": self.repository.list_audit_events(inspection_id),
        }

    def draft_memo(
        self,
        inspection_id: str,
        actor: str,
        tone: str = "polite_vendor",
        locale: str = "th",
    ) -> dict[str, Any]:
        record = self._record_or_404(inspection_id)
        self._require_label(actor, "actor")
        if tone not in {"polite_vendor", "internal_escalation"}:
            raise ReviewError("tone must be polite_vendor or internal_escalation", 422)
        if locale not in {"th", "en"}:
            raise ReviewError("locale must be th or en", 422)
        effective_values, checklist, anomalies = self._review_context(record)
        payload = self._inspection_payload(record, effective_values, checklist, anomalies)
        memo = None
        draft_vendor_memo = getattr(self.reasoning_provider, "draft_vendor_memo", None)
        if callable(draft_vendor_memo):
            try:
                live = draft_vendor_memo(payload, tone, locale)
                if (
                    isinstance(live, dict)
                    and all(isinstance(live.get(name), str) and live[name].strip() for name in ("subject", "body", "recommended_action"))
                ):
                    memo = {
                        "subject": live["subject"].strip(),
                        "body": live["body"].strip(),
                        "recommended_action": live["recommended_action"].strip(),
                    }
            except Exception:
                memo = None
        if memo is None:
            memo = self._mock_memo(record, effective_values, checklist, tone, locale)
        self._append_event(
            inspection_id,
            "memo_drafted",
            actor,
            {
                "subject": memo["subject"],
                "body": memo["body"],
                "recommended_action": memo["recommended_action"],
                "tone": tone,
                "locale": locale,
            },
        )
        return {
            "inspection_id": inspection_id,
            "subject": memo["subject"],
            "body": memo["body"],
            "recommended_action": memo["recommended_action"],
            "tone": tone,
            "locale": locale,
            "audit_events": self.repository.list_audit_events(inspection_id),
        }

    def _review_context(
        self,
        record: dict[str, Any],
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
        events = self.repository.list_audit_events(record["inspection_id"])
        effective_values = self._human_values(record["result"].get("extracted_data", {}), events)
        profile = self.profile_registry.load(record["profile_id"])
        checklist = self._recalculated_checklist(record, profile, effective_values, events)
        anomalies = record["result"].get("anomalies") or []
        return effective_values, checklist, anomalies

    def _inspection_payload(
        self,
        record: dict[str, Any],
        effective_values: dict[str, Any],
        checklist: list[dict[str, Any]],
        anomalies: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return {
            "inspection_id": record["inspection_id"],
            "profile_id": record["profile_id"],
            "mode": record["mode"],
            "status": record["status"],
            "human_values": effective_values,
            "checklist": checklist,
            "anomalies": anomalies,
        }

    def _copilot_tool_findings(
        self,
        record: dict[str, Any],
        effective_values: dict[str, Any],
    ) -> tuple[list[str], dict[str, Any]]:
        engine = self.agent_engine
        numbers = _document_numbers(effective_values)
        tools_used: list[str] = []
        findings: dict[str, Any] = {"duplicates": [], "lookup": None, "math": []}
        try:
            duplicates = engine.check_duplicate_history_tool(effective_values, record["inspection_id"])
            findings["duplicates"] = [item.model_dump(mode="json") for item in duplicates]
            tools_used.append("check_duplicate_history_tool")
        except Exception:
            findings["duplicates"] = []
        try:
            if record["mode"] == "IMAGE_VS_IMAGE":
                key = numbers.get("purchase_order_number")
                found = engine.lookup_purchase_order_tool(key)
                findings["lookup"] = {"tool": "lookup_purchase_order_tool", "key": key, "found": found is not None}
                tools_used.append("lookup_purchase_order_tool")
            elif record["mode"] == "IMAGE_VS_API":
                key = numbers.get("contract_no")
                found = engine.lookup_contract_tool(key)
                findings["lookup"] = {"tool": "lookup_contract_tool", "key": key, "found": found is not None}
                tools_used.append("lookup_contract_tool")
        except Exception:
            findings["lookup"] = None
        try:
            math_findings = engine.verify_line_math_tool(effective_values)
            findings["math"] = [item.model_dump(mode="json") for item in math_findings]
            tools_used.append("verify_line_math_tool")
        except Exception:
            findings["math"] = []
        return tools_used, findings

    def _mock_copilot_answer(
        self,
        inspection_id: str,
        effective_values: dict[str, Any],
        checklist: list[dict[str, Any]],
        findings: dict[str, Any],
        locale: str,
    ) -> tuple[str, list[str]]:
        label = _document_label(effective_values)
        passed, total, unresolved = _check_summary(checklist)
        values = _value_summary(effective_values)
        issues = _issue_lines(unresolved, locale)
        lookup = findings.get("lookup") or {}
        duplicate_count = len(findings.get("duplicates") or [])
        math_count = len(findings.get("math") or [])
        if locale == "th":
            sentences = [f"ผลการตรวจ {inspection_id} สำหรับ {label} ผ่าน {passed}/{total} รายการ"]
            if issues:
                sentences.append("รายการที่ยังไม่ผ่าน: " + "; ".join(issues))
            else:
                sentences.append("ทุกรายการผ่านแล้ว แต่ยังต้องให้เจ้าหน้าที่ตรวจและยืนยันด้วยตนเอง")
            if values:
                sentences.append("ค่าที่บันทึกไว้: " + ", ".join(values))
            tool_notes = [f"พบเลขที่เอกสารซ้ำในประวัติ {duplicate_count} รายการ"]
            if lookup:
                tool_notes.append(
                    f"ค้นหา {lookup.get('key') or 'เลขที่อ้างอิง'} ในข้อมูลอ้างอิง "
                    f"{'พบ' if lookup.get('found') else 'ไม่พบ'}"
                )
            tool_notes.append(f"พบข้อคลาดเคลื่อนทางคณิตศาสตร์ {math_count} รายการ")
            sentences.append("ผลจากเครื่องมือ: " + "; ".join(tool_notes))
            followups = [
                "ตรวจสอบรายการที่ยังไม่ผ่านและแก้ไขค่าที่ถูกต้อง",
                "เปิดเอกสารต้นฉบับเทียบก่อนยืนยันรายการ",
            ]
        else:
            sentences = [f"Inspection {inspection_id} for {label} passes {passed} of {total} checks"]
            if issues:
                sentences.append("Checks needing review: " + "; ".join(issues))
            else:
                sentences.append("Every check passed, and a person still has to review and confirm the record")
            if values:
                sentences.append("Stored values: " + ", ".join(values))
            tool_notes = [f"duplicate document numbers in history: {duplicate_count}"]
            if lookup:
                tool_notes.append(
                    f"reference lookup for {lookup.get('key') or 'the reference number'} "
                    f"{'found a record' if lookup.get('found') else 'found no record'}"
                )
            tool_notes.append(f"arithmetic findings: {math_count}")
            sentences.append("Tool findings: " + "; ".join(tool_notes))
            followups = [
                "Review the unresolved checks and correct the values",
                "Compare the source documents before confirming the record",
            ]
        return ". ".join(sentence.rstrip(".") for sentence in sentences) + ".", followups

    def _mock_memo(
        self,
        record: dict[str, Any],
        effective_values: dict[str, Any],
        checklist: list[dict[str, Any]],
        tone: str,
        locale: str,
    ) -> dict[str, str]:
        label = _document_label(effective_values)
        passed, total, unresolved = _check_summary(checklist)
        issues = _issue_lines(unresolved, locale)
        warnings = [
            f"{item.get('title')}: {item.get('detail')}"
            for item in record["result"].get("anomalies") or []
            if item.get("severity") == "WARNING"
        ]
        if locale == "th":
            warnings = [
                f"{localize_reason(str(item.get('title') or ''), locale)}: "
                f"{localize_reason(str(item.get('detail') or ''), locale)}"
                for item in record["result"].get("anomalies") or []
                if item.get("severity") == "WARNING"
            ]
        if not issues and not warnings:
            if locale == "th":
                return {
                    "subject": f"บันทึกยืนยันสำหรับ {label}",
                    "body": (
                        f"รายการ {label} ผ่านการตรวจครบ {total} รายการ ไม่พบรายการที่ต้องแก้ไข "
                        "เอกสารฉบับนี้จัดทำโดยระบบตรวจเอกสารและต้องให้เจ้าหน้าที่ตรวจสอบก่อนดำเนินการต่อ"
                    ),
                    "recommended_action": "เจ้าหน้าที่สามารถยืนยันรายการได้ โดยไม่ต้องติดต่อผู้ขาย",
                }
            return {
                "subject": f"Confirmation note for {label}",
                "body": (
                    f"All {total} checks passed for {label} and no correction is needed. "
                    "This note was prepared by the inspection agent and must be reviewed by a person."
                ),
                "recommended_action": "A person can confirm the record; no vendor action is required.",
            }
        findings = issues + warnings
        numbered = "\n".join(f"{index}. {item}" for index, item in enumerate(findings, start=1))
        risk = str(record["result"].get("risk_level") or "LOW")
        brief_lines = [
            line
            for line in record["result"].get("executive_brief_lines") or []
            if isinstance(line, str) and line.strip()
        ]
        if risk != "LOW" and brief_lines:
            if locale == "th":
                numbered = (
                    f"{numbered}\n\nระดับความเสี่ยง: {risk}\n"
                    + "\n".join(_thai_brief_line(line) for line in brief_lines)
                )
            else:
                numbered = f"{numbered}\n\nRisk level: {risk}\n" + "\n".join(brief_lines)
        if locale == "th":
            if tone == "internal_escalation":
                return {
                    "subject": f"ขอพิจารณา: รายการที่ยังไม่ผ่านของ {label}",
                    "body": (
                        f"รายการ {label} ผ่าน {passed}/{total} รายการ และยังมีข้อที่ต้องพิจารณา:\n{numbered}\n"
                        "ความเสี่ยง: หากยืนยันรายการก่อนแก้ไข อาจบันทึกข้อมูลที่ไม่ตรงกับเอกสารต้นฉบับ "
                        "เอกสารฉบับนี้จัดทำโดยระบบตรวจเอกสารและต้องให้เจ้าหน้าที่ตรวจสอบก่อนดำเนินการต่อ"
                    ),
                    "recommended_action": "ให้หัวหน้างานตรวจรายการที่ยังไม่ผ่านและตัดสินใจขั้นตอนถัดไป",
                }
            return {
                "subject": f"ขอให้แก้ไขเอกสาร {label}",
                "body": (
                    f"เรียนผู้ขาย\n\nรายการ {label} ผ่าน {passed}/{total} รายการ และพบข้อที่ต้องแก้ไข:\n{numbered}\n"
                    "กรุณาตรวจสอบและส่งเอกสารฉบับแก้ไขหรือเอกสารทดแทน "
                    "เอกสารฉบับนี้จัดทำโดยระบบตรวจเอกสารและต้องให้เจ้าหน้าที่ตรวจสอบก่อนส่ง"
                ),
                "recommended_action": "ให้เจ้าหน้าที่ตรวจข้อความแล้วส่งคำขอแก้ไขให้ผู้ขาย",
            }
        if tone == "internal_escalation":
            return {
                "subject": f"Escalation: unresolved findings on {label}",
                "body": (
                    f"{label} passes {passed} of {total} checks and still needs a decision:\n{numbered}\n"
                    "Risk: confirming the record before these findings are resolved could store values that "
                    "do not match the source documents. This memo was prepared by the inspection agent and "
                    "must be reviewed by a person."
                ),
                "recommended_action": "A supervisor should review the unresolved findings and decide the next step.",
            }
        return {
            "subject": f"Request for correction on {label}",
            "body": (
                f"Dear vendor,\n\n{label} passes {passed} of {total} checks and shows the following "
                f"findings:\n{numbered}\n\nPlease review them and send a corrected or replacement "
                "document. This memo was prepared by the inspection agent and must be reviewed by a "
                "person before it is sent."
            ),
            "recommended_action": "A person should review the wording and send the correction request.",
        }

    def _summary(self, record: dict[str, Any]) -> dict[str, Any]:
        if record["latest_recheck_checklist"] is not None:
            checklist = record["latest_recheck_checklist"]
        elif record["status"] == "CONFIRMED":
            checklist = self._confirmed_checklist(record["inspection_id"])
        else:
            checklist = record["result"].get("checklist") or []
        return {
            "inspection_id": record["inspection_id"],
            "profile_id": record["profile_id"],
            "mode": record["mode"],
            "status": record["status"],
            "overall_status": record["result"].get("overall_status"),
            "checks_passed": sum(1 for item in checklist if item.get("status") == "PASS"),
            "checks_total": len(checklist),
            "audit_count": record["audit_count"],
            "created_at": record["created_at"],
            "updated_at": record["updated_at"],
        }

    def _confirmed_checklist(self, inspection_id: str) -> list[dict[str, Any]]:
        record = self._record_or_404(inspection_id)
        events = self.repository.list_audit_events(inspection_id)
        effective_values = self._human_values(record["result"].get("extracted_data", {}), events)
        profile = self.profile_registry.load(record["profile_id"])
        return self._recalculated_checklist(record, profile, effective_values, events)

    def _record_or_404(self, inspection_id: str) -> dict[str, Any]:
        self.repository.initialize()
        record = self.repository.get_inspection(inspection_id)
        if record is None:
            raise ReviewError("inspection not found", 404)
        return record

    def _recalculated_checklist(
        self,
        record: dict[str, Any],
        profile: ProfileDefinition,
        effective_values: dict[str, Any],
        events: list[dict[str, Any]] | None = None,
        locale: str = "en",
    ) -> list[dict[str, Any]]:
        mode = record["mode"]
        if mode == "IMAGE_VS_IMAGE":
            effective_values = self._etl_refreshed_values(effective_values, events or [], profile)
            checklist = self.image_vs_image_service.evaluate_extracted(effective_values, profile)
            failed_documents = [
                name
                for name, document in effective_values.items()
                if isinstance(document, dict) and document.get("_provider_error")
            ]
            if failed_documents:
                reason = "; ".join(
                    f"{name}: {effective_values[name].get('_provider_error')}" for name in failed_documents
                )
                checklist.insert(
                    0,
                    ChecklistItem(
                        rule_name="ocr_provider_status",
                        doc_1_value=failed_documents,
                        reference_value=None,
                        status=CheckStatus.WARNING,
                        reason=f"Live OCR is unavailable for {', '.join(failed_documents)}; human review is required: {reason}",
                    ),
                )
            return self._with_policy_checks(
                [
                    {
                        **item.model_dump(mode="json"),
                        "reason": localize_reason(item.reason, locale),
                    }
                    for item in checklist
                ],
                profile,
                effective_values,
                locale,
            )
        if mode == "IMAGE_VS_API":
            return self._with_policy_checks(
                [
                    {
                        **item.model_dump(mode="json"),
                        "reason": localize_reason(item.reason, locale),
                    }
                    for item in self._image_vs_api_checklist(effective_values, profile)
                ],
                profile,
                effective_values,
                locale,
            )
        stored_result = record["result"]
        ocr_result = OCRResult(
            profile_id=record["profile_id"],
            raw_text="",
            extracted_data=effective_values,
            field_evidence=stored_result.get("field_evidence", {}),
            provider=stored_result.get("processing_node") or "stored-result",
        )
        evaluated = self.reasoning_provider.evaluate(profile, ocr_result)
        return self._with_policy_checks(
            [
                {
                    **item.model_dump(mode="json"),
                    "reason": localize_reason(item.reason, locale),
                }
                for item in evaluated.checklist
            ],
            profile,
            effective_values,
            locale,
        )

    def _with_policy_checks(
        self,
        checklist: list[dict[str, Any]],
        profile: ProfileDefinition,
        effective_values: dict[str, Any],
        locale: str = "en",
    ) -> list[dict[str, Any]]:
        if not profile.ai_policies:
            return checklist
        existing = {item["rule_name"] for item in checklist}
        for policy_item in self.agent_engine.evaluate_policies(profile, effective_values, locale=locale):
            if policy_item.rule_name in existing:
                continue
            checklist.append(policy_item.model_dump(mode="json"))
        return checklist

    def _record_locale(self, record: dict[str, Any]) -> str:
        locale = record["result"].get("locale")
        return locale if locale in {"th", "en"} else "en"

    def _etl_refreshed_values(
        self, effective_values: dict[str, Any], events: list[dict[str, Any]], profile: ProfileDefinition
    ) -> dict[str, Any]:
        purchase_order = effective_values.get("purchase_order")
        invoice = effective_values.get("invoice")
        if not isinstance(purchase_order, dict) or not isinstance(invoice, dict):
            return effective_values
        if purchase_order.get("source") != "mock_po_etl" and "_po_lookup_status" not in purchase_order:
            return effective_values
        if not any("/api/mock-etl/purchase-orders" in entry for entry in profile.lookup_api):
            return effective_values
        edited_fields = {
            event["details"].get("field")
            for event in events
            if event.get("event_type") == "field_edited" and isinstance(event.get("details"), dict)
        }
        candidates: list[Any] = []
        if "invoice.purchase_order_number" in edited_fields:
            candidates.append(invoice.get("purchase_order_number"))
        if "purchase_order.purchase_order_number" in edited_fields:
            candidates.append(purchase_order.get("purchase_order_number"))
        resolved = None
        for candidate in candidates:
            if isinstance(candidate, str) and candidate.strip():
                resolved = self.image_vs_image_service.resolve_po_from_etl(candidate)
                if resolved is not None:
                    break
        if resolved is None:
            return effective_values
        for event in events:
            if event.get("event_type") != "field_edited" or not isinstance(event.get("details"), dict):
                continue
            field = event["details"].get("field") or ""
            if field.startswith("purchase_order."):
                resolved[field.split(".", 1)[1]] = copy.deepcopy(event["details"].get("edited_value"))
        values = copy.deepcopy(effective_values)
        values["purchase_order"] = resolved
        return values

    def _image_vs_api_checklist(self, effective_values: dict[str, Any], profile: ProfileDefinition) -> list[ChecklistItem]:
        service = self.image_vs_api_service
        raw_contract = effective_values.get("contract_no")
        contract_no = raw_contract.strip() if isinstance(raw_contract, str) and raw_contract.strip() else None
        reference = None
        reference_error = None
        if contract_no is not None:
            try:
                reference = service.reference_provider.lookup(contract_no)
            except Exception:
                reference_error = "mock reference provider is unavailable"
        checklist = service._checklist(effective_values, reference, contract_no, reference_error, profile)
        provider_error = effective_values.get("_provider_error")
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
        return checklist

    def _append_event(self, inspection_id: str, event_type: str, actor: str, details: dict[str, Any]) -> None:
        self.repository.append_audit_event(
            inspection_id,
            {"event_type": event_type, "actor": actor, "occurred_at": self._now(), "details": details},
        )

    def _human_values(self, original_values: dict[str, Any], events: list[dict[str, Any]]) -> dict[str, Any]:
        return apply_field_edits(original_values, events)

    def _required_fields(self, profile, mode: str | None = None) -> list[str]:
        if mode == "IMAGE_VS_IMAGE":
            return []
        if mode == "IMAGE_VS_API":
            return ["contract_no", "asset_id", "returned_quantity"]
        for rule in profile.rules:
            required_fields = rule.model_dump().get("required_fields")
            if required_fields:
                return list(required_fields)
        return list(profile.fields)

    def _missing(self, value: Any) -> bool:
        return value is None or value == "" or value == []

    def _require_label(self, value: str, label: str) -> None:
        if not value.strip():
            raise ReviewError(f"{label} is required", 422)

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
