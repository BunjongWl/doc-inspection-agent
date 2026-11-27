import base64
import csv
import io
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.contracts import CheckStatus, ChecklistItem, InspectionResult, OverallStatus
from backend.app.main import create_app
from backend.app.profiles.registry import ProfileRegistry
from backend.app.repositories import SQLiteRepository
from backend.app.services.review import ReviewError, ReviewService


PNG_BYTES = b"\x89PNG\r\n\x1a\nsynthetic-image"


class UnresolvedCheckReasoningProvider:
    def evaluate(self, profile, ocr_result):
        return InspectionResult(
            profile_id=profile.profile_id,
            mode=profile.mode,
            overall_status=OverallStatus.NEEDS_REVIEW,
            extracted_data=ocr_result.extracted_data,
            checklist=[
                ChecklistItem(
                    rule_name="signature_review",
                    doc_1_value=None,
                    reference_value=None,
                    status=CheckStatus.WARNING,
                    reason="Signature requires a human decision",
                )
            ],
            processing_node="test-reasoning",
            latency_sec=0,
            field_evidence=ocr_result.field_evidence,
        )


def setup_review(tmp_path, extracted_data=None, status="NEEDS_REVIEW", reasoning_provider=None):
    repository = SQLiteRepository(str(tmp_path / "inspection.sqlite3"))
    repository.initialize()
    original_values = extracted_data or {"date": "2026-11-26", "requester": "Sample Requester", "items": ["Sample Cable"], "quantity": [], "unit": ["pieces"], "signature_present": True}
    repository.create_inspection(
        {
            "inspection_id": "sample-inspection-001",
            "profile_id": "IMAGE_TO_RECORD",
            "mode": "IMAGE_TO_RECORD",
            "status": status,
            "result": {
                "profile_id": "IMAGE_TO_RECORD",
                "mode": "IMAGE_TO_RECORD",
                "overall_status": "NEEDS_REVIEW",
                "extracted_data": original_values,
                "checklist": [],
                "processing_node": "mock-reasoning",
                "latency_sec": 0,
                "field_evidence": {},
            },
            "created_at": "2026-11-26T00:00:00Z",
            "updated_at": "2026-11-26T00:00:00Z",
        }
    )
    return repository, ReviewService(repository, ProfileRegistry(), reasoning_provider)


def review_client(repository, service):
    app = create_app(settings=Settings(database_path=repository.database_path), review_service=service)
    return TestClient(app)


def checklist_item(rule_name, status):
    return {
        "rule_name": rule_name,
        "doc_1_value": None,
        "reference_value": None,
        "status": status,
        "reason": "Synthetic checklist item",
    }


def seed_inspection(repository, inspection_id, status, updated_at, checklist, events=()):
    repository.create_inspection(
        {
            "inspection_id": inspection_id,
            "profile_id": "IMAGE_TO_RECORD",
            "mode": "IMAGE_TO_RECORD",
            "status": status,
            "result": {
                "profile_id": "IMAGE_TO_RECORD",
                "mode": "IMAGE_TO_RECORD",
                "overall_status": "NEEDS_REVIEW",
                "extracted_data": {
                    "date": "2026-11-26",
                    "requester": "Sample Requester",
                    "items": ["Sample Cable"],
                    "quantity": [2],
                    "unit": ["pieces"],
                    "signature_present": True,
                },
                "checklist": checklist,
                "processing_node": "mock-reasoning",
                "latency_sec": 0,
                "field_evidence": {},
            },
            "created_at": "2026-11-26T00:00:00Z",
            "updated_at": updated_at,
        }
    )
    for event_type, details in events:
        repository.append_audit_event(
            inspection_id,
            {
                "event_type": event_type,
                "actor": "sample-reviewer",
                "occurred_at": updated_at,
                "details": details,
            },
        )


def test_edit_preserves_original_and_appends_audit_event(tmp_path):
    repository, service = setup_review(tmp_path)

    review = service.edit("sample-inspection-001", "quantity", [2], "sample-reviewer", "Read quantity from page")
    event = repository.list_audit_events("sample-inspection-001")[0]

    assert review["original_result"]["extracted_data"]["quantity"] == []
    assert review["human_values"]["quantity"] == [2]
    assert event["event_type"] == "field_edited"
    assert event["details"] == {
        "field": "quantity",
        "original_value": [],
        "edited_value": [2],
        "reason": "Read quantity from page",
    }


