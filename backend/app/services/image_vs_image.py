from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from backend.app.contracts import CheckStatus, ChecklistItem, InspectionMode, InspectionResult, OverallStatus
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.mock import MockOCRProvider
from backend.app.repositories import SQLiteRepository


class ImageVsImageService:
    def __init__(
        self,
        repository: SQLiteRepository,
        profile_registry: ProfileRegistry,
        fixture_path: str | Path | None = None,
    ):
        self.repository = repository
        self.profile_registry = profile_registry
        self.fixture_path = Path(fixture_path) if fixture_path is not None else Path(__file__).resolve().parents[2] / "data" / "fixtures" / "image_vs_image.json"
        self.ocr_provider = MockOCRProvider(self.fixture_path)

    def inspect(self, invoice_image: bytes, purchase_order_image: bytes, fixture_id: str = "matching") -> dict[str, object]:
        self._validate_png(invoice_image, "invoice")
        self._validate_png(purchase_order_image, "purchase order")
        profile = self.profile_registry.load("IMAGE_VS_IMAGE")
        invoice_result = self.ocr_provider.extract(invoice_image, profile, f"{fixture_id}_invoice")
        purchase_order_result = self.ocr_provider.extract(purchase_order_image, profile, f"{fixture_id}_purchase_order")
        invoice = invoice_result.extracted_data
        purchase_order = purchase_order_result.extracted_data
        checklist = [
            self._compare("purchase_order_number_match", "purchase_order_number", invoice.get("purchase_order_number"), purchase_order.get("purchase_order_number")),
            self._compare_items(invoice.get("items"), purchase_order.get("items")),
            self._compare_quantities(invoice.get("items"), purchase_order.get("items")),
            self._compare_totals(invoice.get("total"), purchase_order.get("total")),
        ]
        overall_status = OverallStatus.READY_TO_APPROVE if all(item.status == CheckStatus.PASS for item in checklist) else OverallStatus.NEEDS_REVIEW
        result = InspectionResult(
            profile_id=profile.profile_id,
            mode=InspectionMode.IMAGE_VS_IMAGE,
            overall_status=overall_status,
            extracted_data={"invoice": invoice, "purchase_order": purchase_order},
            checklist=checklist,
            processing_node="mock-ocr+deterministic-checks",
            latency_sec=0,
            field_evidence={**invoice_result.field_evidence, **purchase_order_result.field_evidence},
        )
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        inspection_id = str(uuid4())
        self.repository.initialize()
        self.repository.create_inspection(
            {
                "inspection_id": inspection_id,
                "profile_id": profile.profile_id.value,
                "mode": profile.mode.value,
                "status": result.overall_status.value,
                "result": result.model_dump(mode="json"),
                "created_at": now,
                "updated_at": now,
            }
        )
        return {**result.model_dump(mode="json"), "inspection_id": inspection_id, "processing_source": "mock-ocr"}

    def _validate_png(self, image_bytes: bytes, label: str) -> None:
        if not image_bytes or not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError(f"A non-empty PNG {label} image is required")

    def _compare(self, rule_name: str, label: str, first, second) -> ChecklistItem:
        if first is None or second is None or first == "" or second == "":
            return ChecklistItem(rule_name=rule_name, doc_1_value=first, reference_value=second, status=CheckStatus.WARNING, reason=f"{label.replace('_', ' ')} is missing from one or both documents")
        if first == second:
            return ChecklistItem(rule_name=rule_name, doc_1_value=first, reference_value=second, status=CheckStatus.PASS, reason=f"{label.replace('_', ' ')} matches")
        return ChecklistItem(rule_name=rule_name, doc_1_value=first, reference_value=second, status=CheckStatus.FAIL, reason=f"{label.replace('_', ' ')} does not match")

    def _compare_items(self, invoice_items, purchase_items) -> ChecklistItem:
        invoice_index, invoice_issue = self._item_index(invoice_items)
        purchase_index, purchase_issue = self._item_index(purchase_items)
        issue = invoice_issue or purchase_issue
        if issue:
            return ChecklistItem(rule_name="item_identity_match", doc_1_value=self._item_codes(invoice_items), reference_value=self._item_codes(purchase_items), status=CheckStatus.WARNING, reason=issue)
        only_in_invoice = sorted(set(invoice_index) - set(purchase_index))
        only_in_purchase_order = sorted(set(purchase_index) - set(invoice_index))
        if only_in_invoice or only_in_purchase_order:
            return ChecklistItem(
                rule_name="item_identity_match",
                doc_1_value=sorted(invoice_index),
                reference_value=sorted(purchase_index),
                status=CheckStatus.FAIL,
                reason=f"Item rows differ between documents (only in invoice: {', '.join(only_in_invoice) or 'none'}; only in purchase order: {', '.join(only_in_purchase_order) or 'none'})",
            )
        return ChecklistItem(rule_name="item_identity_match", doc_1_value=sorted(invoice_index), reference_value=sorted(purchase_index), status=CheckStatus.PASS, reason=f"All {len(invoice_index)} item rows match by item code")

    def _compare_quantities(self, invoice_items, purchase_items) -> ChecklistItem:
        invoice_index, invoice_issue = self._item_index(invoice_items)
        purchase_index, purchase_issue = self._item_index(purchase_items)
        issue = invoice_issue or purchase_issue
        if issue:
            return ChecklistItem(rule_name="quantity_match", doc_1_value=self._item_codes(invoice_items), reference_value=self._item_codes(purchase_items), status=CheckStatus.WARNING, reason=issue)
        shared_codes = sorted(set(invoice_index) & set(purchase_index))
        if not shared_codes:
            return ChecklistItem(rule_name="quantity_match", doc_1_value=[], reference_value=[], status=CheckStatus.WARNING, reason="No item codes are shared between the documents; human review is required")
        invoice_quantities = {code: invoice_index[code].get("quantity") for code in shared_codes}
        purchase_quantities = {code: purchase_index[code].get("quantity") for code in shared_codes}
        mismatches = []
        missing = []
        for code in shared_codes:
            first = invoice_quantities[code]
            second = purchase_quantities[code]
            if first is None or first == "" or second is None or second == "":
                missing.append(code)
                continue
            if not self._values_match(first, second):
                mismatches.append(f"{code} (invoice {first}, purchase order {second})")
        if mismatches:
            return ChecklistItem(rule_name="quantity_match", doc_1_value=invoice_quantities, reference_value=purchase_quantities, status=CheckStatus.FAIL, reason=f"Quantity does not match for item {', '.join(mismatches)}")
        if missing:
            return ChecklistItem(rule_name="quantity_match", doc_1_value=invoice_quantities, reference_value=purchase_quantities, status=CheckStatus.WARNING, reason=f"Quantity is missing for item {', '.join(missing)}; human review is required")
        return ChecklistItem(rule_name="quantity_match", doc_1_value=invoice_quantities, reference_value=purchase_quantities, status=CheckStatus.PASS, reason=f"Quantities match for {len(shared_codes)} matched item rows")

    def _item_index(self, items) -> tuple[dict[str, dict], str | None]:
        if not items:
            return {}, "Item rows are missing from one or both documents"
        index: dict[str, dict] = {}
        for item in items:
            code = item.get("item_code")
            if not code:
                return {}, "An item code is missing from one or both documents; human review is required"
            if code in index:
                return {}, f"Duplicate item code {code} prevents a reliable match; human review is required"
            index[code] = item
        return index, None

    def _item_codes(self, items) -> list:
        if not items:
            return []
        return [item.get("item_code") for item in items]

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
