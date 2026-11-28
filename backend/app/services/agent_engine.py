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


@dataclass
class AgentAnalysis:
    steps: list[AgentStep] = field(default_factory=list)
    anomalies: list[ContextualAnomaly] = field(default_factory=list)
    policy_items: list[ChecklistItem] = field(default_factory=list)
    executive_summary: str | None = None
    recommended_action: str | None = None
    draft_vendor_memo: str | None = None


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
    ) -> AgentAnalysis:
        analysis = AgentAnalysis()
        steps = analysis.steps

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
            f"Classified a {mode} inspection and planned document, history, and arithmetic checks",
            output_summary=f"{len(_documents(extracted_data))} document role(s), {len(checklist)} baseline checks",
        )

        numbers = _document_numbers(extracted_data)
        if mode == "IMAGE_VS_IMAGE":
            po_number = numbers.get("purchase_order_number")
            record = self.lookup_purchase_order_tool(po_number)
            add(
                "tool_call",
                "Looked up the purchase order in the Mock PO ETL data",
                tool_name="lookup_purchase_order_tool",
                input_summary=po_number or "missing purchase order number",
                output_summary="record found" if record else "no ETL record found",
            )
        if mode == "IMAGE_VS_API":
            contract_no = numbers.get("contract_no")
            record = self.lookup_contract_tool(contract_no)
            add(
                "tool_call",
                "Looked up the contract in the mock reference data",
                tool_name="lookup_contract_tool",
                input_summary=contract_no or "missing contract number",
                output_summary="reference found" if record else "no reference record found",
            )

        duplicates = self.check_duplicate_history_tool(extracted_data, inspection_id)
        add(
            "tool_call",
            "Scanned stored inspections for duplicate document numbers",
            tool_name="check_duplicate_history_tool",
            input_summary=", ".join(f"{name}={value}" for name, value in numbers.items()) or "no document numbers",
            output_summary=f"{len(duplicates)} duplicate finding(s)",
        )
        analysis.anomalies.extend(duplicates)

        math_findings = self.verify_line_math_tool(extracted_data)
        add(
            "tool_call",
            "Recomputed every priced line and the 7% VAT total",
            tool_name="verify_line_math_tool",
            input_summary=f"{self._priced_line_count(extracted_data)} priced line(s)",
            output_summary=f"{len(math_findings)} arithmetic finding(s)",
        )
        analysis.anomalies.extend(math_findings)

        structural = self._structural_anomalies(extracted_data, checklist)
        analysis.anomalies.extend(structural)
        live_note = self._merge_live_anomalies(profile, extracted_data, checklist, analysis)
        analysis.anomalies = self._unique_anomalies(analysis.anomalies)
        add(
            "anomaly_scan",
            "Scanned for contextual anomalies beyond the fixed checklist",
            output_summary=f"{len(analysis.anomalies)} anomaly finding(s){live_note}",
        )

        if profile.ai_policies:
            analysis.policy_items, policy_note = self._policy_items(profile, extracted_data, analysis.anomalies)
            add(
                "policy_check",
                "Evaluated the profile's natural-language AI policies",
                input_summary=f"{len(profile.ai_policies)} policy statement(s)",
                output_summary=f"{len(analysis.policy_items)} policy check(s){policy_note}",
            )

        combined = checklist + analysis.policy_items
        memo_note = self._synthesize(profile, extracted_data, combined, analysis)
        add(
            "synthesize",
            "Synthesized the executive summary and vendor memo",
            output_summary=f"memo {'written' if analysis.draft_vendor_memo else 'not needed'}{memo_note}",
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
    ) -> list[ContextualAnomaly]:
        numbers = _document_numbers(extracted_data)
        if not numbers:
            return []
        try:
            stored = self.repository.list_inspections(50)
        except Exception:
            return []
        findings: list[ContextualAnomaly] = []
        for record in stored:
            if record.get("inspection_id") == inspection_id:
                continue
            stored_numbers = _document_numbers(record.get("result", {}).get("extracted_data", {}))
            for name, value in numbers.items():
                if stored_numbers.get(name) != value:
                    continue
                findings.append(
                    ContextualAnomaly(
                        code="duplicate_document_history",
                        severity="WARNING",
                        title="Duplicate document number in stored history",
                        detail=f"{name} {value} also appears on inspection {record.get('inspection_id')}",
                        evidence=f"{name}={value}",
                    )
                )
        return findings

    def verify_line_math_tool(self, extracted_data: dict[str, Any]) -> list[ContextualAnomaly]:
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
                    findings.append(
                        ContextualAnomaly(
                            code="line_math_discrepancy",
                            severity="WARNING",
                            title=f"Line {index} arithmetic does not match",
                            detail=(
                                f"{role} line {index} ({item.get('item_code') or item.get('name') or 'unnamed item'}) "
                                f"computes to {expected} but the document shows {line_total}"
                            ),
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
                    title="Document total does not match the line arithmetic",
                    detail=(
                        f"{role} lines compute to {subtotal} plus 7% VAT {expected_total}, but the document "
                        f"total is {document_total}"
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
    ) -> list[ChecklistItem]:
        if not profile.ai_policies:
            return []
        items, _ = self._policy_items(profile, extracted_data, anomalies or [])
        return items

    def _policy_items(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        anomalies: list[ContextualAnomaly],
    ) -> tuple[list[ChecklistItem], str]:
        if self.provider_mode == "live" and not _provider_error(extracted_data):
            live_items = self._live_policy_items(profile, extracted_data)
            if live_items is not None:
                return live_items, " (live model)"
        items = [
            self._deterministic_policy_item(index, policy, extracted_data, anomalies)
            for index, policy in enumerate(profile.ai_policies, start=1)
        ]
        note = "" if self.provider_mode != "live" else " (deterministic fallback)"
        return items, note

    def _live_policy_items(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
    ) -> list[ChecklistItem] | None:
        evaluate = getattr(self.reasoning_provider, "evaluate_policies", None)
        if not callable(evaluate):
            return None
        try:
            raw_decisions = evaluate(profile, extracted_data)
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
    ) -> ChecklistItem:
        text = policy.lower()
        fields = _flatten(extracted_data)
        total = self._document_total(extracted_data)
        limit_match = re.search(r"(\d[\d,]*(?:\.\d+)?)", text)
        limit = _decimal(limit_match.group(1)) if limit_match else None
        status = CheckStatus.PASS
        reason = "Policy reviewed; no deterministic violation was found"
        not_exceed = any(token in text for token in ("exceed", "not more than", "no more than", "<=", "ไม่เกิน"))
        at_least = any(token in text for token in ("at least", "not less than", ">=", "ไม่น้อยกว่า"))
        if not_exceed and limit is not None:
            if total is None:
                status = CheckStatus.WARNING
                reason = f"Policy requires a total of at most {limit}, but no monetary total was extracted"
            elif total > limit:
                status = CheckStatus.FAIL
                reason = f"Document total {total} exceeds the policy limit of {limit}"
            else:
                reason = f"Document total {total} stays within the policy limit of {limit}"
        elif at_least and limit is not None:
            if total is None:
                status = CheckStatus.WARNING
                reason = f"Policy requires a total of at least {limit}, but no monetary total was extracted"
            elif total < limit:
                status = CheckStatus.FAIL
                reason = f"Document total {total} is below the policy minimum of {limit}"
            else:
                reason = f"Document total {total} meets the policy minimum of {limit}"
        elif "sign" in text or "ลงนาม" in text:
            signature_values = [fields.get(name) for name in SIGNATURE_FIELDS]
            known = [value for value in signature_values if value is not None]
            if not known:
                status = CheckStatus.WARNING
                reason = "Policy requires a signature, but no signature value was extracted"
            elif not any(value is True for value in known):
                status = CheckStatus.FAIL
                reason = "Policy requires a signature, but every extracted signature value is false"
            else:
                reason = "A signature is present as the policy requires"
        elif "tax invoice" in text or "ใบกำกับภาษี" in text:
            if fields.get("is_tax_invoice") is not True:
                status = CheckStatus.FAIL
                reason = "Policy requires a tax invoice, but the document is not marked as one"
            else:
                reason = "The document carries the tax-invoice header as the policy requires"
        elif "duplicate" in text:
            if any(item.code == "duplicate_document_history" for item in anomalies):
                status = CheckStatus.FAIL
                reason = "Policy forbids duplicate document numbers, and history contains one"
            else:
                reason = "No duplicate document number was found in stored history"
        elif any(token in text for token in ("required", "must be present", "not blank", "ต้องมี")):
            mentioned = [name for name in fields if name in text and not _present(fields[name])]
            if mentioned:
                status = CheckStatus.WARNING
                reason = f"Policy requires values that are missing: {', '.join(sorted(mentioned))}"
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

    def _structural_anomalies(
        self,
        extracted_data: dict[str, Any],
        checklist: list[ChecklistItem],
    ) -> list[ContextualAnomaly]:
        anomalies: list[ContextualAnomaly] = []
        documents = _documents(extracted_data)
        for role, document in documents.items():
            if document.get("is_tax_invoice") is False:
                anomalies.append(
                    ContextualAnomaly(
                        code="non_tax_invoice",
                        severity="WARNING",
                        title="Document is not a tax invoice",
                        detail=f"{role} is marked as a non-tax document; vendor follow-up is required",
                        evidence=f"{role}.is_tax_invoice",
                    )
                )
            for field_name in SIGNATURE_FIELDS:
                if document.get(field_name) is False:
                    anomalies.append(
                        ContextualAnomaly(
                            code="unsigned_document",
                            severity="WARNING",
                            title="Required signature is missing",
                            detail=f"{role} shows {field_name}=false",
                            evidence=f"{role}.{field_name}",
                        )
                    )
        invoice_date = None
        po_date = None
        for role, document in documents.items():
            if role == "invoice":
                invoice_date = _parse_date(document.get("invoice_date") or document.get("date"))
            if role in {"purchase_order", "billing_note"}:
                candidate = _parse_date(document.get("purchase_order_date") or document.get("po_date") or document.get("date"))
                if candidate is not None:
                    po_date = candidate
        if invoice_date is not None and po_date is not None and invoice_date < po_date:
            anomalies.append(
                ContextualAnomaly(
                    code="invoice_before_po_date",
                    severity="WARNING",
                    title="Invoice is dated before its purchase order",
                    detail=f"Invoice date {invoice_date.isoformat()} precedes the purchase order date {po_date.isoformat()}",
                    evidence="invoice.date",
                )
            )
        failed = [item.rule_name for item in checklist if item.status == CheckStatus.FAIL]
        if failed:
            anomalies.append(
                ContextualAnomaly(
                    code="check_failed",
                    severity="INFO",
                    title="One or more checklist items failed",
                    detail=f"Failed checks: {', '.join(failed)}",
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
    ) -> str:
        if self.provider_mode != "live" or _provider_error(extracted_data):
            return ""
        unresolved = any(item.status != CheckStatus.PASS for item in checklist)
        if not (profile.ai_policies or unresolved or analysis.anomalies):
            return ""
        discover = getattr(self.reasoning_provider, "discover_anomalies", None)
        if not callable(discover):
            return ""
        try:
            raw = discover(profile, extracted_data, checklist)
        except Exception:
            return " (live anomaly scan unavailable; deterministic findings kept)"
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
        return f" ({added} from the live model)" if added else ""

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
    ) -> str:
        unresolved = [item for item in checklist if item.status != CheckStatus.PASS]
        warnings = [item for item in analysis.anomalies if item.severity == "WARNING"]
        label = _label(extracted_data)
        if not unresolved and not warnings:
            analysis.executive_summary = f"All {len(checklist)} checks passed for {label}."
            analysis.recommended_action = "No action is required; a person can confirm the record."
            analysis.draft_vendor_memo = None
            return ""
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
            )
        except Exception:
            return " (live memo unavailable; deterministic memo kept)"
        if not isinstance(live, dict):
            return ""
        for field_name in ("executive_summary", "recommended_action", "draft_vendor_memo"):
            value = live.get(field_name)
            if isinstance(value, str) and value.strip():
                setattr(analysis, field_name, value.strip())
        return " (live model)"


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
