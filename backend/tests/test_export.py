import csv
import io
import json

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.profiles.registry import ProfileRegistry
from backend.app.repositories import SQLiteRepository
from backend.app.services.export import CSV_HEADERS, ExportService
from backend.app.services.review import ReviewService


def add_record(repository, inspection_id, status, requester):
    repository.create_inspection(
        {
            "inspection_id": inspection_id,
            "profile_id": "IMAGE_TO_RECORD",
            "mode": "IMAGE_TO_RECORD",
            "status": status,
            "result": {
                "extracted_data": {
                    "date": "2026-11-26",
                    "requester": requester,
                    "items": ["Sample Cable"],
                    "quantity": [2],
                    "unit": ["pieces"],
                }
            },
            "created_at": f"2026-11-26T00:00:0{len(inspection_id)}Z",
            "updated_at": "2026-11-26T00:00:00Z",
        }
    )
    if status == "CONFIRMED":
        repository.append_audit_event(
            inspection_id,
            {
                "event_type": "decision",
                "actor": "sample-reviewer",
                "occurred_at": "2026-11-26T01:02:03Z",
                "details": {"decision": "confirmed", "reason": "Checked"},
            },
        )


def test_export_contains_only_confirmed_rows_and_stable_headers(tmp_path):
    repository = SQLiteRepository(str(tmp_path / "inspection.sqlite3"))
    repository.initialize()
    add_record(repository, "confirmed-record", "CONFIRMED", "Sample, \"Requester\"\nSecond line")
    add_record(repository, "unconfirmed-record", "READY_TO_APPROVE", "Unconfirmed Sample")
    add_record(repository, "needs-review-record", "NEEDS_REVIEW", "Needs Review Sample")

    content = ExportService(repository).confirmed_csv()
    rows = list(csv.DictReader(io.StringIO(content, newline="")))

    assert content.splitlines()[0] == ",".join(CSV_HEADERS)
    assert len(rows) == 1
    assert rows[0]["profile_id"] == "IMAGE_TO_RECORD"
    assert rows[0]["mode"] == "IMAGE_TO_RECORD"
    assert json.loads(rows[0]["confirmed_values"])["requester"] == "Sample, \"Requester\"\nSecond line"
    assert rows[0]["decision_time"] == "2026-11-26T01:02:03Z"
    assert rows[0]["confirmation_actor"] == "sample-reviewer"


def test_export_with_no_confirmed_records_returns_header_only(tmp_path):
    repository = SQLiteRepository(str(tmp_path / "inspection.sqlite3"))
    repository.initialize()
    add_record(repository, "unconfirmed-record", "READY_TO_APPROVE", "Sample Requester")

    content = ExportService(repository).confirmed_csv()
    rows = list(csv.reader(io.StringIO(content, newline="")))

    assert rows == [CSV_HEADERS]


def test_export_route_returns_header_only_csv_for_fresh_database(tmp_path):
    client = TestClient(create_app(settings=Settings(database_path=str(tmp_path / "inspection.sqlite3"))))

    response = client.get("/api/exports/confirmed.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert list(csv.reader(io.StringIO(response.text, newline=""))) == [CSV_HEADERS]


def test_export_route_includes_only_confirmed_rows(tmp_path):
    database_path = str(tmp_path / "inspection.sqlite3")
    repository = SQLiteRepository(database_path)
    repository.initialize()
    add_record(repository, "confirmed-record", "CONFIRMED", "Sample Confirmed Requester")
    add_record(repository, "ready-record", "READY_TO_APPROVE", "Sample Ready Requester")
    add_record(repository, "review-record", "NEEDS_REVIEW", "Sample Review Requester")
    client = TestClient(create_app(settings=Settings(database_path=database_path)))

    response = client.get("/api/exports/confirmed.csv")
    rows = list(csv.DictReader(io.StringIO(response.text, newline="")))

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert len(rows) == 1
    assert json.loads(rows[0]["confirmed_values"])["requester"] == "Sample Confirmed Requester"
    assert rows[0]["decision_time"] == "2026-11-26T01:02:03Z"
    assert rows[0]["confirmation_actor"] == "sample-reviewer"


def test_export_applies_nested_dot_path_edits_without_mutating_original(tmp_path):
    repository = SQLiteRepository(str(tmp_path / "inspection.sqlite3"))
    repository.initialize()
    repository.create_inspection(
        {
            "inspection_id": "nested-record",
            "profile_id": "IMAGE_VS_IMAGE",
            "mode": "IMAGE_VS_IMAGE",
            "status": "CONFIRMED",
            "result": {
                "extracted_data": {
                    "invoice": {"invoice_number": "SYN-INV-303", "is_tax_invoice": False},
                    "purchase_order": {"purchase_order_number": "SYN-PO-4500303", "approver_signed": False},
                }
            },
            "created_at": "2026-11-27T00:00:00Z",
            "updated_at": "2026-11-27T00:00:00Z",
        }
    )
    for field in ("invoice.is_tax_invoice", "purchase_order.approver_signed"):
        repository.append_audit_event(
            "nested-record",
            {
                "event_type": "field_edited",
                "actor": "sample-reviewer",
                "occurred_at": "2026-11-27T01:02:03Z",
                "details": {"field": field, "original_value": False, "edited_value": True, "reason": "Verified"},
            },
        )
    repository.append_audit_event(
        "nested-record",
        {
            "event_type": "decision",
            "actor": "sample-reviewer",
            "occurred_at": "2026-11-27T01:03:04Z",
            "details": {"decision": "confirmed", "reason": "Checked"},
        },
    )

    rows = list(csv.DictReader(io.StringIO(ExportService(repository).confirmed_csv(), newline="")))

    assert len(rows) == 1
    confirmed_values = json.loads(rows[0]["confirmed_values"])
    assert confirmed_values["invoice"]["is_tax_invoice"] is True
    assert confirmed_values["purchase_order"]["approver_signed"] is True
    stored = repository.get_inspection("nested-record")
    assert stored["result"]["extracted_data"]["invoice"]["is_tax_invoice"] is False
    assert stored["result"]["extracted_data"]["purchase_order"]["approver_signed"] is False
    json_record = ExportService(repository).confirmed_json()["records"][0]
    assert json_record["confirmed_values"]["invoice"]["is_tax_invoice"] is True
    assert json_record["confirmed_values"]["purchase_order"]["approver_signed"] is True


def test_confirmed_json_route_returns_empty_feed_for_fresh_database(tmp_path):
    client = TestClient(create_app(settings=Settings(database_path=str(tmp_path / "inspection.sqlite3"))))

    response = client.get("/api/exports/confirmed.json")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"count": 0, "records": []}


