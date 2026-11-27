import csv
import io
import json

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.repositories import SQLiteRepository
from backend.app.services.export import CSV_HEADERS, ExportService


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
