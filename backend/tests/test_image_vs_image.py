import base64

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.repositories import SQLiteRepository
from backend.app.services.document_media import create_blank_pdf_bytes
from backend.app.services.image_vs_image import ImageVsImageService
from backend.app.profiles.registry import ProfileRegistry


PNG_BYTES = b"\x89PNG\r\n\x1a\nsynthetic-image"


def post_image_vs_image(client, fixture_id="matching", invoice=PNG_BYTES, purchase_order=PNG_BYTES):
    return client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": fixture_id,
            "invoice_image_base64": base64.b64encode(invoice).decode("ascii"),
            "purchase_order_image_base64": base64.b64encode(purchase_order).decode("ascii"),
        },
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
    with pytest.raises(ValueError, match="non-empty PNG or PDF purchase order image"):
        service.inspect(PNG_BYTES, b"not-png", "matching")


def test_route_requires_both_valid_uploads_and_is_registered(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))

    response = post_image_vs_image(client)

    assert response.status_code == 200
    body = response.json()
    assert body["profile_id"] == "IMAGE_VS_IMAGE"
    assert body["mode"] == "IMAGE_VS_IMAGE"
    assert body["overall_status"] == "READY_TO_APPROVE"
    assert body["processing_source"] == "mock-ocr"
    assert all(item["status"] == "PASS" for item in body["checklist"])
    repository = SQLiteRepository(settings.database_path)
    stored = repository.get_inspection(body["inspection_id"])
    assert stored["status"] == "READY_TO_APPROVE"
    assert stored["result"]["overall_status"] == "READY_TO_APPROVE"
    assert repository.list_audit_events(body["inspection_id"]) == []

    rejected = post_image_vs_image(client, purchase_order=b"not-png")

    assert rejected.status_code == 400
    assert "purchase order" in rejected.json()["detail"]


def test_pdf_documents_are_accepted_in_place_of_png(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())
    pdf_bytes = create_blank_pdf_bytes()

    result = service.inspect(pdf_bytes, pdf_bytes, "matching")

    assert result["overall_status"] == "READY_TO_APPROVE"
    assert all(item["status"] == "PASS" for item in result["checklist"])


def test_route_accepts_base64_pdf_and_rejects_corrupt_pdf(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))
    pdf_bytes = create_blank_pdf_bytes()

    accepted = post_image_vs_image(client, invoice=pdf_bytes, purchase_order=pdf_bytes)
    rejected = post_image_vs_image(client, invoice=b"%PDF-1.7\ncorrupt", purchase_order=pdf_bytes)

    assert accepted.status_code == 200
    assert accepted.json()["processing_source"] == "mock-ocr"
    assert rejected.status_code == 400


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
