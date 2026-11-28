import json
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from backend.app.contracts import (
    AgentStep,
    CheckStatus,
    ChecklistItem,
    ContextualAnomaly,
    ProfileDefinition,
)
from backend.app.repositories import SQLiteRepository

VAT_RATE = Decimal("0.07")
DOCUMENT_NUMBER_FIELDS = ("invoice_number", "purchase_order_number", "contract_no")
SIGNATURE_FIELDS = ("signed", "approver_signed", "signature_present")
CHARGE_FIELDS = ("notes", "remarks", "footnote", "freight_charge", "shipping_charge", "raw_text")
WEEKEND_TOKENS = ("weekend", "saturday", "sunday", "เสาร์", "อาทิตย์")
DATE_FIELDS = (
    "purchase_order_date",
    "po_date",
    "approval_date",
    "delivery_date",
    "invoice_date",
    "billing_date",
    "date",
)
HIGH_RISK_ANOMALY_ORDER = (
    "cross_doc_root_cause",
    "chronological_order_violation",
    "line_math_discrepancy",
    "duplicate_document_history",
)
HIGH_RISK_ANOMALY_CODES = set(HIGH_RISK_ANOMALY_ORDER)
RULE_NAMES_TH = {
    "billing_invoice_number_match": "เลขที่ใบกำกับภาษีในใบวางบิล",
    "billing_total_match": "ยอดรวมใบวางบิลกับใบแจ้งหนี้",
    "purchase_order_number_match": "เลขที่ใบสั่งซื้อ",
    "item_identity_match": "รายการสินค้า",
    "quantity_match": "จำนวนสินค้า",
    "total_match": "ยอดรวมเอกสาร",
    "tax_invoice_header_check": "หัวข้อใบกำกับภาษี",
    "po_approver_signature_check": "ลายเซ็นผู้อนุมัติใบสั่งซื้อ",
    "billing_note_signature_check": "ลายเซ็นในใบวางบิล",
    "invoice_signature_check": "ลายเซ็นในใบแจ้งหนี้",
    "purchase_order_lookup": "การค้นหาใบสั่งซื้อ",
    "asset_id_match": "รหัสทรัพย์สิน",
    "returned_quantity_match": "จำนวนที่คืน",
    "ocr_provider_status": "สถานะ OCR",
    "provider_status": "สถานะผู้ให้บริการ AI",
    "signature_review": "ลายเซ็น",
    "policy_limit_exceeded": "วงเงินของเอกสาร",
    "weekend_date": "การลงวันที่วันหยุด",
    "signature_unclear": "ลายเซ็นไม่ชัดเจน",
    "missing_attachment": "เอกสารแนบ",
}
REASON_LABELS_TH = {
    "billing note invoice number": "เลขที่ใบกำกับภาษีในใบวางบิล",
    "billing note total": "ยอดรวมในใบวางบิล",
    "purchase order number": "เลขที่ใบสั่งซื้อ",
    "total": "ยอดรวม",
    "purchase_order_number": "เลขที่ใบสั่งซื้อ",
    "asset_id": "รหัสทรัพย์สิน",
    "returned quantity": "จำนวนที่คืน",
}
REASON_EXACT_TH = {
    "Invoice carries the tax-invoice header": "ใบแจ้งหนี้มีหัวข้อใบกำกับภาษีตามที่กำหนด",
    "The invoice header does not show a tax invoice; human review is required": "หัวข้อใบแจ้งหนี้ไม่ได้ระบุว่าเป็นใบกำกับภาษี ต้องให้เจ้าหน้าที่ตรวจสอบ",
    "Purchase order shows an approver signature": "ใบสั่งซื้อมีลายเซ็นผู้อนุมัติ",
    "The purchase order has no approver signature; human review is required": "ใบสั่งซื้อไม่มีลายเซ็นผู้อนุมัติ ต้องให้เจ้าหน้าที่ตรวจสอบ",
    "Billing note shows a signature": "ใบวางบิลมีลายเซ็น",
    "The billing note has no signature; human review is required": "ใบวางบิลไม่มีลายเซ็น ต้องให้เจ้าหน้าที่ตรวจสอบ",
    "Invoice shows a signature": "ใบแจ้งหนี้มีลายเซ็น",
    "The invoice has no signature; human review is required": "ใบแจ้งหนี้ไม่มีลายเซ็น ต้องให้เจ้าหน้าที่ตรวจสอบ",
    "total matches": "ยอดรวมตรงกัน",
    "total does not match": "ยอดรวมไม่ตรงกัน",
    "Contract reference is missing; reference lookup was not attempted": "ไม่พบเลขที่สัญญา จึงยังไม่ได้ค้นหาข้อมูลอ้างอิง",
    "Contract reference was not found in the mock reference data": "ไม่พบเลขที่สัญญาในข้อมูลอ้างอิงจำลอง",
    "mock reference provider is unavailable": "ผู้ให้บริการข้อมูลอ้างอิงจำลองไม่พร้อมใช้งาน",
    "No item rows could be matched between the documents; human review is required": "ไม่สามารถจับคู่รายการสินค้าระหว่างเอกสารได้ ต้องให้เจ้าหน้าที่ตรวจสอบ",
    "Item rows are missing from one or both documents": "ไม่พบรายการสินค้าในเอกสารอย่างน้อยหนึ่งฉบับ",
    "An item code is missing from one or both documents; human review is required": "ไม่พบรหัสสินค้าในเอกสารอย่างน้อยหนึ่งฉบับ ต้องให้เจ้าหน้าที่ตรวจสอบ",
    "Synthetic extracted value is present": "พบค่าที่สกัดได้จากเอกสาร",
    "Extracted value is present": "พบค่าที่สกัดได้จากเอกสาร",
    "Required value is missing": "ไม่พบค่าที่จำเป็น",
    "Signature is present": "พบลายเซ็น",
    "Signature is missing or unclear; human review is required": "ไม่พบลายเซ็นหรือลายเซ็นไม่ชัดเจน ต้องให้เจ้าหน้าที่ตรวจสอบ",
    "Unknown": "ไม่ทราบสาเหตุ",
    "Duplicate document number in stored history": "พบเลขที่เอกสารซ้ำในประวัติการตรวจ",
    "Duplicate document numbers in stored history": "พบเลขที่เอกสารซ้ำในประวัติการตรวจ",
    "Document total does not match the line arithmetic": "ยอดรวมเอกสารไม่ตรงกับการคำนวณรายการ",
    "Total mismatch traced to a documented charge": "ยอดรวมที่ไม่ตรงมีสาเหตุจากค่าใช้จ่ายที่ระบุไว้",
    "Invoice is dated before its purchase order": "ใบแจ้งหนี้ลงวันที่ก่อนใบสั่งซื้อ",
    "Delivery is dated before its purchase order": "การส่งมอบลงวันที่ก่อนใบสั่งซื้อ",
    "Billing note is dated before its invoice": "ใบวางบิลลงวันที่ก่อนใบแจ้งหนี้",
    "Document is not a tax invoice": "เอกสารไม่ใช่ใบกำกับภาษี",
    "Required signature is missing": "ไม่พบลายเซ็นที่จำเป็น",
    "One or more checklist items failed": "มีรายการตรวจที่ไม่ผ่าน",
}
REASON_PATTERNS_TH = (
    (re.compile(r"^(.+) is missing from one or both documents$"), lambda m: f"ไม่พบ{_label_th(m.group(1))}ในเอกสารอย่างน้อยหนึ่งฉบับ"),
    (re.compile(r"^(.+) matches$"), lambda m: f"{_label_th(m.group(1))}ตรงกัน"),
    (re.compile(r"^(.+) does not match$"), lambda m: f"{_label_th(m.group(1))}ไม่ตรงกัน"),
    (re.compile(r"^All (\d+) item rows match$"), lambda m: f"รายการสินค้าทั้งหมด {m.group(1)} รายการตรงกัน"),
    (re.compile(r"^Quantity does not match for item (.+)$"), lambda m: f"จำนวนไม่ตรงกันสำหรับรายการ {m.group(1)}"),
    (re.compile(r"^Quantity is missing for item (.+); human review is required$"), lambda m: f"ไม่พบจำนวนสำหรับรายการ {m.group(1)} ต้องให้เจ้าหน้าที่ตรวจสอบ"),
    (re.compile(r"^Quantities match for (\d+) matched item rows$"), lambda m: f"จำนวนตรงกันสำหรับรายการที่จับคู่ได้ {m.group(1)} รายการ"),
    (re.compile(r"^Duplicate item code (.+) prevents a reliable match; human review is required$"), lambda m: f"รหัสสินค้า {m.group(1)} ซ้ำ ทำให้จับคู่ได้ไม่น่าเชื่อถือ ต้องให้เจ้าหน้าที่ตรวจสอบ"),
    (re.compile(r"^Item rows differ between documents \(only in invoice: (.+); only in purchase order: (.+)\)$"), lambda m: f"รายการสินค้าในสองฉบับต่างกัน (มีเฉพาะในใบแจ้งหนี้: {m.group(1)}; มีเฉพาะในใบสั่งซื้อ: {m.group(2)})"),
    (re.compile(r"^Net unit price does not match for item (.+) \(invoice (.+), purchase order (.+)\)$"), lambda m: f"ราคาต่อหน่วยสุทธิไม่ตรงกันสำหรับรายการ {m.group(1)} (ใบแจ้งหนี้ {m.group(2)}, ใบสั่งซื้อ {m.group(3)})"),
    (re.compile(r"^total does not match \(root cause: (.+) traced to (.+)\)$"), lambda m: f"ยอดรวมไม่ตรงกัน (สาเหตุ: {m.group(1)} มาจาก {m.group(2)})"),
    (re.compile(r"^(.+) is missing from the document or mock reference$"), lambda m: f"ไม่พบ{_label_th(m.group(1))}ในเอกสารหรือข้อมูลอ้างอิงจำลอง"),
    (re.compile(r"^(.+) matches mock reference data$"), lambda m: f"{_label_th(m.group(1))}ตรงกับข้อมูลอ้างอิงจำลอง"),
    (re.compile(r"^(.+) does not match mock reference data$"), lambda m: f"{_label_th(m.group(1))}ไม่ตรงกับข้อมูลอ้างอิงจำลอง"),
    (re.compile(r"^Live OCR is unavailable; human review is required: (.+)$"), lambda m: f"OCR แบบเชื่อมต่อไม่พร้อมใช้งาน ต้องให้เจ้าหน้าที่ตรวจสอบ: {m.group(1)}"),
    (re.compile(r"^Live OCR is unavailable for (.+); human review is required: (.+)$"), lambda m: f"OCR แบบเชื่อมต่อไม่พร้อมใช้งานสำหรับ {m.group(1)} ต้องให้เจ้าหน้าที่ตรวจสอบ: {m.group(2)}"),
    (re.compile(r"^Purchase order (.+) was not found by the Mock PO ETL lookup; human review is required$"), lambda m: f"ไม่พบใบสั่งซื้อ {m.group(1)} จากการค้นหา Mock PO ETL ต้องให้เจ้าหน้าที่ตรวจสอบ"),
    (re.compile(r"^Purchase order number is missing from the invoice and the request; the Mock PO ETL lookup was not attempted and human review is required$"), lambda m: "ไม่พบเลขที่ใบสั่งซื้อในใบแจ้งหนี้และในคำขอ จึงยังไม่ได้ค้นหา Mock PO ETL และต้องให้เจ้าหน้าที่ตรวจสอบ"),
    (re.compile(r"^Live reasoning is unavailable; deterministic checks ran instead: (.+)$"), lambda m: f"การวิเคราะห์แบบเชื่อมต่อไม่พร้อมใช้งาน จึงใช้การตรวจแบบกำหนดกฎแทน: {m.group(1)}"),
)


