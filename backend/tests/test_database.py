import sqlite3

import pytest

from backend.app.repositories import SQLiteRepository


def test_staged_inspection_can_be_created_and_retrieved(tmp_path):
    database_path = tmp_path / "inspection.sqlite3"
    repository = SQLiteRepository(str(database_path))
    repository.initialize()
    record = {
        "inspection_id": "demo-inspection-001",
        "profile_id": "IMAGE_TO_RECORD",
        "mode": "IMAGE_TO_RECORD",
        "status": "NEEDS_REVIEW",
        "result": {"extracted_data": {"requester": "Sample User"}},
        "created_at": "2026-11-26T00:00:00Z",
        "updated_at": "2026-11-26T00:00:00Z",
    }

    repository.create_inspection(record)

    assert repository.get_inspection("demo-inspection-001") == record


def test_audit_events_are_append_only_and_returned_in_insertion_order(tmp_path):
    repository = SQLiteRepository(str(tmp_path / "inspection.sqlite3"))
    repository.initialize()
    repository.create_inspection(
        {
            "inspection_id": "demo-inspection-002",
            "profile_id": "IMAGE_TO_RECORD",
            "mode": "IMAGE_TO_RECORD",
            "status": "NEEDS_REVIEW",
            "result": {},
            "created_at": "2026-11-26T00:00:00Z",
            "updated_at": "2026-11-26T00:00:00Z",
        }
    )
    first_event = {
        "event_type": "field_edited",
        "actor": "demo-reviewer",
        "occurred_at": "2026-11-26T00:01:00Z",
        "details": {"field": "quantity", "old_value": "1", "new_value": "2"},
    }
    second_event = {
        "event_type": "confirmed",
        "actor": "demo-reviewer",
        "occurred_at": "2026-11-26T00:02:00Z",
        "details": {"decision": "confirm", "reason": "Values checked"},
    }

    first_id = repository.append_audit_event("demo-inspection-002", first_event)
    second_id = repository.append_audit_event("demo-inspection-002", second_event)

    events = repository.list_audit_events("demo-inspection-002")
    assert [event["event_id"] for event in events] == [first_id, second_id]
    assert [event["event_type"] for event in events] == ["field_edited", "confirmed"]
    assert events[0]["details"] == first_event["details"]


def test_missing_database_parent_is_not_created(tmp_path):
    parent = tmp_path / "not-created"
    repository = SQLiteRepository(str(parent / "inspection.sqlite3"))

    with pytest.raises(FileNotFoundError):
        repository.initialize()

    assert not parent.exists()


def test_malformed_stored_json_raises_data_error(tmp_path):
    database_path = tmp_path / "inspection.sqlite3"
    repository = SQLiteRepository(str(database_path))
    repository.initialize()
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO inspections VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                "bad-json",
                "IMAGE_TO_RECORD",
                "IMAGE_TO_RECORD",
                "NEEDS_REVIEW",
                "{invalid",
                "2026-11-26T00:00:00Z",
                "2026-11-26T00:00:00Z",
            ),
        )

    with pytest.raises(ValueError, match="stored inspection result is invalid JSON"):
        repository.get_inspection("bad-json")