def test_recheck_then_explicit_confirmation_records_decision_and_timestamp(tmp_path):
    repository, service = setup_review(tmp_path)
    service.edit("sample-inspection-001", "quantity", [2], "sample-reviewer", "Verified quantity")

    rechecked = service.recheck("sample-inspection-001", "sample-reviewer")
    confirmed = service.confirm("sample-inspection-001", "sample-reviewer", "confirm", "All values checked")
    events = repository.list_audit_events("sample-inspection-001")

    assert rechecked["status"] == "READY_TO_APPROVE"
    assert all(item["status"] == "PASS" for item in rechecked["checklist"])
    assert confirmed["status"] == "CONFIRMED"
    assert [event["event_type"] for event in events] == ["field_edited", "rechecked", "decision"]
    assert events[-1]["details"] == {"decision": "confirmed", "reason": "All values checked"}
    assert events[-1]["occurred_at"]


def test_recheck_recalculates_checklist_from_edited_values(tmp_path):
    repository, service = setup_review(tmp_path)
    service.edit("sample-inspection-001", "quantity", [2], "sample-reviewer", "Verified quantity")

    rechecked = service.recheck("sample-inspection-001", "sample-reviewer")
    quantity_check = next(item for item in rechecked["checklist"] if item["rule_name"] == "quantity_required")
    event = repository.list_audit_events("sample-inspection-001")[1]

    assert rechecked["status"] == "READY_TO_APPROVE"
    assert quantity_check == {
        "rule_name": "quantity_required",
        "doc_1_value": [2],
        "reference_value": None,
        "status": "PASS",
        "reason": "Synthetic extracted value is present",
    }
    assert event["event_type"] == "rechecked"
    assert event["details"]["checklist"] == rechecked["checklist"]
    assert rechecked["original_result"]["extracted_data"]["quantity"] == []


def test_recheck_records_unresolved_fields_and_checks(tmp_path):
    repository, service = setup_review(tmp_path)

    rechecked = service.recheck("sample-inspection-001", "sample-reviewer")
    quantity_check = next(item for item in rechecked["checklist"] if item["rule_name"] == "quantity_required")
    event = repository.list_audit_events("sample-inspection-001")[0]

    assert rechecked["status"] == "NEEDS_REVIEW"
    assert quantity_check["status"] == "WARNING"
    assert event["details"]["unresolved_fields"] == ["quantity"]
    assert event["details"]["unresolved_checks"] == ["quantity_required"]


def test_complete_record_with_unresolved_check_rejects_confirmation(tmp_path):
    complete_values = {"date": "2026-11-26", "requester": "Sample Requester", "items": ["Sample Cable"], "quantity": [2], "unit": ["pieces"]}
    repository, service = setup_review(tmp_path, complete_values, "READY_TO_APPROVE", UnresolvedCheckReasoningProvider())

    with pytest.raises(ReviewError, match="checks are unresolved: signature_review") as error:
        service.confirm("sample-inspection-001", "sample-reviewer", "confirm", "Attempted confirmation")

    assert error.value.status_code == 409
    assert repository.get_inspection("sample-inspection-001")["status"] == "READY_TO_APPROVE"
    assert repository.list_audit_events("sample-inspection-001") == []


def test_unknown_inspection_on_fresh_database_returns_not_found_without_audit_event(tmp_path):
    repository = SQLiteRepository(str(tmp_path / "fresh.sqlite3"))
    service = ReviewService(repository, ProfileRegistry())

    with pytest.raises(ReviewError) as error:
        service.get("missing-inspection")

    assert error.value.status_code == 404
    assert repository.list_audit_events("missing-inspection") == []


def test_incomplete_confirmation_is_rejected_without_changing_staged_status(tmp_path):
    repository, service = setup_review(tmp_path)

    with pytest.raises(ReviewError, match="required values are unresolved") as error:
        service.confirm("sample-inspection-001", "sample-reviewer", "confirm", "Attempted confirmation")

    assert error.value.status_code == 409
    assert repository.get_inspection("sample-inspection-001")["status"] == "NEEDS_REVIEW"
    assert repository.list_audit_events("sample-inspection-001") == []


