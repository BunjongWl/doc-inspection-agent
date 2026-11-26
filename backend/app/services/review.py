from datetime import datetime, timezone
from typing import Any

from backend.app.contracts import ProfileDefinition
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.interfaces import OCRResult, ReasoningProvider
from backend.app.providers.mock import MockReasoningProvider
from backend.app.repositories import SQLiteRepository


class ReviewError(ValueError):
    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code


class ReviewService:
    def __init__(
        self,
        repository: SQLiteRepository,
        profile_registry: ProfileRegistry,
        reasoning_provider: ReasoningProvider | None = None,
    ):
        self.repository = repository
        self.profile_registry = profile_registry
        self.reasoning_provider = reasoning_provider or MockReasoningProvider()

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
        if field not in original_values:
            raise ReviewError("field is not part of the inspection result", 422)
        self._require_label(actor, "actor")
        self._require_label(reason, "reason")
        self._append_event(
            inspection_id,
            "field_edited",
            actor,
            {"field": field, "original_value": original_values[field], "edited_value": value, "reason": reason},
        )
        return self.get(inspection_id)

    def recheck(self, inspection_id: str, actor: str) -> dict[str, Any]:
        record = self._record_or_404(inspection_id)
        self._require_label(actor, "actor")
        original_values = record["result"].get("extracted_data", {})
        effective_values = self._human_values(original_values, self.repository.list_audit_events(inspection_id))
        profile = self.profile_registry.load(record["profile_id"])
        unresolved_fields = [field for field in self._required_fields(profile) if self._missing(effective_values.get(field))]
        checklist = self._recalculated_checklist(record, profile, effective_values)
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
        unresolved = [field for field in self._required_fields(profile) if self._missing(effective_values.get(field))]
        if unresolved:
            raise ReviewError(f"required values are unresolved: {', '.join(unresolved)}", 409)
        checklist = self._recalculated_checklist(record, profile, effective_values)
        unresolved_checks = [item["rule_name"] for item in checklist if item["status"] != "PASS"]
        if unresolved_checks:
            raise ReviewError(f"checks are unresolved: {', '.join(unresolved_checks)}", 409)
        self.repository.set_inspection_status(inspection_id, "CONFIRMED", self._now())
        self._append_event(inspection_id, "decision", actor, {"decision": "confirmed", "reason": reason})
        return self.get(inspection_id)

    def _record_or_404(self, inspection_id: str) -> dict[str, Any]:
        self.repository.initialize()
        record = self.repository.get_inspection(inspection_id)
        if record is None:
            raise ReviewError("inspection not found", 404)
        return record

    def _recalculated_checklist(
        self, record: dict[str, Any], profile: ProfileDefinition, effective_values: dict[str, Any]
    ) -> list[dict[str, Any]]:
        stored_result = record["result"]
        ocr_result = OCRResult(
            profile_id=record["profile_id"],
            raw_text="",
            extracted_data=effective_values,
            field_evidence=stored_result.get("field_evidence", {}),
            provider=stored_result.get("processing_node") or "stored-result",
        )
        evaluated = self.reasoning_provider.evaluate(profile, ocr_result)
        return [item.model_dump(mode="json") for item in evaluated.checklist]

    def _append_event(self, inspection_id: str, event_type: str, actor: str, details: dict[str, Any]) -> None:
        self.repository.append_audit_event(
            inspection_id,
            {"event_type": event_type, "actor": actor, "occurred_at": self._now(), "details": details},
        )

    def _human_values(self, original_values: dict[str, Any], events: list[dict[str, Any]]) -> dict[str, Any]:
        human_values = dict(original_values)
        for event in events:
            if event["event_type"] == "field_edited":
                details = event["details"]
                human_values[details["field"]] = details["edited_value"]
        return human_values

    def _required_fields(self, profile) -> list[str]:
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
