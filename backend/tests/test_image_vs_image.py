import asyncio
import base64
import json

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from backend.app.main import create_app
from backend.app.repositories import SQLiteRepository
from backend.app.services.image_vs_image import ImageVsImageService
from backend.app.profiles.registry import ProfileRegistry


PNG_BYTES = b"\x89PNG\r\n\x1a\nsynthetic-image"


def make_request(fixture_id="matching", invoice=PNG_BYTES, purchase_order=PNG_BYTES):
    body = json.dumps(
        {
            "fixture_id": fixture_id,
            "invoice_image_base64": base64.b64encode(invoice).decode("ascii"),
            "purchase_order_image_base64": base64.b64encode(purchase_order).decode("ascii"),
        }
    ).encode()
    messages = [{"type": "http.request", "body": body, "more_body": False}]

    async def receive():
        return messages.pop(0)

    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/inspections/image-vs-image",
            "headers": [(b"content-type", b"application/json")],
            "query_string": b"",
            "server": ("testserver", 80),
            "client": ("testclient", 123),
            "scheme": "http",
        },
        receive,
    )


def test_matching_fixture_returns_all_passing_staged_result(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())
    result = service.inspect(PNG_BYTES, PNG_BYTES, "matching")
    stored = SQLiteRepository(str(tmp_path / "inspection.sqlite3")).get_inspection(result["inspection_id"])

    assert result["overall_status"] == "READY_TO_APPROVE"
    assert all(item["status"] == "PASS" for item in result["checklist"])
    assert result["processing_source"] == "mock-ocr"
    assert stored["status"] == "READY_TO_APPROVE"


def test_mismatch_fixture_fails_quantity_and_total_with_reasons(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())

    result = service.inspect(PNG_BYTES, PNG_BYTES, "mismatch")
    checks = {item["rule_name"]: item for item in result["checklist"]}

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert checks["quantity_match"]["status"] == "FAIL"
    assert checks["total_match"]["status"] == "FAIL"
    assert "does not match" in checks["quantity_match"]["reason"]
    assert "does not match" in checks["total_match"]["reason"]


def test_ambiguous_item_is_warning_for_human_review(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())

    result = service.inspect(PNG_BYTES, PNG_BYTES, "ambiguous")
    item_check = next(item for item in result["checklist"] if item["rule_name"] == "item_identity_match")

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert item_check["status"] == "WARNING"
    assert "human review" in item_check["reason"]


def test_unreadable_and_invalid_images_are_rejected_or_need_review(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())

    result = service.inspect(PNG_BYTES, PNG_BYTES, "unreadable")
    assert result["overall_status"] == "NEEDS_REVIEW"
    assert any("missing" in item["reason"] for item in result["checklist"])
    with pytest.raises(ValueError, match="non-empty PNG purchase order"):
        service.inspect(PNG_BYTES, b"not-png", "matching")


def test_route_requires_both_valid_uploads_and_is_registered(tmp_path):
    app = create_app()
    endpoint = next(route.endpoint for route in app.routes if getattr(route, "path", None) == "/api/inspections/image-vs-image")
    result = asyncio.run(endpoint(make_request()))

    assert result["overall_status"] == "READY_TO_APPROVE"
    with pytest.raises(HTTPException) as error:
        asyncio.run(endpoint(make_request(purchase_order=b"")))
    assert error.value.status_code == 400


def test_multi_item_rows_match_regardless_of_order(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())

    result = service.inspect(PNG_BYTES, PNG_BYTES, "multi_matching")
    checks = {item["rule_name"]: item for item in result["checklist"]}

    assert result["overall_status"] == "READY_TO_APPROVE"
    assert checks["item_identity_match"]["status"] == "PASS"
    assert checks["quantity_match"]["status"] == "PASS"
    assert all(item["status"] == "PASS" for item in result["checklist"])


def test_quantity_mismatch_in_non_first_row_fails_with_item_code(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())

    result = service.inspect(PNG_BYTES, PNG_BYTES, "multi_mismatch")
    checks = {item["rule_name"]: item for item in result["checklist"]}

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert checks["item_identity_match"]["status"] == "PASS"
    assert checks["total_match"]["status"] == "PASS"
    assert checks["quantity_match"]["status"] == "FAIL"
    assert "DEMO-ADAPTER-002" in checks["quantity_match"]["reason"]
    assert "does not match" in checks["quantity_match"]["reason"]


def test_extra_item_row_fails_item_identity_check(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())

    result = service.inspect(PNG_BYTES, PNG_BYTES, "multi_extra")
    item_check = next(item for item in result["checklist"] if item["rule_name"] == "item_identity_match")

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert item_check["status"] == "FAIL"
    assert "DEMO-MOUNT-003" in item_check["reason"]
    assert "only in invoice" in item_check["reason"]


def test_missing_item_row_fails_item_identity_check(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())

    result = service.inspect(PNG_BYTES, PNG_BYTES, "multi_missing")
    item_check = next(item for item in result["checklist"] if item["rule_name"] == "item_identity_match")

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert item_check["status"] == "FAIL"
    assert "DEMO-ADAPTER-002" in item_check["reason"]
    assert "only in purchase order" in item_check["reason"]


def test_duplicate_item_codes_require_human_review(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())

    result = service.inspect(PNG_BYTES, PNG_BYTES, "duplicate")
    checks = {item["rule_name"]: item for item in result["checklist"]}

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert checks["item_identity_match"]["status"] == "WARNING"
    assert "Duplicate item code DEMO-CABLE-001" in checks["item_identity_match"]["reason"]
    assert "human review" in checks["item_identity_match"]["reason"]
    assert checks["quantity_match"]["status"] == "WARNING"