def test_request_without_confirmation_action_stays_unconfirmed(tmp_path):
    repository, service = setup_review(tmp_path, {"date": "2026-11-26", "requester": "Sample Requester", "items": ["Sample Cable"], "quantity": [2], "unit": ["pieces"]}, "READY_TO_APPROVE")

    review = service.get("sample-inspection-001")

    assert review["status"] == "READY_TO_APPROVE"
    assert repository.list_audit_events("sample-inspection-001") == []


def test_unknown_inspection_returns_not_found_without_audit_event(tmp_path):
    repository, service = setup_review(tmp_path)

    with pytest.raises(ReviewError) as error:
        service.edit("missing-inspection", "quantity", [2], "sample-reviewer", "Correction")

    assert error.value.status_code == 404
    assert repository.list_audit_events("sample-inspection-001") == []


def test_review_http_round_trip_edits_rechecks_and_confirms(tmp_path):
    repository, service = setup_review(tmp_path)
    client = review_client(repository, service)

    fetched = client.get("/api/inspections/sample-inspection-001")
    assert fetched.status_code == 200
    assert fetched.json()["human_values"]["quantity"] == []

    edited = client.patch(
        "/api/inspections/sample-inspection-001/fields",
        json={"field": "quantity", "value": [2], "actor": "sample-reviewer", "reason": "Read quantity from page"},
    )
    assert edited.status_code == 200
    assert edited.json()["human_values"]["quantity"] == [2]
    assert edited.json()["original_result"]["extracted_data"]["quantity"] == []

    rechecked = client.post("/api/inspections/sample-inspection-001/recheck", json={"actor": "sample-reviewer"})
    assert rechecked.status_code == 200
    assert rechecked.json()["status"] == "READY_TO_APPROVE"
    assert all(item["status"] == "PASS" for item in rechecked.json()["checklist"])

    confirmed = client.post(
        "/api/inspections/sample-inspection-001/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "All values checked"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "CONFIRMED"

    final = client.get("/api/inspections/sample-inspection-001")
    assert final.status_code == 200
    assert final.json()["status"] == "CONFIRMED"
    events = final.json()["audit_events"]
    assert [event["event_type"] for event in events] == ["field_edited", "rechecked", "decision"]
    assert events[-1]["details"] == {"decision": "confirmed", "reason": "All values checked"}


def test_http_confirmation_with_unresolved_check_returns_conflict_and_changes_nothing(tmp_path):
    complete_values = {"date": "2026-11-26", "requester": "Sample Requester", "items": ["Sample Cable"], "quantity": [2], "unit": ["pieces"]}
    repository, service = setup_review(tmp_path, complete_values, "READY_TO_APPROVE", UnresolvedCheckReasoningProvider())
    client = review_client(repository, service)

    refused = client.post(
        "/api/inspections/sample-inspection-001/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "Attempted confirmation"},
    )

    assert refused.status_code == 409
    assert refused.json()["detail"] == "checks are unresolved: signature_review"
    fetched = client.get("/api/inspections/sample-inspection-001")
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "READY_TO_APPROVE"
    assert repository.list_audit_events("sample-inspection-001") == []


def test_three_document_image_vs_image_review_round_trip_and_export(tmp_path):
    database_path = str(tmp_path / "inspection.sqlite3")
    client = TestClient(create_app(settings=Settings(database_path=database_path)))
    encoded = base64.b64encode(PNG_BYTES).decode("ascii")

    staged = client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": "synthetic_set_3",
            "billing_note_image_base64": encoded,
            "invoice_image_base64": encoded,
            "purchase_order_image_base64": encoded,
        },
    )
    assert staged.status_code == 200
    inspection_id = staged.json()["inspection_id"]
    assert staged.json()["overall_status"] == "NEEDS_REVIEW"
    assert len(staged.json()["checklist"]) == 10

    refused = client.post(
        f"/api/inspections/{inspection_id}/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "Premature confirmation"},
    )
    assert refused.status_code == 409
    assert "tax_invoice_header_check" in refused.json()["detail"]
    assert "billing_note_signature_check" in refused.json()["detail"]
    assert "po_approver_signature_check" in refused.json()["detail"]
    assert client.get(f"/api/inspections/{inspection_id}").json()["audit_events"] == []

    for field, value in (
        ("invoice.is_tax_invoice", True),
        ("purchase_order.approver_signed", True),
        ("billing_note.signed", True),
    ):
        edited = client.patch(
            f"/api/inspections/{inspection_id}/fields",
            json={"field": field, "value": value, "actor": "sample-reviewer", "reason": "Verified on source document"},
        )
        assert edited.status_code == 200

    rechecked = client.post(f"/api/inspections/{inspection_id}/recheck", json={"actor": "sample-reviewer"})
    assert rechecked.status_code == 200
    assert rechecked.json()["status"] == "READY_TO_APPROVE"
    assert len(rechecked.json()["checklist"]) == 10
    assert all(item["status"] == "PASS" for item in rechecked.json()["checklist"])

    confirmed = client.post(
        f"/api/inspections/{inspection_id}/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "All ten checks verified"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "CONFIRMED"
    original_values = confirmed.json()["original_result"]["extracted_data"]
    assert original_values["invoice"]["is_tax_invoice"] is False
    assert original_values["purchase_order"]["approver_signed"] is False

    exported = client.get("/api/exports/confirmed.csv")
    assert exported.status_code == 200
    rows = list(csv.DictReader(io.StringIO(exported.text, newline="")))
    assert len(rows) == 1
    confirmed_values = json.loads(rows[0]["confirmed_values"])
    assert confirmed_values["invoice"]["is_tax_invoice"] is True
    assert confirmed_values["purchase_order"]["approver_signed"] is True


def test_image_vs_api_review_round_trip_and_unknown_dot_path(tmp_path):
    database_path = str(tmp_path / "inspection.sqlite3")
    client = TestClient(create_app(settings=Settings(database_path=database_path)))

    staged = client.post(
        "/api/inspections/image-vs-api",
        json={
            "fixture_id": "quantity_mismatch",
            "contract_no": "DEMO-CONTRACT-001",
            "image_base64": base64.b64encode(PNG_BYTES).decode("ascii"),
        },
    )
    assert staged.status_code == 200
    inspection_id = staged.json()["inspection_id"]
    assert staged.json()["overall_status"] == "NEEDS_REVIEW"

    unknown = client.patch(
        f"/api/inspections/{inspection_id}/fields",
        json={"field": "unknown_doc.total", "value": 1, "actor": "sample-reviewer", "reason": "Probe"},
    )
    assert unknown.status_code == 422

    before = client.post(f"/api/inspections/{inspection_id}/recheck", json={"actor": "sample-reviewer"})
    assert before.status_code == 200
    assert before.json()["status"] == "NEEDS_REVIEW"

    edited = client.patch(
        f"/api/inspections/{inspection_id}/fields",
        json={"field": "returned_quantity", "value": 1, "actor": "sample-reviewer", "reason": "Counted returned units"},
    )
    assert edited.status_code == 200

    rechecked = client.post(f"/api/inspections/{inspection_id}/recheck", json={"actor": "sample-reviewer"})
    assert rechecked.status_code == 200
    assert rechecked.json()["status"] == "READY_TO_APPROVE"

    confirmed = client.post(
        f"/api/inspections/{inspection_id}/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "Quantity verified"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "CONFIRMED"


def test_dot_path_edits_reject_empty_segments_unknown_documents_and_scalars(tmp_path):
    repository, service = setup_review(tmp_path)

    for field in ("invoice.", ".total", "a.b.c", "requester.name", "unknown_doc.total"):
        with pytest.raises(ReviewError) as error:
            service.edit("sample-inspection-001", field, True, "sample-reviewer", "Probe")

        assert error.value.status_code == 422

    assert repository.list_audit_events("sample-inspection-001") == []


def test_recheck_and_confirm_skip_focus_rules_disabled_after_staging(tmp_path):
    profile_directory = tmp_path / "profiles"
    profile_directory.mkdir()
    for name in ("image_vs_image.json", "image_vs_api.json", "image_to_record.json"):
        shutil.copy(Path(ProfileRegistry().profile_directory) / name, profile_directory / name)
    client = TestClient(
        create_app(
            settings=Settings(
                database_path=str(tmp_path / "inspection.sqlite3"),
                profile_directory=str(profile_directory),
            )
        )
    )
    encoded = base64.b64encode(PNG_BYTES).decode("ascii")
    staged = client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": "synthetic_set_3",
            "billing_note_image_base64": encoded,
            "invoice_image_base64": encoded,
            "purchase_order_image_base64": encoded,
        },
    )
    assert staged.status_code == 200
    inspection_id = staged.json()["inspection_id"]
    assert len(staged.json()["checklist"]) == 10

    body = json.loads((profile_directory / "image_vs_image.json").read_text(encoding="utf-8"))
    disabled = {"tax_invoice_header_check", "billing_note_signature_check", "po_approver_signature_check"}
    for rule in body["rules"]:
        if rule["rule_name"] in disabled:
            rule["enabled"] = False
    updated = client.put("/api/profiles/IMAGE_VS_IMAGE", json=body)
    assert updated.status_code == 200

    rechecked = client.post(f"/api/inspections/{inspection_id}/recheck", json={"actor": "sample-reviewer"})
    assert rechecked.status_code == 200
    assert rechecked.json()["status"] == "READY_TO_APPROVE"
    names = [item["rule_name"] for item in rechecked.json()["checklist"]]
    assert len(names) == 7
    assert disabled.isdisjoint(names)

    confirmed = client.post(
        f"/api/inspections/{inspection_id}/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "Remaining checks verified"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "CONFIRMED"


def test_mock_etl_unknown_purchase_order_is_fixed_by_human_edit(tmp_path):
    client = TestClient(create_app(settings=Settings(database_path=str(tmp_path / "inspection.sqlite3"))))
    encoded = base64.b64encode(PNG_BYTES).decode("ascii")

    staged = client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": "synthetic_set_1",
            "billing_note_image_base64": encoded,
            "invoice_image_base64": encoded,
            "purchase_order_number": "SYN-PO-UNKNOWN",
        },
    )
    assert staged.status_code == 200
    inspection_id = staged.json()["inspection_id"]
    assert staged.json()["overall_status"] == "NEEDS_REVIEW"
    assert staged.json()["reference_status"] == "not_found"

    refused = client.post(
        f"/api/inspections/{inspection_id}/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "Premature confirmation"},
    )
    assert refused.status_code == 409
    assert "purchase_order_lookup" in refused.json()["detail"]

    edited = client.patch(
        f"/api/inspections/{inspection_id}/fields",
        json={
            "field": "invoice.purchase_order_number",
            "value": "SYN-PO-4500101",
            "actor": "sample-reviewer",
            "reason": "Read the purchase order number from the invoice",
        },
    )
    assert edited.status_code == 200

    rechecked = client.post(f"/api/inspections/{inspection_id}/recheck", json={"actor": "sample-reviewer"})
    assert rechecked.status_code == 200
    checks = {item["rule_name"]: item for item in rechecked.json()["checklist"]}
    assert rechecked.json()["status"] == "READY_TO_APPROVE"
    assert len(checks) == 10
    assert checks["purchase_order_number_match"]["status"] == "PASS"
    assert all(item["status"] == "PASS" for item in rechecked.json()["checklist"])

    confirmed = client.post(
        f"/api/inspections/{inspection_id}/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "All ten checks verified"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "CONFIRMED"


def test_mock_etl_refresh_preserves_explicit_purchase_order_edits(tmp_path):
    client = TestClient(create_app(settings=Settings(database_path=str(tmp_path / "inspection.sqlite3"))))
    encoded = base64.b64encode(PNG_BYTES).decode("ascii")

    staged = client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": "synthetic_set_3",
            "billing_note_image_base64": encoded,
            "invoice_image_base64": encoded,
            "purchase_order_number": "SYN-PO-UNKNOWN",
        },
    )
    assert staged.status_code == 200
    inspection_id = staged.json()["inspection_id"]

    for field, value in (
        ("invoice.purchase_order_number", "SYN-PO-4500303"),
        ("purchase_order.approver_signed", True),
    ):
        edited = client.patch(
            f"/api/inspections/{inspection_id}/fields",
            json={"field": field, "value": value, "actor": "sample-reviewer", "reason": "Verified on the source purchase order"},
        )
        assert edited.status_code == 200

    rechecked = client.post(f"/api/inspections/{inspection_id}/recheck", json={"actor": "sample-reviewer"})
    assert rechecked.status_code == 200
    checks = {item["rule_name"]: item for item in rechecked.json()["checklist"]}
    assert checks["purchase_order_number_match"]["status"] == "PASS"
    assert checks["item_identity_match"]["status"] == "PASS"
    assert checks["total_match"]["status"] == "PASS"
    assert checks["po_approver_signature_check"]["status"] == "PASS"