def test_confirmed_json_route_excludes_unconfirmed_staged_records(tmp_path):
    database_path = str(tmp_path / "inspection.sqlite3")
    repository = SQLiteRepository(database_path)
    repository.initialize()
    add_record(repository, "confirmed-record", "CONFIRMED", "Sample Confirmed Requester")
    add_record(repository, "ready-record", "READY_TO_APPROVE", "Sample Ready Requester")
    add_record(repository, "review-record", "NEEDS_REVIEW", "Sample Review Requester")
    client = TestClient(create_app(settings=Settings(database_path=database_path)))

    response = client.get("/api/exports/confirmed.json")
    body = response.json()

    assert response.status_code == 200
    assert body["count"] == 1
    assert [record["inspection_id"] for record in body["records"]] == ["confirmed-record"]
    assert body["records"][0]["confirmation_actor"] == "sample-reviewer"
    assert body["records"][0]["confirmed_values"]["requester"] == "Sample Confirmed Requester"


def test_confirmed_json_after_confirm_reports_edited_values_and_metadata(tmp_path):
    repository = SQLiteRepository(str(tmp_path / "inspection.sqlite3"))
    repository.initialize()
    repository.create_inspection(
        {
            "inspection_id": "confirmed-after-review",
            "profile_id": "IMAGE_TO_RECORD",
            "mode": "IMAGE_TO_RECORD",
            "status": "NEEDS_REVIEW",
            "result": {
                "profile_id": "IMAGE_TO_RECORD",
                "mode": "IMAGE_TO_RECORD",
                "overall_status": "NEEDS_REVIEW",
                "extracted_data": {
                    "date": "2026-11-26",
                    "requester": "Sample Requester",
                    "items": ["Sample Cable"],
                    "quantity": [],
                    "unit": ["pieces"],
                    "signature_present": True,
                },
                "checklist": [],
                "processing_node": "mock-reasoning",
                "latency_sec": 0,
                "field_evidence": {},
            },
            "created_at": "2026-11-26T00:00:00Z",
            "updated_at": "2026-11-26T00:00:00Z",
        }
    )
    review_service = ReviewService(repository, ProfileRegistry())
    review_service.edit("confirmed-after-review", "quantity", [2], "sample-reviewer", "Read quantity from page")
    review_service.recheck("confirmed-after-review", "sample-reviewer")
    review_service.confirm("confirmed-after-review", "sample-reviewer", "confirm", "All values checked")

    payload = ExportService(repository).confirmed_json()

    assert payload["count"] == 1
    record = payload["records"][0]
    assert record["inspection_id"] == "confirmed-after-review"
    assert record["profile_id"] == "IMAGE_TO_RECORD"
    assert record["mode"] == "IMAGE_TO_RECORD"
    assert record["confirmed_values"]["quantity"] == [2]
    assert isinstance(record["confirmed_values"], dict)
    assert record["decision_time"]
    assert record["confirmation_actor"] == "sample-reviewer"
    assert record["confirmation_reason"] == "All values checked"


def test_mock_etl_lists_five_synthetic_purchase_orders(tmp_path):
    client = TestClient(create_app(settings=Settings(database_path=str(tmp_path / "inspection.sqlite3"))))

    response = client.get("/api/mock-etl/purchase-orders")
    body = response.json()

    assert response.status_code == 200
    assert body["count"] == 5
    assert [record["purchase_order_number"] for record in body["purchase_orders"]] == [
        "SYN-PO-4500101",
        "SYN-PO-4500202",
        "SYN-PO-4500303",
        "DEMO-PO-001",
        "DEMO-PO-002",
    ]
    assert {record["source"] for record in body["purchase_orders"]} == {"mock_po_etl"}


def test_mock_etl_returns_one_purchase_order_and_404_for_unknown(tmp_path):
    client = TestClient(create_app(settings=Settings(database_path=str(tmp_path / "inspection.sqlite3"))))

    found = client.get("/api/mock-etl/purchase-orders/SYN-PO-4500101")
    missing = client.get("/api/mock-etl/purchase-orders/SYN-PO-9999999")

    assert found.status_code == 200
    assert found.json()["purchase_order_number"] == "SYN-PO-4500101"
    assert found.json()["total"] == "5350.00"
    assert found.json()["items"][0]["item_code"] == "BUY-MAT-901"
    assert missing.status_code == 404
    assert missing.json() == {"detail": "purchase order not found: SYN-PO-9999999"}