def _label_th(label: str) -> str:
    return REASON_LABELS_TH.get(label, label)


def localize_rule_name(rule_name: str, locale: str = "en") -> str:
    if locale != "th":
        return rule_name
    return RULE_NAMES_TH.get(rule_name, rule_name.replace("_", " "))


def localize_reason(reason: str, locale: str = "en") -> str:
    if locale != "th" or not isinstance(reason, str):
        return reason
    if any("\u0e00" <= character <= "\u0e7f" for character in reason):
        return reason
    text = reason.strip()
    exact = REASON_EXACT_TH.get(text)
    if exact is not None:
        return exact
    for pattern, replacement in REASON_PATTERNS_TH:
        match = pattern.match(text)
        if match is not None:
            return replacement(match)
    return f"ผลการตรวจ: {text}"


def localize_checklist(items: list, locale: str = "en") -> list:
    if locale != "th":
        return items
    return [item.model_copy(update={"reason": localize_reason(item.reason, locale)}) for item in items]


@dataclass
class AgentAnalysis:
    steps: list[AgentStep] = field(default_factory=list)
    anomalies: list[ContextualAnomaly] = field(default_factory=list)
    policy_items: list[ChecklistItem] = field(default_factory=list)
    executive_summary: str | None = None
    recommended_action: str | None = None
    draft_vendor_memo: str | None = None
    risk_level: str = "LOW"
    executive_brief_lines: list[str] = field(default_factory=list)


def _decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict, set, frozenset)):
        return len(value) > 0
    return True