def test_recent_inspections_returns_empty_payload_on_fresh_database_and_rejects_invalid_limit(tmp_path):
    client = TestClient(create_app(settings=Settings(database_path=str(tmp_path / "fresh.sqlite3"))))

    empty = client.get("/api/inspections")
    assert empty.status_code == 200
    assert empty.json() == {"count": 0, "inspections": []}

    for invalid_limit in ("0", "101", "not-a-number"):
        rejected = client.get("/api/inspections", params={"limit": invalid_limit})
        assert rejected.status_code == 422


def test_recent_inspections_orders_newest_first_and_reports_latest_counts(tmp_path):
    repository = SQLiteRepository(str(tmp_path / "inspection.sqlite3"))
    repository.initialize()
    stale_checklist = [checklist_item(f"check_{index}", "PASS" if index < 7 else "WARNING") for index in range(10)]
    rechecked_checklist = [checklist_item(f"check_{index}", "PASS" if index < 9 else "WARNING") for index in range(10)]
    seed_inspection(
        repository,
        "sample-staged-001",
        "NEEDS_REVIEW",
        "2026-11-26T00:00:00Z",
        stale_checklist,
        [("field_edited", {"field": "quantity", "original_value": [], "edited_value": [2], "reason": "Counted"})],
    )
    seed_inspection(
        repository,
        "sample-rechecked-001",
        "NEEDS_REVIEW",
        "2026-11-26T01:00:00Z",
        stale_checklist,
        [
            ("field_edited", {"field": "quantity", "original_value": [], "edited_value": [2], "reason": "Counted"}),
            ("rechecked", {"status": "NEEDS_REVIEW", "unresolved_fields": [], "unresolved_checks": ["check_9"], "checklist": rechecked_checklist}),
        ],
    )
    seed_inspection(
        repository,
        "sample-confirmed-001",
        "CONFIRMED",
        "2026-11-26T02:00:00Z",
        stale_checklist,
        [("decision", {"decision": "confirmed", "reason": "All values checked"})],
    )
    client = TestClient(create_app(settings=Settings(database_path=repository.database_path)))

    listing = client.get("/api/inspections")

    assert listing.status_code == 200
    body = listing.json()
    assert body["count"] == 3
    assert [item["inspection_id"] for item in body["inspections"]] == [
        "sample-confirmed-001",
        "sample-rechecked-001",
        "sample-staged-001",
    ]
    newest, rechecked, staged = body["inspections"]
    assert newest["status"] == "CONFIRMED"
    assert newest["checks_passed"] == 6
    assert newest["checks_total"] == 6
    assert newest["audit_count"] == 1
    assert rechecked["checks_passed"] == 9
    assert rechecked["checks_total"] == 10
    assert rechecked["audit_count"] == 2
    assert staged["checks_passed"] == 7
    assert staged["checks_total"] == 10
    assert staged["audit_count"] == 1
    for item in body["inspections"]:
        assert item["profile_id"] == "IMAGE_TO_RECORD"
        assert item["mode"] == "IMAGE_TO_RECORD"
        assert item["overall_status"] == "NEEDS_REVIEW"
        assert item["created_at"] == "2026-11-26T00:00:00Z"
        assert item["updated_at"]

    limited = client.get("/api/inspections", params={"limit": 1})
    assert limited.status_code == 200
    assert limited.json() == {"count": 1, "inspections": [newest]}


def test_confirmation_response_includes_recalculated_all_pass_checklist(tmp_path):
    repository, service = setup_review(tmp_path)
    client = review_client(repository, service)

    client.patch(
        "/api/inspections/sample-inspection-001/fields",
        json={"field": "quantity", "value": [2], "actor": "sample-reviewer", "reason": "Read quantity from page"},
    )
    confirmed = client.post(
        "/api/inspections/sample-inspection-001/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "All values checked"},
    )

    assert confirmed.status_code == 200
    body = confirmed.json()
    assert body["status"] == "CONFIRMED"
    assert body["checklist"]
    assert all(item["status"] == "PASS" for item in body["checklist"])
