import copy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import time
from typing import Any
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
from backend.app.repositories import SQLiteRepository
from backend.app.services.agent_engine import InspectionAgentEngine, localize_checklist
from backend.app.services.document_media import normalize_document_bytes


class ImageVsImageService:
    def __init__(
        self,
        repository: SQLiteRepository,
        profile_registry: ProfileRegistry,
        fixture_path: str | Path | None = None,
        ocr_provider: OCRProvider | None = None,
        provider_mode: str = "mock",
        reasoning_provider: Any | None = None,
        po_etl_fixture_path: str | Path | None = None,
        agent_engine: InspectionAgentEngine | None = None,
    ):
        self.repository = repository
        self.profile_registry = profile_registry
        self.fixture_path = Path(fixture_path) if fixture_path is not None else Path(__file__).resolve().parents[2] / "data" / "fixtures" / "image_vs_image.json"
        self.po_etl_fixture_path = (
            Path(po_etl_fixture_path)
            if po_etl_fixture_path is not None
            else Path(__file__).resolve().parents[2] / "data" / "fixtures" / "mock_po_etl.json"
        )
        self.ocr_provider = ocr_provider or MockOCRProvider(self.fixture_path)
        self.provider_mode = provider_mode
        self.reasoning_provider = reasoning_provider
        self.agent_engine = agent_engine or InspectionAgentEngine(
            repository=repository,
            po_etl_fixture_path=self.po_etl_fixture_path,
            reasoning_provider=reasoning_provider,
            provider_mode=provider_mode,
        )

    def inspect(
        self,
        invoice_image: bytes,
        purchase_order_image: bytes | None = None,
        fixture_id: str = "matching",
        billing_note_image: bytes | None = None,
        purchase_order_number: str | None = None,
        locale: str = "en",
    ) -> dict[str, object]:
        started = time.perf_counter()
        invoice_image = normalize_document_bytes(invoice_image, "invoice image")
        if purchase_order_image is not None:
            purchase_order_image = normalize_document_bytes(purchase_order_image, "purchase order image")
        if billing_note_image is not None:
            billing_note_image = normalize_document_bytes(billing_note_image, "billing note image")
        profile = self.profile_registry.load("IMAGE_VS_IMAGE")
        invoice_result = self.ocr_provider.extract(invoice_image, profile, f"{fixture_id}_invoice")
        reference: dict[str, str] | None = None
        purchase_order_evidence: dict[str, object] = {}
        if purchase_order_image is None:
            if not self._mock_po_etl_configured(profile):
                raise ValueError("purchase_order_image_base64 is required when Mock PO ETL lookup_api is not configured")
            purchase_order_data, reference = self._lookup_purchase_order(
                invoice_result.extracted_data, purchase_order_number
            )
        else:
            purchase_order_result = self.ocr_provider.extract(purchase_order_image, profile, f"{fixture_id}_purchase_order")
            purchase_order_data = purchase_order_result.extracted_data
            purchase_order_evidence = purchase_order_result.field_evidence
        extracted_data: dict[str, object] = {
            "invoice": invoice_result.extracted_data,
            "purchase_order": purchase_order_data,
        }
        field_evidence = {**invoice_result.field_evidence, **purchase_order_evidence}
        if billing_note_image is not None:
            billing_note_result = self.ocr_provider.extract(billing_note_image, profile, f"{fixture_id}_billing_note")
            extracted_data = {"billing_note": billing_note_result.extracted_data, **extracted_data}
            field_evidence = {**billing_note_result.field_evidence, **field_evidence}
        checklist = self.evaluate_extracted(extracted_data, profile)
        failed_documents = [
            name
            for name, document in extracted_data.items()
            if isinstance(document, dict) and document.get("_provider_error")
        ]
        if failed_documents:
            reason = "; ".join(
                f"{name}: {extracted_data[name].get('_provider_error')}" for name in failed_documents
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
        overall_status = OverallStatus.READY_TO_APPROVE if checklist and all(item.status == CheckStatus.PASS for item in checklist) else OverallStatus.NEEDS_REVIEW
        checklist = localize_checklist(checklist, locale)
        elapsed = round(time.perf_counter() - started, 4)
        live = self.provider_mode == "live"
        processing_node = "live-ocr+deterministic-checks" if live else "mock-ocr+deterministic-checks"
        if reference is not None:
            processing_node = f"{processing_node}+mock-po-etl"
        adjudicate = getattr(self.reasoning_provider, "adjudicate_billing", None)
        if (
            live
            and not failed_documents
            and callable(adjudicate)
            and (
                any(item.status == CheckStatus.FAIL for item in checklist)
                or any(
                    isinstance(document, dict) and bool(document.get("uncertain_fields"))
                    for document in extracted_data.values()
                )
            )
        ):
            checklist, adjudicated = adjudicate(profile, extracted_data, checklist)
            overall_status = OverallStatus.READY_TO_APPROVE if checklist and all(item.status == CheckStatus.PASS for item in checklist) else OverallStatus.NEEDS_REVIEW
            if adjudicated:
                processing_node = "live-ocr+live-reasoning"
        analysis = self.agent_engine.analyze(profile, extracted_data, checklist, locale=locale)
        checklist = checklist + analysis.policy_items
        overall_status = OverallStatus.READY_TO_APPROVE if checklist and all(item.status == CheckStatus.PASS for item in checklist) else OverallStatus.NEEDS_REVIEW
        result = InspectionResult(
            profile_id=profile.profile_id,
            mode=InspectionMode.IMAGE_VS_IMAGE,
            overall_status=overall_status,
            extracted_data=extracted_data,
            checklist=checklist,
            processing_node=processing_node,
            latency_sec=elapsed,
            field_evidence=field_evidence,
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
        return_payload: dict[str, object] = {
            **serialized,
            "inspection_id": inspection_id,
            "processing_source": "live-ocr" if live else "mock-ocr",
        }
        if reference is not None:
            return_payload["reference_source"] = reference["source"]
            return_payload["reference_status"] = reference["status"]
        return return_payload

    def resolve_po_from_etl(self, po_number: str) -> dict[str, Any] | None:
        key = po_number.strip() if isinstance(po_number, str) else ""
        if not key:
            return None
        records = json.loads(self.po_etl_fixture_path.read_text(encoding="utf-8"))["purchase_orders"]
        record = next((candidate for candidate in records if candidate.get("purchase_order_number") == key), None)
        return copy.deepcopy(record) if record is not None else None

    def _mock_po_etl_configured(self, profile: ProfileDefinition) -> bool:
        return any("/api/mock-etl/purchase-orders" in entry for entry in profile.lookup_api)

    def _lookup_purchase_order(
        self, invoice_data: dict[str, object], purchase_order_number: str | None
    ) -> tuple[dict[str, Any], dict[str, str]]:
        raw_key = purchase_order_number if purchase_order_number is not None else invoice_data.get("purchase_order_number")
        po_key = raw_key.strip() if isinstance(raw_key, str) else ""
        resolved = self.resolve_po_from_etl(po_key) if po_key else None
        if resolved is not None:
            resolved["reference_source"] = "mock_po_etl"
            resolved["reference_status"] = "available"
            return resolved, {"source": "mock_po_etl", "status": "available"}
        status = "missing_po_number" if not po_key else "not_found"
        return (
            {
                "purchase_order_number": po_key,
                "items": [],
                "total": None,
                "approver_signed": None,
                "_po_lookup_status": status,
            },
            {"source": "mock_po_etl", "status": status},
        )

    def evaluate_extracted(self, extracted_data: dict[str, object], profile: ProfileDefinition | None = None) -> list[ChecklistItem]:
        active_profile = profile or self.profile_registry.load("IMAGE_VS_IMAGE")
        invoice = self._document(extracted_data.get("invoice")) or {}
        purchase_order = self._document(extracted_data.get("purchase_order")) or {}
        billing_note = self._document(extracted_data.get("billing_note"))
        aliases = active_profile.item_aliases
        if billing_note is not None:
            checklist = [
                self._compare("billing_invoice_number_match", "billing note invoice number", billing_note.get("invoice_number"), invoice.get("invoice_number")),
                self._compare("billing_total_match", "billing note total", billing_note.get("total"), invoice.get("total")),
                self._compare("purchase_order_number_match", "purchase order number", invoice.get("purchase_order_number"), purchase_order.get("purchase_order_number")),
                self._compare_items(invoice.get("items"), purchase_order.get("items"), aliases),
                self._compare_quantities(invoice.get("items"), purchase_order.get("items"), aliases),
                self._compare_totals(invoice.get("total"), purchase_order.get("total")),
                self._flag(
                    "tax_invoice_header_check",
                    invoice.get("is_tax_invoice") is True,
                    invoice.get("is_tax_invoice"),
                    "Invoice carries the tax-invoice header",
                    "The invoice header does not show a tax invoice; human review is required",
                ),
                self._flag(
                    "po_approver_signature_check",
                    purchase_order.get("approver_signed") is True,
                    purchase_order.get("approver_signed"),
                    "Purchase order shows an approver signature",
                    "The purchase order has no approver signature; human review is required",
                ),
                self._flag(
                    "billing_note_signature_check",
                    billing_note.get("signed") is True,
                    billing_note.get("signed"),
                    "Billing note shows a signature",
                    "The billing note has no signature; human review is required",
                ),
                self._flag(
                    "invoice_signature_check",
                    invoice.get("signed") is True,
                    invoice.get("signed"),
                    "Invoice shows a signature",
                    "The invoice has no signature; human review is required",
                ),
            ]
        else:
            checklist = [
                self._compare("purchase_order_number_match", "purchase_order_number", invoice.get("purchase_order_number"), purchase_order.get("purchase_order_number")),
                self._compare_items(invoice.get("items"), purchase_order.get("items"), aliases),
                self._compare_quantities(invoice.get("items"), purchase_order.get("items"), aliases),
                self._compare_totals(invoice.get("total"), purchase_order.get("total")),
            ]
        if purchase_order.get("_po_lookup_status") in {"missing_po_number", "not_found"}:
            po_blocked = purchase_order.get("_po_lookup_status") == "not_found"
            lookup_reason = (
                f"Purchase order {purchase_order.get('purchase_order_number') or ''} was not found by the Mock PO ETL lookup; human review is required"
                if po_blocked
                else "Purchase order number is missing from the invoice and the request; the Mock PO ETL lookup was not attempted and human review is required"
            )
            checklist.insert(
                0,
                ChecklistItem(
                    rule_name="purchase_order_lookup",
                    doc_1_value=purchase_order.get("purchase_order_number") or None,
                    reference_value="mock_po_etl",
                    status=CheckStatus.WARNING,
                    reason=lookup_reason,
                ),
            )
        return [item for item in checklist if is_rule_enabled(active_profile, item.rule_name)]

    def _document(self, value: object) -> dict | None:
        return value if isinstance(value, dict) else None

    def _flag(self, rule_name: str, passed: bool, value, present_reason: str, warning_reason: str) -> ChecklistItem:
        return ChecklistItem(
            rule_name=rule_name,
            doc_1_value=value,
            reference_value=True,
            status=CheckStatus.PASS if passed else CheckStatus.WARNING,
            reason=present_reason if passed else warning_reason,
        )

    def _compare(self, rule_name: str, label: str, first, second) -> ChecklistItem:
        if first is None or second is None or first == "" or second == "":
            return ChecklistItem(rule_name=rule_name, doc_1_value=first, reference_value=second, status=CheckStatus.WARNING, reason=f"{label.replace('_', ' ')} is missing from one or both documents")
        if first == second:
            return ChecklistItem(rule_name=rule_name, doc_1_value=first, reference_value=second, status=CheckStatus.PASS, reason=f"{label.replace('_', ' ')} matches")
        return ChecklistItem(rule_name=rule_name, doc_1_value=first, reference_value=second, status=CheckStatus.FAIL, reason=f"{label.replace('_', ' ')} does not match")

    def _compare_items(self, invoice_items, purchase_items, aliases=None) -> ChecklistItem:
        pairs, issue = self._match_rows(invoice_items, purchase_items, aliases)
        if issue is not None:
            status, reason = issue
            return ChecklistItem(rule_name="item_identity_match", doc_1_value=self._identifiers(invoice_items), reference_value=self._identifiers(purchase_items), status=status, reason=reason)
        price_issue = self._price_issue(pairs)
        if price_issue is not None:
            return ChecklistItem(rule_name="item_identity_match", doc_1_value=self._identifiers(invoice_items), reference_value=self._identifiers(purchase_items), status=CheckStatus.FAIL, reason=price_issue)
        return ChecklistItem(rule_name="item_identity_match", doc_1_value=self._identifiers(invoice_items), reference_value=self._identifiers(purchase_items), status=CheckStatus.PASS, reason=f"All {len(pairs)} item rows match")

    def _compare_quantities(self, invoice_items, purchase_items, aliases=None) -> ChecklistItem:
        pairs, issue = self._match_rows(invoice_items, purchase_items, aliases)
        if issue is not None and issue[0] == CheckStatus.WARNING:
            return ChecklistItem(rule_name="quantity_match", doc_1_value=self._identifiers(invoice_items), reference_value=self._identifiers(purchase_items), status=CheckStatus.WARNING, reason=issue[1])
        if not pairs:
            return ChecklistItem(rule_name="quantity_match", doc_1_value=[], reference_value=[], status=CheckStatus.WARNING, reason="No item rows could be matched between the documents; human review is required")
        invoice_quantities = {self._identifier(invoice_item): invoice_item.get("quantity") for invoice_item, _ in pairs}
        purchase_quantities = {self._identifier(invoice_item): purchase_item.get("quantity") for invoice_item, purchase_item in pairs}
        mismatches = []
        missing = []
        for invoice_item, purchase_item in pairs:
            label = self._identifier(invoice_item)
            first = invoice_item.get("quantity")
            second = purchase_item.get("quantity")
            if first is None or first == "" or second is None or second == "":
                missing.append(label)
                continue
            if not self._values_match(first, second):
                mismatches.append(f"{label} (invoice {first}, purchase order {second})")
        if mismatches:
            return ChecklistItem(rule_name="quantity_match", doc_1_value=invoice_quantities, reference_value=purchase_quantities, status=CheckStatus.FAIL, reason=f"Quantity does not match for item {', '.join(mismatches)}")
        if missing:
            return ChecklistItem(rule_name="quantity_match", doc_1_value=invoice_quantities, reference_value=purchase_quantities, status=CheckStatus.WARNING, reason=f"Quantity is missing for item {', '.join(missing)}; human review is required")
        return ChecklistItem(rule_name="quantity_match", doc_1_value=invoice_quantities, reference_value=purchase_quantities, status=CheckStatus.PASS, reason=f"Quantities match for {len(pairs)} matched item rows")

    def _match_rows(self, invoice_items, purchase_items, aliases=None) -> tuple[list[tuple[dict, dict]], tuple[CheckStatus, str] | None]:
        if not invoice_items or not purchase_items:
            return [], (CheckStatus.WARNING, "Item rows are missing from one or both documents")
        for items in (invoice_items, purchase_items):
            duplicate = self._duplicate_code(items)
            if duplicate is not None:
                return [], (CheckStatus.WARNING, f"Duplicate item code {duplicate} prevents a reliable match; human review is required")
        pairs: list[tuple[dict, dict]] = []
        pending_purchase = list(purchase_items)
        pending_invoice: list[dict] = []
        for invoice_item in invoice_items:
            code = invoice_item.get("item_code")
            match = None
            if code:
                for index, purchase_item in enumerate(pending_purchase):
                    if purchase_item.get("item_code") == code:
                        match = index
                        break
            if match is None:
                pending_invoice.append(invoice_item)
                continue
            pairs.append((invoice_item, pending_purchase.pop(match)))
        unmatched_invoice: list[dict] = []
        for invoice_item in pending_invoice:
            if not invoice_item.get("item_code") and not self._priced(invoice_item):
                return [], (CheckStatus.WARNING, "An item code is missing from one or both documents; human review is required")
            alias_index = self._alias_match(invoice_item.get("name"), pending_purchase, aliases)
            if alias_index is not None:
                pairs.append((invoice_item, pending_purchase.pop(alias_index)))
                continue
            best_index = None
            best_score = 0
            if self._priced(invoice_item):
                for index, purchase_item in enumerate(pending_purchase):
                    if not self._priced(purchase_item):
                        continue
                    score = self._description_score(invoice_item.get("name"), purchase_item.get("name"))
                    if score > best_score:
                        best_score = score
                        best_index = index
            if best_index is None:
                unmatched_invoice.append(invoice_item)
                continue
            pairs.append((invoice_item, pending_purchase.pop(best_index)))
        if unmatched_invoice or pending_purchase:
            only_invoice = ", ".join(self._identifier(item) for item in unmatched_invoice) or "none"
            only_purchase = ", ".join(self._identifier(item) for item in pending_purchase) or "none"
            return pairs, (CheckStatus.FAIL, f"Item rows differ between documents (only in invoice: {only_invoice}; only in purchase order: {only_purchase})")
        return pairs, None

    def _alias_match(self, name, pending_purchase, aliases) -> int | None:
        if not aliases:
            return None
        key = str(name or "").strip().casefold()
        if not key:
            return None
        canonical = next(
            (
                candidate
                for candidate, alias_values in aliases.items()
                if any(str(alias).strip().casefold() == key for alias in alias_values)
            ),
            None,
        )
        if canonical is None:
            return None
        canonical_key = canonical.strip().casefold()
        for index, purchase_item in enumerate(pending_purchase):
            if str(purchase_item.get("name") or "").strip().casefold() == canonical_key:
                return index
        for index, purchase_item in enumerate(pending_purchase):
            if self._description_score(canonical, purchase_item.get("name")) > 0:
                return index
        return None

    def _duplicate_code(self, items) -> str | None:
        seen = set()
        duplicates = set()
        for item in items:
            code = item.get("item_code")
            if not code:
                continue
            if code in seen:
                duplicates.add(code)
            seen.add(code)
        return sorted(duplicates)[0] if duplicates else None

    def _priced(self, item: dict) -> bool:
        return bool(item.get("unit_price")) or bool(item.get("line_total"))

    def _identifier(self, item: dict) -> str:
        return str(item.get("item_code") or item.get("name") or "unnamed item")

    def _identifiers(self, items) -> list:
        if not items:
            return []
        return [self._identifier(item) for item in items]

    def _tokens(self, value) -> list[str]:
        return re.findall(r"[a-z0-9]+", str(value).lower())

    def _description_score(self, first, second) -> int:
        first_tokens = self._tokens(first)
        second_tokens = self._tokens(second)
        if not first_tokens or not second_tokens:
            return 0
        shared = {token for token in first_tokens if token in second_tokens and len(token) >= 2}
        prefix = 0
        for left, right in zip(first_tokens, second_tokens):
            if left == right or (len(left) >= 4 and len(right) >= 4 and (left.startswith(right) or right.startswith(left))):
                prefix += 1
            else:
                break
        eligible = len(shared) >= 2 or prefix >= 2 or any(len(token) >= 8 for token in shared)
        return len(shared) + 2 * prefix if eligible else 0

    def _net_unit_price(self, item: dict) -> Decimal | None:
        raw = item.get("unit_price")
        if raw is None or raw == "":
            return None
        try:
            value = Decimal(str(raw))
        except InvalidOperation:
            return None
        discount = item.get("discount_percent")
        if discount is not None and discount != "":
            try:
                value = value * (Decimal("100") - Decimal(str(discount))) / Decimal("100")
            except InvalidOperation:
                return None
        return value

    def _price_issue(self, pairs) -> str | None:
        for invoice_item, purchase_item in pairs:
            first = self._net_unit_price(invoice_item)
            second = self._net_unit_price(purchase_item)
            if first is None or second is None:
                continue
            if first != second:
                return f"Net unit price does not match for item {self._identifier(invoice_item)} (invoice {first}, purchase order {second})"
        return None

    def _values_match(self, first, second) -> bool:
        try:
            return Decimal(str(first)) == Decimal(str(second))
        except InvalidOperation:
            return first == second

    def _compare_totals(self, first, second) -> ChecklistItem:
        if first is None or second is None:
            return self._compare("total_match", "total", first, second)
        if self._values_match(first, second):
            return ChecklistItem(rule_name="total_match", doc_1_value=first, reference_value=second, status=CheckStatus.PASS, reason="total matches")
        return ChecklistItem(rule_name="total_match", doc_1_value=first, reference_value=second, status=CheckStatus.FAIL, reason="total does not match")