def _documents(extracted_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    documents: dict[str, dict[str, Any]] = {}
    for name, value in extracted_data.items():
        if isinstance(value, dict):
            documents[name] = value
    if not documents:
        documents["document"] = extracted_data
    return documents


def _flatten(extracted_data: dict[str, Any]) -> dict[str, Any]:
    flattened: dict[str, Any] = {}
    for name, value in extracted_data.items():
        if isinstance(value, dict):
            for key, inner in value.items():
                flattened.setdefault(key, inner)
        else:
            flattened.setdefault(name, value)
    return flattened


def _document_numbers(extracted_data: dict[str, Any]) -> dict[str, str]:
    numbers: dict[str, str] = {}
    for name, value in _flatten(extracted_data).items():
        if name in DOCUMENT_NUMBER_FIELDS and isinstance(value, str) and value.strip():
            numbers[name] = value.strip()
    return numbers


def _label(extracted_data: dict[str, Any]) -> str:
    numbers = _document_numbers(extracted_data)
    if not numbers:
        return "this record"
    return ", ".join(f"{name} {value}" for name, value in numbers.items())


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("/", "-")
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _provider_error(extracted_data: dict[str, Any]) -> str | None:
    for document in _documents(extracted_data).values():
        error = document.get("_provider_error")
        if isinstance(error, str) and error.strip():
            return error
    return None


class InspectionAgentEngine:
    def __init__(
        self,
        repository: SQLiteRepository,
        po_etl_fixture_path: str | Path | None = None,
        reference_fixture_path: str | Path | None = None,
        reasoning_provider: Any | None = None,
        provider_mode: str = "mock",
    ):
        fixture_root = Path(__file__).resolve().parents[2] / "data" / "fixtures"
        self.repository = repository
        self.po_etl_fixture_path = (
            Path(po_etl_fixture_path) if po_etl_fixture_path is not None else fixture_root / "mock_po_etl.json"
        )
        self.reference_fixture_path = (
            Path(reference_fixture_path) if reference_fixture_path is not None else fixture_root / "image_vs_api.json"
        )
        self.reasoning_provider = reasoning_provider
        self.provider_mode = provider_mode

    def analyze(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        checklist: list[ChecklistItem],
        inspection_id: str | None = None,
        locale: str = "en",
    ) -> AgentAnalysis:
        analysis = AgentAnalysis()
        steps = analysis.steps

        def tr(english: str, thai: str) -> str:
            return thai if locale == "th" else english

        def add(
            step_type: str,
            summary: str,
            tool_name: str | None = None,
            input_summary: str | None = None,
            output_summary: str | None = None,
        ) -> None:
            steps.append(
                AgentStep(
                    step_index=len(steps) + 1,
                    step_type=step_type,
                    tool_name=tool_name,
                    summary=summary,
                    input_summary=input_summary,
                    output_summary=output_summary,
                )
            )

        mode = profile.mode.value
        add(
            "plan",
            tr(
                f"Classified a {mode} inspection and planned document, history, and arithmetic checks",
                f"จัดประเภทการตรวจแบบ {mode} และวางแผนการตรวจเอกสาร ประวัติการตรวจ และการคำนวณ",
            ),
            output_summary=tr(
                f"{len(_documents(extracted_data))} document role(s), {len(checklist)} baseline checks",
                f"เอกสาร {len(_documents(extracted_data))} บทบาท และรายการตรวจพื้นฐาน {len(checklist)} รายการ",
            ),
        )

        numbers = _document_numbers(extracted_data)
        if mode == "IMAGE_VS_IMAGE":
            po_number = numbers.get("purchase_order_number")
            record = self.lookup_purchase_order_tool(po_number)
            add(
                "tool_call",
                tr(
                    "Looked up the purchase order in the Mock PO ETL data",
                    "ค้นหาใบสั่งซื้อในข้อมูล Mock PO ETL",
                ),
                tool_name="lookup_purchase_order_tool",
                input_summary=po_number
                or tr("missing purchase order number", "ไม่พบเลขที่ใบสั่งซื้อ"),
                output_summary=tr(
                    "record found" if record else "no ETL record found",
                    "พบข้อมูล" if record else "ไม่พบข้อมูล ETL",
                ),
            )
        if mode == "IMAGE_VS_API":
            contract_no = numbers.get("contract_no")
            record = self.lookup_contract_tool(contract_no)
            add(
                "tool_call",
                tr(
                    "Looked up the contract in the mock reference data",
                    "ค้นหาเลขที่สัญญาในข้อมูลอ้างอิงจำลอง",
                ),
                tool_name="lookup_contract_tool",
                input_summary=contract_no or tr("missing contract number", "ไม่พบเลขที่สัญญา"),
                output_summary=tr(
                    "reference found" if record else "no reference record found",
                    "พบข้อมูลอ้างอิง" if record else "ไม่พบข้อมูลอ้างอิง",
                ),
            )

        duplicates = self.check_duplicate_history_tool(extracted_data, inspection_id, locale)
        add(
            "tool_call",
            tr(
                "Scanned stored inspections for duplicate document numbers",
                "ตรวจสอบประวัติการตรวจที่บันทึกไว้เพื่อหาเลขที่เอกสารซ้ำ",
            ),
            tool_name="check_duplicate_history_tool",
            input_summary=", ".join(f"{name}={value}" for name, value in numbers.items())
            or tr("no document numbers", "ไม่พบเลขที่เอกสาร"),
            output_summary=tr(
                f"{len(duplicates)} duplicate finding(s)",
                f"พบเลขที่เอกสารซ้ำ {len(duplicates)} รายการ",
            ),
        )
        analysis.anomalies.extend(duplicates)

        math_findings = self.verify_line_math_tool(extracted_data, locale)
        add(
            "tool_call",
            tr(
                "Recomputed every priced line and the 7% VAT total",
                "คำนวณราคาทุกรายการและยอดรวมภาษีมูลค่าเพิ่ม 7% ใหม่",
            ),
            tool_name="verify_line_math_tool",
            input_summary=tr(
                f"{self._priced_line_count(extracted_data)} priced line(s)",
                f"รายการที่มีราคา {self._priced_line_count(extracted_data)} รายการ",
            ),
            output_summary=tr(
                f"{len(math_findings)} arithmetic finding(s)",
                f"พบข้อคลาดเคลื่อนทางคณิตศาสตร์ {len(math_findings)} รายการ",
            ),
        )
        analysis.anomalies.extend(math_findings)

        root_causes = self.investigate_root_causes_tool(extracted_data, checklist, locale)
        add(
            "tool_call",
            tr(
                "Traced a failing document total to its documented root cause",
                "สืบหาสาเหตุของยอดรวมเอกสารที่ไม่ผ่านไปยังค่าใช้จ่ายที่ระบุไว้",
            ),
            tool_name="investigate_root_causes_tool",
            input_summary=tr(
                f"{self._failing_total_rule_count(checklist)} failing total check(s)",
                f"รายการตรวจยอดรวมที่ไม่ผ่าน {self._failing_total_rule_count(checklist)} รายการ",
            ),
            output_summary=tr(
                f"{len(root_causes)} root-cause finding(s)",
                f"พบสาเหตุที่แท้จริง {len(root_causes)} รายการ",
            ),
        )
        analysis.anomalies.extend(root_causes)

        structural = self._structural_anomalies(extracted_data, checklist, locale)
        analysis.anomalies.extend(structural)
        live_note = self._merge_live_anomalies(profile, extracted_data, checklist, analysis, locale)
        analysis.anomalies = self._unique_anomalies(analysis.anomalies)
        add(
            "anomaly_scan",
            tr(
                "Scanned for contextual anomalies beyond the fixed checklist",
                "ตรวจหาความผิดปกติเชิงบริบทนอกเหนือรายการตรวจคงที่",
            ),
            output_summary=tr(
                f"{len(analysis.anomalies)} anomaly finding(s){live_note}",
                f"พบความผิดปกติ {len(analysis.anomalies)} รายการ{live_note}",
            ),
        )

        if profile.ai_policies:
            analysis.policy_items, policy_note = self._policy_items(
                profile, extracted_data, analysis.anomalies, locale
            )
            add(
                "policy_check",
                tr(
                    "Evaluated the profile's natural-language AI policies",
                    "ตรวจสอบนโยบาย AI ที่เป็นภาษาธรรมชาติของโปรไฟล์",
                ),
                input_summary=tr(
                    f"{len(profile.ai_policies)} policy statement(s)",
                    f"นโยบาย {len(profile.ai_policies)} ข้อ",
                ),
                output_summary=tr(
                    f"{len(analysis.policy_items)} policy check(s){policy_note}",
                    f"ผลการตรวจตามนโยบาย {len(analysis.policy_items)} รายการ{policy_note}",
                ),
            )

        combined = checklist + analysis.policy_items
        memo_note = self._synthesize(profile, extracted_data, combined, analysis, locale)
        add(
            "synthesize",
            tr(
                "Synthesized the executive summary and vendor memo",
                "สรุปผู้บริหารและร่างหนังสือถึงผู้ขาย",
            ),
            output_summary=tr(
                f"memo {'written' if analysis.draft_vendor_memo else 'not needed'}{memo_note}",
                f"{'เขียนหนังสือแล้ว' if analysis.draft_vendor_memo else 'ไม่ต้องเขียนหนังสือ'}{memo_note}",
            ),
        )
        return analysis

    def lookup_purchase_order_tool(self, purchase_order_number: str | None) -> dict[str, Any] | None:
        key = purchase_order_number.strip() if isinstance(purchase_order_number, str) else ""
        if not key:
            return None
        try:
            records = json.loads(self.po_etl_fixture_path.read_text(encoding="utf-8"))["purchase_orders"]
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            return None
        return next((record for record in records if record.get("purchase_order_number") == key), None)

    def lookup_contract_tool(self, contract_no: str | None) -> dict[str, Any] | None:
        key = contract_no.strip() if isinstance(contract_no, str) else ""
        if not key:
            return None
        try:
            references = json.loads(self.reference_fixture_path.read_text(encoding="utf-8"))["references"]
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            return None
        record = references.get(key)
        return record if isinstance(record, dict) else None

    def check_duplicate_history_tool(
        self,
        extracted_data: dict[str, Any],
        inspection_id: str | None = None,
        locale: str = "en",
    ) -> list[ContextualAnomaly]:
        numbers = _document_numbers(extracted_data)
        if not numbers:
            return []
        try:
            stored = self.repository.list_inspections(50)
        except Exception:
            return []
        matches: dict[tuple[str, str], list[str]] = {}
        for record in stored:
            if record.get("inspection_id") == inspection_id:
                continue
            stored_numbers = _document_numbers(record.get("result", {}).get("extracted_data", {}))
            for name, value in numbers.items():
                if stored_numbers.get(name) != value:
                    continue
                matches.setdefault((name, value), []).append(str(record.get("inspection_id")))
        if not matches:
            return []
        matched_ids: list[str] = []
        for inspection_ids in matches.values():
            for stored_id in inspection_ids:
                if stored_id not in matched_ids:
                    matched_ids.append(stored_id)
        count = len(matched_ids)
        latest = matched_ids[0]
        if locale == "th":
            title = "พบเลขที่เอกสารซ้ำในประวัติการตรวจ"
            detail = "; ".join(
                f"{name} {value} ตรงกับผลการตรวจที่บันทึกไว้ {len(inspection_ids)} รายการ"
                for (name, value), inspection_ids in matches.items()
            )
            detail = f"{detail}; รายการล่าสุดคือ {latest}"
        else:
            title = "Duplicate document numbers in stored history"
            detail = "; ".join(
                f"{name} {value} matches {len(inspection_ids)} stored inspection(s)"
                for (name, value), inspection_ids in matches.items()
            )
            detail = f"{detail}; the latest is {latest}"
        return [
            ContextualAnomaly(
                code="duplicate_document_history",
                severity="WARNING",
                title=title,
                detail=detail,
                evidence=", ".join(f"{name}={value}" for name, value in matches),
            )
        ]

    def verify_line_math_tool(
        self,
        extracted_data: dict[str, Any],
        locale: str = "en",
    ) -> list[ContextualAnomaly]:
        findings: list[ContextualAnomaly] = []
        for role, document in _documents(extracted_data).items():
            items = document.get("items")
            if not isinstance(items, list):
                continue
            computed_lines: list[Decimal] = []
            for index, item in enumerate(items, start=1):
                if not isinstance(item, dict):
                    continue
                quantity = _decimal(item.get("quantity"))
                price = _decimal(item.get("unit_price"))
                if quantity is None or price is None:
                    continue
                discount = _decimal(item.get("discount_percent")) or Decimal("0")
                expected = (quantity * price * (Decimal("100") - discount) / Decimal("100")).quantize(Decimal("0.01"))
                computed_lines.append(expected)
                line_total = _decimal(item.get("line_total"))
                if line_total is not None and abs(line_total - expected) > Decimal("0.01"):
                    item_label = item.get("item_code") or item.get("name") or "unnamed item"
                    if locale == "th":
                        title = f"ยอดของรายการที่ {index} ไม่ตรงกับการคำนวณ"
                        detail = (
                            f"{role} รายการที่ {index} ({item_label}) คำนวณได้ {expected} "
                            f"แต่เอกสารแสดง {line_total}"
                        )
                    else:
                        title = f"Line {index} arithmetic does not match"
                        detail = (
                            f"{role} line {index} ({item_label}) "
                            f"computes to {expected} but the document shows {line_total}"
                        )
                    findings.append(
                        ContextualAnomaly(
                            code="line_math_discrepancy",
                            severity="WARNING",
                            title=title,
                            detail=detail,
                            evidence=f"{role}.items[{index - 1}]",
                        )
                    )
            if not computed_lines:
                continue
            subtotal = sum(computed_lines).quantize(Decimal("0.01"))
            expected_total = (subtotal * (Decimal("1") + VAT_RATE)).quantize(Decimal("0.01"))
            document_total = _decimal(document.get("total"))
            if document_total is None:
                continue
            if abs(document_total - expected_total) <= Decimal("0.05"):
                continue
            if abs(document_total - subtotal) <= Decimal("0.05"):
                continue
            findings.append(
                ContextualAnomaly(
                    code="line_math_discrepancy",
                    severity="WARNING",
                    title="ยอดรวมเอกสารไม่ตรงกับการคำนวณรายการ" if locale == "th" else "Document total does not match the line arithmetic",
                    detail=(
                        f"{role} คำนวณรายการได้ {subtotal} บวกภาษีมูลค่าเพิ่ม 7% เป็น {expected_total} "
                        f"แต่ยอดรวมในเอกสารคือ {document_total}"
                        if locale == "th"
                        else (
                            f"{role} lines compute to {subtotal} plus 7% VAT {expected_total}, but the document "
                            f"total is {document_total}"
                        )
                    ),
                    evidence=f"{role}.total",
                )
            )
        return findings

    def evaluate_policies(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        anomalies: list[ContextualAnomaly] | None = None,
        locale: str = "en",
    ) -> list[ChecklistItem]:
        if not profile.ai_policies:
            return []
        items, _ = self._policy_items(profile, extracted_data, anomalies or [], locale)
        return items

    def _policy_items(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        anomalies: list[ContextualAnomaly],
        locale: str = "en",
    ) -> tuple[list[ChecklistItem], str]:
        if self.provider_mode == "live" and not _provider_error(extracted_data):
            live_items = self._live_policy_items(profile, extracted_data, locale)
            if live_items is not None:
                return live_items, " (จากโมเดลเชื่อมต่อ)" if locale == "th" else " (live model)"
        items = [
            self._deterministic_policy_item(index, policy, extracted_data, anomalies, locale)
            for index, policy in enumerate(profile.ai_policies, start=1)
        ]
        if self.provider_mode != "live":
            note = ""
        else:
            note = " (ใช้กฎสำรอง)" if locale == "th" else " (deterministic fallback)"
        return items, note

    def _live_policy_items(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        locale: str = "en",
    ) -> list[ChecklistItem] | None:
        evaluate = getattr(self.reasoning_provider, "evaluate_policies", None)
        if not callable(evaluate):
            return None
        try:
            raw_decisions = evaluate(profile, extracted_data, locale)
        except TypeError:
            try:
                raw_decisions = evaluate(profile, extracted_data)
            except Exception:
                return None
        except Exception:
            return None
        if not isinstance(raw_decisions, list):
            return None
        items: list[ChecklistItem] = []
        for index, policy in enumerate(profile.ai_policies, start=1):
            decision = next(
                (
                    entry
                    for entry in raw_decisions
                    if isinstance(entry, dict) and entry.get("policy_index") == index
                ),
                None,
            )
            if decision is None:
                return None
            try:
                status = CheckStatus(str(decision.get("status")))
            except ValueError:
                return None
            reason = decision.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                return None
            items.append(
                ChecklistItem(
                    rule_name=f"ai_policy_{index}",
                    doc_1_value=policy,
                    reference_value=None,
                    status=status,
                    reason=reason.strip(),
                )
            )
        return items

    def _deterministic_policy_item(
        self,
        index: int,
        policy: str,
        extracted_data: dict[str, Any],
        anomalies: list[ContextualAnomaly],
        locale: str = "en",
    ) -> ChecklistItem:
        thai = locale == "th"
        text = policy.lower()
        fields = _flatten(extracted_data)
        total = self._document_total(extracted_data)
        limit_match = re.search(r"(\d[\d,]*(?:\.\d+)?)", text)
        limit = _decimal(limit_match.group(1)) if limit_match else None
        status = CheckStatus.PASS
        reason = (
            "ตรวจสอบนโยบายแล้ว ไม่พบการฝ่าฝืนที่ตัดสินได้จากข้อมูล"
            if thai
            else "Policy reviewed; no deterministic violation was found"
        )
        not_exceed = any(token in text for token in ("exceed", "not more than", "no more than", "<=", "ไม่เกิน"))
        at_least = any(token in text for token in ("at least", "not less than", ">=", "ไม่น้อยกว่า"))
        if any(token in text for token in WEEKEND_TOKENS):
            weekend_dates = self._weekend_dates(extracted_data)
            if weekend_dates is None:
                status = CheckStatus.WARNING
                reason = (
                    "นโยบายห้ามลงวันที่วันหยุด แต่ไม่พบวันที่ในเอกสาร"
                    if thai
                    else "Policy restricts weekend dates, but no document date was extracted"
                )
            elif weekend_dates:
                field_name, iso_value = weekend_dates[0]
                status = CheckStatus.FAIL
                reason = (
                    f"นโยบายห้ามลงวันที่วันเสาร์หรือวันอาทิตย์ และ {field_name} คือ {iso_value}"
                    if thai
                    else f"Policy forbids weekend dates, and {field_name} is {iso_value}"
                )
            else:
                reason = (
                    "ไม่มีวันที่ในเอกสารตรงกับวันเสาร์หรือวันอาทิตย์ตามนโยบาย"
                    if thai
                    else "No document date falls on a weekend, as the policy requires"
                )
        elif not_exceed and limit is not None:
            if total is None:
                status = CheckStatus.WARNING
                reason = (
                    f"นโยบายกำหนดยอดรวมไม่เกิน {limit} แต่ไม่พบยอดเงินในเอกสาร"
                    if thai
                    else f"Policy requires a total of at most {limit}, but no monetary total was extracted"
                )
            elif total > limit:
                status = CheckStatus.FAIL
                reason = (
                    f"ยอดรวมของเอกสาร {total} เกินวงเงิน {limit} ที่นโยบายกำหนด"
                    if thai
                    else f"Document total {total} exceeds the policy limit of {limit}"
                )
            else:
                reason = (
                    f"ยอดรวมของเอกสาร {total} ไม่เกินวงเงิน {limit} ตามนโยบาย"
                    if thai
                    else f"Document total {total} stays within the policy limit of {limit}"
                )
        elif at_least and limit is not None:
            if total is None:
                status = CheckStatus.WARNING
                reason = (
                    f"นโยบายกำหนดยอดรวมอย่างน้อย {limit} แต่ไม่พบยอดเงินในเอกสาร"
                    if thai
                    else f"Policy requires a total of at least {limit}, but no monetary total was extracted"
                )
            elif total < limit:
                status = CheckStatus.FAIL
                reason = (
                    f"ยอดรวมของเอกสาร {total} ต่ำกว่ายอดขั้นต่ำ {limit} ที่นโยบายกำหนด"
                    if thai
                    else f"Document total {total} is below the policy minimum of {limit}"
                )
            else:
                reason = (
                    f"ยอดรวมของเอกสาร {total} ถึงยอดขั้นต่ำ {limit} ตามนโยบาย"
                    if thai
                    else f"Document total {total} meets the policy minimum of {limit}"
                )
        elif "sign" in text or "ลงนาม" in text:
            signature_values = [fields.get(name) for name in SIGNATURE_FIELDS]
            known = [value for value in signature_values if value is not None]
            if not known:
                status = CheckStatus.WARNING
                reason = (
                    "นโยบายกำหนดให้มีลายเซ็น แต่ไม่พบข้อมูลลายเซ็นในเอกสาร"
                    if thai
                    else "Policy requires a signature, but no signature value was extracted"
                )
            elif not any(value is True for value in known):
                status = CheckStatus.FAIL
                reason = (
                    "นโยบายกำหนดให้มีลายเซ็น แต่ค่าลายเซ็นที่พบเป็นเท็จทั้งหมด"
                    if thai
                    else "Policy requires a signature, but every extracted signature value is false"
                )
            else:
                reason = (
                    "มีลายเซ็นครบตามที่นโยบายกำหนด"
                    if thai
                    else "A signature is present as the policy requires"
                )
        elif "tax invoice" in text or "ใบกำกับภาษี" in text:
            if fields.get("is_tax_invoice") is not True:
                status = CheckStatus.FAIL
                reason = (
                    "นโยบายกำหนดให้เป็นใบกำกับภาษี แต่เอกสารไม่ได้ระบุว่าเป็นใบกำกับภาษี"
                    if thai
                    else "Policy requires a tax invoice, but the document is not marked as one"
                )
            else:
                reason = (
                    "เอกสารมีหัวข้อใบกำกับภาษีตามที่นโยบายกำหนด"
                    if thai
                    else "The document carries the tax-invoice header as the policy requires"
                )
        elif "duplicate" in text or "ซ้ำ" in text:
            if any(item.code == "duplicate_document_history" for item in anomalies):
                status = CheckStatus.FAIL
                reason = (
                    "นโยบายห้ามเลขที่เอกสารซ้ำ และพบเลขที่ซ้ำในประวัติการตรวจ"
                    if thai
                    else "Policy forbids duplicate document numbers, and history contains one"
                )
            else:
                reason = (
                    "ไม่พบเลขที่เอกสารซ้ำในประวัติการตรวจ"
                    if thai
                    else "No duplicate document number was found in stored history"
                )
        elif any(token in text for token in ("required", "must be present", "not blank", "ต้องมี")):
            mentioned = [name for name in fields if name in text and not _present(fields[name])]
            if mentioned:
                status = CheckStatus.WARNING
                reason = (
                    f"นโยบายกำหนดค่าที่จำเป็น แต่ไม่พบ: {', '.join(sorted(mentioned))}"
                    if thai
                    else f"Policy requires values that are missing: {', '.join(sorted(mentioned))}"
                )
        return ChecklistItem(
            rule_name=f"ai_policy_{index}",
            doc_1_value=policy,
            reference_value=None,
            status=status,
            reason=reason,
        )

    def _document_total(self, extracted_data: dict[str, Any]) -> Decimal | None:
        documents = _documents(extracted_data)
        for role in ("invoice", "purchase_order", "billing_note", "document"):
            document = documents.get(role)
            if document is None:
                continue
            total = _decimal(document.get("total"))
            if total is not None:
                return total
        return _decimal(extracted_data.get("total"))

    def _priced_line_count(self, extracted_data: dict[str, Any]) -> int:
        count = 0
        for document in _documents(extracted_data).values():
            items = document.get("items")
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict) and _decimal(item.get("quantity")) is not None and _decimal(item.get("unit_price")) is not None:
                    count += 1
        return count

    def investigate_root_causes_tool(
        self,
        extracted_data: dict[str, Any],
        checklist: list[ChecklistItem],
        locale: str = "en",
    ) -> list[ContextualAnomaly]:
        documents = _documents(extracted_data)
        findings: list[ContextualAnomaly] = []
        pairs = (
            ("total_match", "invoice", "purchase_order"),
            ("billing_total_match", "billing_note", "invoice"),
        )
        for rule_name, first_role, second_role in pairs:
            item = next((candidate for candidate in checklist if candidate.rule_name == rule_name), None)
            if item is None or item.status != CheckStatus.FAIL:
                continue
            first_total = _decimal((documents.get(first_role) or {}).get("total"))
            second_total = _decimal((documents.get(second_role) or {}).get("total"))
            if first_total is None or second_total is None:
                continue
            delta = abs(first_total - second_total).quantize(Decimal("0.01"))
            if delta == 0:
                continue
            located = self._find_root_cause_charge(documents, delta)
            if located is None:
                continue
            evidence, source_text = located
            if locale == "th":
                title = "ยอดรวมที่ไม่ตรงมีสาเหตุจากค่าใช้จ่ายที่ระบุไว้"
                detail = (
                    f"ยอดรวม {first_role} {first_total} ต่างจาก {second_role} {second_total} "
                    f"เป็นจำนวน {delta}; {evidence} ระบุค่าใช้จ่ายที่ตรงกัน: {source_text}"
                )
                remediation = (
                    f"ตรวจสอบค่าใช้จ่าย {delta} ที่ระบุใน {evidence} แล้วเพิ่มเป็นรายการแยกใน "
                    f"{second_role} หรือขอให้ผู้ขายถอดออกก่อนอนุมัติ"
                )
                item.reason = f"{item.reason} (สาเหตุ: {delta} มาจาก {evidence})"
            else:
                title = "Total mismatch traced to a documented charge"
                detail = (
                    f"{first_role} total {first_total} differs from {second_role} total {second_total} "
                    f"by {delta}; {evidence} records a matching charge: {source_text}"
                )
                remediation = (
                    f"Confirm the {delta} charge noted in {evidence} and either add it to the "
                    f"{second_role} as a separate line or ask the vendor to remove it before approval"
                )
                item.reason = f"{item.reason} (root cause: {delta} traced to {evidence})"
            findings.append(
                ContextualAnomaly(
                    code="cross_doc_root_cause",
                    severity="WARNING",
                    title=title,
                    detail=detail,
                    evidence=evidence,
                    remediation=remediation,
                )
            )
        return findings

    def _failing_total_rule_count(self, checklist: list[ChecklistItem]) -> int:
        return sum(
            1
            for item in checklist
            if item.rule_name in {"total_match", "billing_total_match"} and item.status == CheckStatus.FAIL
        )

    def _find_root_cause_charge(
        self,
        documents: dict[str, dict[str, Any]],
        delta: Decimal,
    ) -> tuple[str, str] | None:
        candidates: list[tuple[str, str]] = []
        for role, document in documents.items():
            for field_name in CHARGE_FIELDS:
                value = document.get(field_name)
                if isinstance(value, str) and value.strip():
                    candidates.append((f"{role}.{field_name}", value.strip()))
            items = document.get("items")
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                for key in ("name", "description", "line_total", "unit_price", "remarks"):
                    value = item.get(key)
                    if isinstance(value, str) and value.strip():
                        candidates.append((f"{role}.items.{key}", value.strip()))
        for evidence, text in candidates:
            if self._text_matches_delta(text, delta):
                return evidence, text
        return None

    def _text_matches_delta(self, text: str, delta: Decimal) -> bool:
        for match in re.finditer(r"(\d[\d,]*(?:\.\d+)?)", text):
            amount = _decimal(match.group(1))
            if amount is not None and self._amount_matches_delta(amount, delta):
                return True
        return False

    def _amount_matches_delta(self, amount: Decimal, delta: Decimal) -> bool:
        pre_vat = (delta / (Decimal("1") + VAT_RATE)).quantize(Decimal("0.01"))
        return abs(amount - delta) <= Decimal("0.05") or abs(amount - pre_vat) <= Decimal("0.05")

    def _weekend_dates(self, extracted_data: dict[str, Any]) -> list[tuple[str, str]] | None:
        parsed: list[tuple[str, str]] = []
        for role, document in _documents(extracted_data).items():
            for field_name in DATE_FIELDS:
                value = document.get(field_name)
                candidate = _parse_date(value)
                if candidate is None:
                    continue
                if candidate.weekday() >= 5:
                    parsed.append((f"{role}.{field_name}", candidate.isoformat()))
        if parsed:
            return parsed
        return [] if any(
            _parse_date(document.get(field_name)) is not None
            for document in _documents(extracted_data).values()
            for field_name in DATE_FIELDS
        ) else None

    def _first_date(
        self,
        documents: dict[str, dict[str, Any]],
        role: str,
        fields: tuple[str, ...],
    ) -> date | None:
        document = documents.get(role)
        if document is None:
            return None
        for field_name in fields:
            candidate = _parse_date(document.get(field_name))
            if candidate is not None:
                return candidate
        return None

    def _any_date(
        self,
        documents: dict[str, dict[str, Any]],
        fields: tuple[str, ...],
    ) -> date | None:
        for document in documents.values():
            for field_name in fields:
                candidate = _parse_date(document.get(field_name))
                if candidate is not None:
                    return candidate
        return None

    def _risk_and_brief(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        checklist: list[ChecklistItem],
        anomalies: list[ContextualAnomaly],
        locale: str = "en",
    ) -> tuple[str, list[str]]:
        failed = [item for item in checklist if item.status == CheckStatus.FAIL]
        warnings = [item for item in checklist if item.status == CheckStatus.WARNING]
        high_anomalies = sorted(
            (item for item in anomalies if item.code in HIGH_RISK_ANOMALY_CODES),
            key=lambda item: HIGH_RISK_ANOMALY_ORDER.index(item.code),
        )
        if failed or high_anomalies:
            risk = "HIGH"
        elif warnings or any(item.severity == "WARNING" for item in anomalies):
            risk = "MEDIUM"
        else:
            risk = "LOW"
        label = _label(extracted_data)
        documents = len(_documents(extracted_data))
        if locale == "th":
            line_one = (
                f"ความเสี่ยง {risk}: การตรวจ {profile.mode.value} จำนวน {documents} เอกสารสำหรับ {label}; "
                f"ตรวจ {len(checklist)} รายการ ไม่ผ่าน {len(failed)} รายการ เตือน {len(warnings)} รายการ"
            )
        else:
            line_one = (
                f"Risk {risk}: {profile.mode.value} inspection of {documents} document(s) for {label}; "
                f"{len(checklist)} checks, {len(failed)} failed, {len(warnings)} in warning."
            )
        primary = high_anomalies[0] if high_anomalies else next(
            (item for item in anomalies if item.severity == "WARNING"),
            None,
        )
        if primary is not None:
            line_two = (
                f"ข้อค้นพบหลัก: {primary.title} - {primary.detail}"
                if locale == "th"
                else f"Primary finding: {primary.title} - {primary.detail}"
            )
        elif failed:
            line_two = (
                f"ข้อค้นพบหลัก: {localize_rule_name(failed[0].rule_name, locale)} - {failed[0].reason}"
                if locale == "th"
                else f"Primary finding: {failed[0].rule_name} - {failed[0].reason}"
            )
        elif warnings:
            line_two = (
                f"ข้อค้นพบหลัก: {localize_rule_name(warnings[0].rule_name, locale)} - {warnings[0].reason}"
                if locale == "th"
                else f"Primary finding: {warnings[0].rule_name} - {warnings[0].reason}"
            )
        elif locale == "th":
            line_two = "ข้อค้นพบหลัก: ไม่มี - ทุกรายการผ่านและไม่พบความผิดปกติ"
        else:
            line_two = "Primary finding: none - every check passed and no anomaly was detected."
        if locale == "th":
            if risk == "HIGH":
                line_three = (
                    "การดำเนินการก่อนยืนยัน: ตรวจสอบค่าที่ถูกระบุเทียบกับเอกสารต้นฉบับ "
                    "ขอให้ผู้ขายแก้ไข แล้วตรวจซ้ำก่อนให้เจ้าหน้าที่ยืนยัน"
                )
            elif risk == "MEDIUM":
                line_three = (
                    "การดำเนินการก่อนยืนยัน: อ่านคำเตือนข้างต้นและบันทึกคำตัดสินของเจ้าหน้าที่ในประวัติการตรวจ"
                )
            else:
                line_three = "การดำเนินการก่อนยืนยัน: เจ้าหน้าที่เป็นผู้ยืนยันรายการ ไม่ต้องแก้ไขเพิ่มเติม"
        elif risk == "HIGH":
            line_three = (
                "Approver action before confirm: verify the flagged values against the source documents, "
                "request the vendor correction, then recheck before a person confirms."
            )
        elif risk == "MEDIUM":
            line_three = (
                "Approver action before confirm: read the warning above and record the human decision "
                "in the audit trail."
            )
        else:
            line_three = "Approver action before confirm: a person confirms the record; no correction is required."
        return risk, [line_one, line_two, line_three]

    def _structural_anomalies(
        self,
        extracted_data: dict[str, Any],
        checklist: list[ChecklistItem],
        locale: str = "en",
    ) -> list[ContextualAnomaly]:
        thai = locale == "th"
        anomalies: list[ContextualAnomaly] = []
        documents = _documents(extracted_data)
        for role, document in documents.items():
            if document.get("is_tax_invoice") is False:
                anomalies.append(
                    ContextualAnomaly(
                        code="non_tax_invoice",
                        severity="WARNING",
                        title="เอกสารไม่ใช่ใบกำกับภาษี" if thai else "Document is not a tax invoice",
                        detail=(
                            f"{role} ถูกระบุว่าไม่ใช่เอกสารภาษี ต้องติดตามกับผู้ขาย"
                            if thai
                            else f"{role} is marked as a non-tax document; vendor follow-up is required"
                        ),
                        evidence=f"{role}.is_tax_invoice",
                    )
                )
            for field_name in SIGNATURE_FIELDS:
                if document.get(field_name) is False:
                    anomalies.append(
                        ContextualAnomaly(
                            code="unsigned_document",
                            severity="WARNING",
                            title="ไม่พบลายเซ็นที่จำเป็น" if thai else "Required signature is missing",
                            detail=(
                                f"{role} แสดง {field_name}=false"
                                if thai
                                else f"{role} shows {field_name}=false"
                            ),
                            evidence=f"{role}.{field_name}",
                        )
                    )
        po_date = self._first_date(documents, "purchase_order", ("purchase_order_date", "po_date", "approval_date", "date"))
        invoice_date = self._first_date(documents, "invoice", ("invoice_date", "date"))
        billing_date = self._first_date(documents, "billing_note", ("billing_date", "date"))
        delivery_date = self._any_date(documents, ("delivery_date",))
        if invoice_date is not None and po_date is not None and invoice_date < po_date:
            anomalies.append(
                ContextualAnomaly(
                    code="chronological_order_violation",
                    severity="WARNING",
                    title="ใบแจ้งหนี้ลงวันที่ก่อนใบสั่งซื้อ" if thai else "Invoice is dated before its purchase order",
                    detail=(
                        f"วันที่ใบแจ้งหนี้ {invoice_date.isoformat()} อยู่ก่อนวันที่ใบสั่งซื้อ "
                        f"{po_date.isoformat()}"
                        if thai
                        else (
                            f"Invoice date {invoice_date.isoformat()} precedes the purchase order date "
                            f"{po_date.isoformat()}"
                        )
                    ),
                    evidence="invoice.invoice_date",
                    remediation=(
                        "ขอให้ผู้ขายแก้ไขวันที่ในใบแจ้งหนี้หรือออกใบแจ้งหนี้ใหม่ที่ลงวันที่ไม่ก่อนใบสั่งซื้อ"
                        if thai
                        else "Ask the vendor to correct the invoice date or issue a new invoice dated on or after the purchase order"
                    ),
                )
            )
        if delivery_date is not None and po_date is not None and delivery_date < po_date:
            anomalies.append(
                ContextualAnomaly(
                    code="chronological_order_violation",
                    severity="WARNING",
                    title="การส่งมอบลงวันที่ก่อนใบสั่งซื้อ" if thai else "Delivery is dated before its purchase order",
                    detail=(
                        f"วันที่ส่งมอบ {delivery_date.isoformat()} อยู่ก่อนวันที่ใบสั่งซื้อ "
                        f"{po_date.isoformat()}"
                        if thai
                        else (
                            f"Delivery date {delivery_date.isoformat()} precedes the purchase order date "
                            f"{po_date.isoformat()}"
                        )
                    ),
                    evidence="delivery_date",
                    remediation=(
                        "ยืนยันวันที่ส่งมอบจริงกับคลังสินค้าก่อนอนุมัติ"
                        if thai
                        else "Confirm the real delivery date with the warehouse before approval"
                    ),
                )
            )
        if billing_date is not None and invoice_date is not None and billing_date < invoice_date:
            anomalies.append(
                ContextualAnomaly(
                    code="chronological_order_violation",
                    severity="WARNING",
                    title="ใบวางบิลลงวันที่ก่อนใบแจ้งหนี้" if thai else "Billing note is dated before its invoice",
                    detail=(
                        f"วันที่ใบวางบิล {billing_date.isoformat()} อยู่ก่อนวันที่ใบแจ้งหนี้ "
                        f"{invoice_date.isoformat()}"
                        if thai
                        else (
                            f"Billing date {billing_date.isoformat()} precedes the invoice date "
                            f"{invoice_date.isoformat()}"
                        )
                    ),
                    evidence="billing_note.billing_date",
                    remediation=(
                        "ขอให้ผู้ขายออกใบวางบิลใหม่ที่ลงวันที่ไม่ก่อนใบแจ้งหนี้"
                        if thai
                        else "Ask the vendor to reissue the billing note dated on or after the invoice"
                    ),
                )
            )
        failed = [item.rule_name for item in checklist if item.status == CheckStatus.FAIL]
        if failed:
            anomalies.append(
                ContextualAnomaly(
                    code="check_failed",
                    severity="INFO",
                    title="มีรายการตรวจที่ไม่ผ่าน" if thai else "One or more checklist items failed",
                    detail=(
                        f"รายการที่ไม่ผ่าน: {', '.join(failed)}"
                        if thai
                        else f"Failed checks: {', '.join(failed)}"
                    ),
                    evidence="checklist",
                )
            )
        return anomalies

    def _merge_live_anomalies(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        checklist: list[ChecklistItem],
        analysis: AgentAnalysis,
        locale: str = "en",
    ) -> str:
        if self.provider_mode != "live" or _provider_error(extracted_data):
            return ""
        unavailable = (
            " (สแกนความผิดปกติจากโมเดลไม่พร้อมใช้งาน ใช้ผลที่ตรวจได้แทน)"
            if locale == "th"
            else " (live anomaly scan unavailable; deterministic findings kept)"
        )
        unresolved = any(item.status != CheckStatus.PASS for item in checklist)
        if not (profile.ai_policies or unresolved or analysis.anomalies):
            return ""
        discover = getattr(self.reasoning_provider, "discover_anomalies", None)
        if not callable(discover):
            return ""
        try:
            raw = discover(profile, extracted_data, checklist, locale)
        except TypeError:
            try:
                raw = discover(profile, extracted_data, checklist)
            except Exception:
                return unavailable
        except Exception:
            return unavailable
        if not isinstance(raw, list):
            return ""
        added = 0
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            code = entry.get("code")
            title = entry.get("title")
            detail = entry.get("detail")
            if not isinstance(code, str) or not code.strip():
                continue
            if not isinstance(title, str) or not title.strip():
                continue
            if not isinstance(detail, str) or not detail.strip():
                continue
            severity = entry.get("severity")
            analysis.anomalies.append(
                ContextualAnomaly(
                    code=code.strip(),
                    severity="WARNING" if severity != "INFO" else "INFO",
                    title=title.strip(),
                    detail=detail.strip(),
                    evidence=entry.get("evidence") if isinstance(entry.get("evidence"), str) else None,
                )
            )
            added += 1
        return f" ({added} from the live model)" if added and locale != "th" else f" ({added} รายการจากโมเดลเชื่อมต่อ)" if added else ""

    def _unique_anomalies(self, anomalies: list[ContextualAnomaly]) -> list[ContextualAnomaly]:
        unique: list[ContextualAnomaly] = []
        seen: set[tuple[str, str, str]] = set()
        for anomaly in anomalies:
            key = (anomaly.code, anomaly.title, anomaly.detail)
            if key in seen:
                continue
            seen.add(key)
            unique.append(anomaly)
        return unique

    def _synthesize(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        checklist: list[ChecklistItem],
        analysis: AgentAnalysis,
        locale: str = "en",
    ) -> str:
        thai = locale == "th"
        unresolved = [item for item in checklist if item.status != CheckStatus.PASS]
        warnings = [item for item in analysis.anomalies if item.severity == "WARNING"]
        label = _label(extracted_data)
        analysis.risk_level, analysis.executive_brief_lines = self._risk_and_brief(
            profile, extracted_data, checklist, analysis.anomalies, locale
        )
        if not unresolved and not warnings:
            analysis.executive_summary = (
                f"ทุกรายการตรวจ {len(checklist)} รายการผ่านสำหรับ {label}"
                if thai
                else f"All {len(checklist)} checks passed for {label}."
            )
            analysis.recommended_action = (
                "ไม่ต้องดำเนินการเพิ่มเติม เจ้าหน้าที่สามารถยืนยันรายการได้"
                if thai
                else "No action is required; a person can confirm the record."
            )
            analysis.draft_vendor_memo = None
            return ""
        if thai:
            issues = [f"{localize_rule_name(item.rule_name, locale)}: {item.reason}" for item in unresolved]
            issues.extend(f"{item.title}: {item.detail}" for item in warnings)
            analysis.executive_summary = (
                f"ตรวจสอบ {label} ด้วยรายการตรวจ {len(checklist)} รายการ; "
                f"มี {len(unresolved)} รายการที่ต้องตรวจเพิ่ม และพบความผิดปกติเชิงบริบท "
                f"{len(warnings)} รายการ"
            )
            analysis.recommended_action = (
                "แก้ไขหรือบันทึกเหตุผลของรายการที่ถูกระบุ แล้วตรวจซ้ำก่อนให้เจ้าหน้าที่ ยืนยันรายการ"
            )
            memo = [
                f"หัวเรื่อง: ขอให้ตรวจสอบรายการ {label}",
                "",
                "เรียนผู้ขาย",
                "",
                "กรุณาตรวจสอบข้อค้นพบต่อไปนี้เทียบกับบันทึกของท่านและยืนยันค่าที่ถูกต้อง:",
            ]
            memo.extend(f"{index}. {issue}" for index, issue in enumerate(issues, start=1))
            memo.append("")
            memo.append("หนังสือฉบับนี้จัดทำโดยระบบตรวจเอกสาร และต้องให้เจ้าหน้าที่ตรวจสอบก่อนส่ง")
            analysis.draft_vendor_memo = "\n".join(memo)
        else:
            issues = [f"{item.rule_name}: {item.reason}" for item in unresolved]
            issues.extend(f"{item.title}: {item.detail}" for item in warnings)
            analysis.executive_summary = (
                f"{label} was inspected with {len(checklist)} checks; {len(unresolved)} need review and "
                f"{len(warnings)} contextual anomalies were found."
            )
            analysis.recommended_action = (
                "Correct or document the flagged items, then recheck the inspection before a person confirms it."
            )
            memo = [
                f"Subject: Review requested for {label}",
                "",
                "Please review the following findings against your records and confirm the correct values:",
            ]
            memo.extend(f"{index}. {issue}" for index, issue in enumerate(issues, start=1))
            memo.append("")
            memo.append("This draft was prepared by the inspection agent and must be reviewed by a person before it is sent.")
            analysis.draft_vendor_memo = "\n".join(memo)
        if self.provider_mode != "live" or _provider_error(extracted_data):
            return ""
        synthesize = getattr(self.reasoning_provider, "synthesize_memo", None)
        if not callable(synthesize):
            return ""
        try:
            live = synthesize(
                profile,
                extracted_data,
                checklist,
                [item.model_dump(mode="json") for item in analysis.anomalies],
                locale,
            )
        except TypeError:
            try:
                live = synthesize(
                    profile,
                    extracted_data,
                    checklist,
                    [item.model_dump(mode="json") for item in analysis.anomalies],
                )
            except Exception:
                return " (ใช้ร่างหนังสือสำรอง)" if thai else " (live memo unavailable; deterministic memo kept)"
        except Exception:
            return " (ใช้ร่างหนังสือสำรอง)" if thai else " (live memo unavailable; deterministic memo kept)"
        if not isinstance(live, dict):
            return ""
        for field_name in ("executive_summary", "recommended_action", "draft_vendor_memo"):
            value = live.get(field_name)
            if isinstance(value, str) and value.strip():
                setattr(analysis, field_name, value.strip())
        return " (จากโมเดลเชื่อมต่อ)" if thai else " (live model)"


def build_agent_engine(
    repository: SQLiteRepository,
    reasoning_provider: Any | None,
    provider_mode: str,
) -> InspectionAgentEngine:
    return InspectionAgentEngine(
        repository=repository,
        reasoning_provider=reasoning_provider,
        provider_mode=provider_mode,
    )
