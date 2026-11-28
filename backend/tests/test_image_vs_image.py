import base64
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.contracts import CheckStatus, ProfileDefinition
from backend.app.main import create_app
from backend.app.repositories import SQLiteRepository
from backend.app.services.document_media import create_blank_pdf_bytes
from backend.app.services.image_vs_image import ImageVsImageService
from backend.app.services.synthetic_samples import generate_synthetic_billing_set
from backend.app.profiles.registry import ProfileRegistry


PNG_BYTES = b"\x89PNG\r\n\x1a\nsynthetic-image"
FIXTURE_PATH = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "image_vs_image.json"
PROFILE_FILE_NAMES = ("image_vs_image.json", "image_vs_api.json", "image_to_record.json")
SAMPLE_PROFILE_DIRECTORY = Path(ProfileRegistry().profile_directory)


def copy_profiles(tmp_path):
    target = tmp_path / "profiles"
    target.mkdir()
    for name in PROFILE_FILE_NAMES:
        shutil.copy(SAMPLE_PROFILE_DIRECTORY / name, target / name)
    return target


def profile_client(tmp_path):
    profile_directory = copy_profiles(tmp_path)
    settings = Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        profile_directory=str(profile_directory),
    )
    return TestClient(create_app(settings=settings)), profile_directory


def post_image_vs_image(client, fixture_id="matching", invoice=PNG_BYTES, purchase_order=PNG_BYTES):
    return client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": fixture_id,
            "invoice_image_base64": base64.b64encode(invoice).decode("ascii"),
            "purchase_order_image_base64": base64.b64encode(purchase_order).decode("ascii"),
        },
    )


def post_three_document_inspection(client, fixture_id, files):
    return client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": fixture_id,
            "billing_note_image_base64": base64.b64encode(files["billing_note"]).decode("ascii"),
            "invoice_image_base64": base64.b64encode(files["invoice"]).decode("ascii"),
            "purchase_order_image_base64": base64.b64encode(files["purchase_order"]).decode("ascii"),
        },
    )


def post_etl_inspection(client, fixture_id, files, purchase_order_number=None):
    payload = {
        "fixture_id": fixture_id,
        "billing_note_image_base64": base64.b64encode(files["billing_note"]).decode("ascii"),
        "invoice_image_base64": base64.b64encode(files["invoice"]).decode("ascii"),
    }
    if purchase_order_number is not None:
        payload["purchase_order_number"] = purchase_order_number
    return client.post("/api/inspections/image-vs-image", json=payload)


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


LEGACY_FIXTURES = (
    ("matching", "READY_TO_APPROVE"),
    ("mismatch", "NEEDS_REVIEW"),
    ("ambiguous", "NEEDS_REVIEW"),
    ("unreadable", "NEEDS_REVIEW"),
    ("multi_matching", "READY_TO_APPROVE"),
    ("multi_mismatch", "NEEDS_REVIEW"),
    ("multi_extra", "NEEDS_REVIEW"),
    ("multi_missing", "NEEDS_REVIEW"),
    ("duplicate", "NEEDS_REVIEW"),
)


@pytest.mark.parametrize("fixture_id,expected", LEGACY_FIXTURES)
def test_all_legacy_two_document_fixtures_round_trip_over_http(tmp_path, fixture_id, expected):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))

    response = post_image_vs_image(client, fixture_id)

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == expected
    assert len(body["checklist"]) == 4
    assert body["extracted_data"].get("billing_note") is None


@pytest.mark.parametrize("media_format", ["pdf", "png"])
def test_synthetic_set_1_three_document_billing_set_is_ready(tmp_path, media_format):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))
    files = generate_synthetic_billing_set("synthetic_set_1", media_format)

    response = post_three_document_inspection(client, "synthetic_set_1", files)

    assert response.status_code == 200
    body = response.json()
    checks = {item["rule_name"]: item for item in body["checklist"]}
    assert body["overall_status"] == "READY_TO_APPROVE"
    assert len(body["checklist"]) == 10
    assert all(item["status"] == "PASS" for item in body["checklist"])
    assert checks["item_identity_match"]["status"] == "PASS"
    assert checks["tax_invoice_header_check"]["status"] == "PASS"
    assert checks["po_approver_signature_check"]["status"] == "PASS"
    assert checks["billing_note_signature_check"]["status"] == "PASS"
    assert checks["invoice_signature_check"]["status"] == "PASS"
    assert body["extracted_data"]["billing_note"]["billing_note_number"] == "SYN-BN-101"


@pytest.mark.parametrize("media_format", ["pdf", "png"])
def test_synthetic_set_2_reconciles_discount_and_reversed_rows(tmp_path, media_format):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))
    files = generate_synthetic_billing_set("synthetic_set_2", media_format)

    response = post_three_document_inspection(client, "synthetic_set_2", files)

    assert response.status_code == 200
    body = response.json()
    checks = {item["rule_name"]: item for item in body["checklist"]}
    assert body["overall_status"] == "NEEDS_REVIEW"
    assert checks["item_identity_match"]["status"] == "PASS"
    assert checks["quantity_match"]["status"] == "PASS"
    assert checks["po_approver_signature_check"]["status"] == "PASS"
    assert checks["tax_invoice_header_check"]["status"] == "WARNING"


@pytest.mark.parametrize("media_format", ["pdf", "png"])
def test_synthetic_set_3_flags_tax_header_and_missing_approver(tmp_path, media_format):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))
    files = generate_synthetic_billing_set("synthetic_set_3", media_format)

    response = post_three_document_inspection(client, "synthetic_set_3", files)

    assert response.status_code == 200
    body = response.json()
    checks = {item["rule_name"]: item for item in body["checklist"]}
    statuses = [item["status"] for item in body["checklist"]]
    assert body["overall_status"] == "NEEDS_REVIEW"
    assert len(body["checklist"]) == 10
    assert statuses.count("PASS") == 7
    assert statuses.count("WARNING") == 3
    assert checks["tax_invoice_header_check"]["status"] == "WARNING"
    assert checks["po_approver_signature_check"]["status"] == "WARNING"
    assert checks["billing_note_signature_check"]["status"] == "WARNING"
    assert checks["invoice_signature_check"]["status"] == "PASS"
    for rule_name in (
        "billing_invoice_number_match",
        "billing_total_match",
        "purchase_order_number_match",
        "item_identity_match",
        "quantity_match",
        "total_match",
    ):
        assert checks[rule_name]["status"] == "PASS"


def test_evaluate_extracted_recalculates_four_and_ten_checks_deterministically(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())
    samples = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["samples"]
    two_documents = {
        "invoice": samples["matching_invoice"]["extracted_data"],
        "purchase_order": samples["matching_purchase_order"]["extracted_data"],
    }
    three_documents = {
        "billing_note": samples["synthetic_set_1_billing_note"]["extracted_data"],
        "invoice": samples["synthetic_set_1_invoice"]["extracted_data"],
        "purchase_order": samples["synthetic_set_1_purchase_order"]["extracted_data"],
    }

    first = service.evaluate_extracted(two_documents)
    second = service.evaluate_extracted(two_documents)
    billing = service.evaluate_extracted(three_documents)

    assert [item.rule_name for item in first] == [
        "purchase_order_number_match",
        "item_identity_match",
        "quantity_match",
        "total_match",
    ]
    assert [item.rule_name for item in billing] == [
        "billing_invoice_number_match",
        "billing_total_match",
        "purchase_order_number_match",
        "item_identity_match",
        "quantity_match",
        "total_match",
        "tax_invoice_header_check",
        "po_approver_signature_check",
        "billing_note_signature_check",
        "invoice_signature_check",
    ]
    assert [item.model_dump() for item in first] == [item.model_dump() for item in second]
    assert all(item.status == "PASS" for item in billing)


def test_missing_tax_header_and_approver_flags_stay_warnings(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())
    extracted = {
        "billing_note": {
            "invoice_number": "SYN-INV-900",
            "total": "107.00",
        },
        "invoice": {
            "invoice_number": "SYN-INV-900",
            "purchase_order_number": "SYN-PO-900",
            "items": [{"item_code": "SYN-900", "name": "Sample Item", "quantity": 1, "unit_price": "100.00"}],
            "total": "107.00",
        },
        "purchase_order": {
            "purchase_order_number": "SYN-PO-900",
            "items": [{"item_code": "SYN-900", "name": "Sample Item", "quantity": 1, "unit_price": "100.00"}],
            "total": "107.00",
            "approver_signed": None,
        },
    }

    checks = {item.rule_name: item for item in service.evaluate_extracted(extracted)}

    assert checks["tax_invoice_header_check"].status == "WARNING"
    assert checks["po_approver_signature_check"].status == "WARNING"
    assert checks["billing_note_signature_check"].status == "WARNING"
    assert checks["invoice_signature_check"].status == "WARNING"
    assert checks["item_identity_match"].status == "PASS"


def test_discount_net_price_mismatch_fails_item_identity(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())
    extracted = {
        "billing_note": {"invoice_number": "SYN-INV-901", "total": "450.00"},
        "invoice": {
            "invoice_number": "SYN-INV-901",
            "purchase_order_number": "SYN-PO-901",
            "items": [{"name": "Sample Widget", "quantity": 2, "unit_price": "250.00", "discount_percent": 10, "line_total": "450.00"}],
            "total": "450.00",
            "is_tax_invoice": True,
        },
        "purchase_order": {
            "purchase_order_number": "SYN-PO-901",
            "items": [{"item_code": "SYN-901", "name": "Sample Widget", "quantity": 2, "unit_price": "200.00", "line_total": "400.00"}],
            "total": "450.00",
            "approver_signed": True,
        },
    }

    checks = {item.rule_name: item for item in service.evaluate_extracted(extracted)}

    assert checks["item_identity_match"].status == "FAIL"
    assert "Net unit price does not match" in checks["item_identity_match"].reason
    assert "225" in checks["item_identity_match"].reason
    assert "200" in checks["item_identity_match"].reason


@pytest.mark.parametrize("billing_note", ["", "not-base64!!"])
def test_route_rejects_empty_or_invalid_billing_note_before_staging(tmp_path, billing_note):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))

    response = client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": "synthetic_set_1",
            "billing_note_image_base64": billing_note,
            "invoice_image_base64": base64.b64encode(PNG_BYTES).decode("ascii"),
            "purchase_order_image_base64": base64.b64encode(PNG_BYTES).decode("ascii"),
        },
    )

    assert response.status_code == 400
    assert not Path(settings.database_path).exists()


def test_disabling_focus_rules_via_profile_route_skips_them_and_marks_set_3_ready(tmp_path):
    client, profile_directory = profile_client(tmp_path)
    body = json.loads((profile_directory / "image_vs_image.json").read_text(encoding="utf-8"))
    disabled = {"tax_invoice_header_check", "billing_note_signature_check", "po_approver_signature_check"}
    for rule in body["rules"]:
        if rule["rule_name"] in disabled:
            rule["enabled"] = False

    updated = client.put("/api/profiles/IMAGE_VS_IMAGE", json=body)
    files = generate_synthetic_billing_set("synthetic_set_3", "png")
    response = post_three_document_inspection(client, "synthetic_set_3", files)

    assert updated.status_code == 200
    assert all(rule["enabled"] is False for rule in updated.json()["rules"] if rule["rule_name"] in disabled)
    assert response.status_code == 200
    result = response.json()
    names = [item["rule_name"] for item in result["checklist"]]
    assert result["overall_status"] == "READY_TO_APPROVE"
    assert len(result["checklist"]) == 7
    assert disabled.isdisjoint(names)


def test_disabling_the_composite_rule_suppresses_identity_and_quantity_checks(tmp_path):
    payload = ProfileRegistry().load("IMAGE_VS_IMAGE").model_dump(mode="json")
    for rule in payload["rules"]:
        if rule["rule_name"] == "item_and_quantity_match":
            rule["enabled"] = False
    profile = ProfileDefinition.model_validate(payload)
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())
    samples = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["samples"]
    two_documents = {
        "invoice": samples["matching_invoice"]["extracted_data"],
        "purchase_order": samples["matching_purchase_order"]["extracted_data"],
    }

    checks = {item.rule_name for item in service.evaluate_extracted(two_documents, profile)}

    assert checks == {"purchase_order_number_match", "total_match"}


@pytest.mark.parametrize("purchase_order_number", [None, "  SYN-PO-4500101  "])
def test_synthetic_set_1_resolves_purchase_order_from_mock_etl(tmp_path, purchase_order_number):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))
    files = generate_synthetic_billing_set("synthetic_set_1", "png")

    response = post_etl_inspection(client, "synthetic_set_1", files, purchase_order_number)

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "READY_TO_APPROVE"
    assert body["reference_source"] == "mock_po_etl"
    assert body["reference_status"] == "available"
    assert "+mock-po-etl" in body["processing_node"]
    assert len(body["checklist"]) == 10
    assert all(item["status"] == "PASS" for item in body["checklist"])
    purchase_order = body["extracted_data"]["purchase_order"]
    assert purchase_order["purchase_order_number"] == "SYN-PO-4500101"
    assert purchase_order["items"][0]["item_code"] == "BUY-MAT-901"
    assert purchase_order["approver_signed"] is True


def test_unknown_purchase_order_number_stages_purchase_order_lookup_warning(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))
    files = generate_synthetic_billing_set("synthetic_set_1", "png")

    response = post_etl_inspection(client, "synthetic_set_1", files, "SYN-PO-UNKNOWN")

    assert response.status_code == 200
    body = response.json()
    checks = {item["rule_name"]: item for item in body["checklist"]}
    assert body["overall_status"] == "NEEDS_REVIEW"
    assert body["reference_source"] == "mock_po_etl"
    assert body["reference_status"] == "not_found"
    assert checks["purchase_order_lookup"]["status"] == "WARNING"
    assert "SYN-PO-UNKNOWN" in checks["purchase_order_lookup"]["reason"]
    assert body["extracted_data"]["purchase_order"]["_po_lookup_status"] == "not_found"


def test_missing_purchase_order_image_requires_configured_lookup(tmp_path):
    client, profile_directory = profile_client(tmp_path)
    body = json.loads((profile_directory / "image_vs_image.json").read_text(encoding="utf-8"))
    body["lookup_api"] = []
    updated = client.put("/api/profiles/IMAGE_VS_IMAGE", json=body)
    files = generate_synthetic_billing_set("synthetic_set_1", "png")

    response = post_etl_inspection(client, "synthetic_set_1", files)

    assert updated.status_code == 200
    assert response.status_code == 400
    assert "Mock PO ETL" in response.json()["detail"]


def test_resolve_po_from_etl_returns_a_copy_and_handles_missing_values(tmp_path):
    service = ImageVsImageService(SQLiteRepository(str(tmp_path / "inspection.sqlite3")), ProfileRegistry())

    resolved = service.resolve_po_from_etl("  SYN-PO-4500101 ")
    assert resolved["purchase_order_number"] == "SYN-PO-4500101"
    resolved["items"].clear()
    assert service.resolve_po_from_etl("SYN-PO-4500101")["items"]
    assert service.resolve_po_from_etl("SYN-PO-UNKNOWN") is None
    assert service.resolve_po_from_etl("   ") is None


def test_freight_note_mismatch_traces_the_450_charge_and_briefs_the_risk(tmp_path):
    client, _ = profile_client(tmp_path)
    files = {"billing_note": PNG_BYTES, "invoice": PNG_BYTES, "purchase_order": PNG_BYTES}

    response = post_three_document_inspection(client, "freight_note_mismatch", files)

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "NEEDS_REVIEW"
    assert body["risk_level"] == "HIGH"
    assert len(body["executive_brief_lines"]) == 3
    assert "investigate_root_causes_tool" in [
        step["tool_name"] for step in body["agent_steps"] if step["step_type"] == "tool_call"
    ]
    anomaly = next(item for item in body["anomalies"] if item["code"] == "cross_doc_root_cause")
    assert "450.00" in anomaly["detail"]
    assert anomaly["remediation"]
    total = next(item for item in body["checklist"] if item["rule_name"] == "total_match")
    assert "450.00" in total["reason"]


def test_backdated_invoice_emits_a_chronological_violation(tmp_path):
    client, _ = profile_client(tmp_path)

    response = post_image_vs_image(client, fixture_id="backdated_invoice")

    assert response.status_code == 200
    body = response.json()
    assert body["risk_level"] == "HIGH"
    assert len(body["executive_brief_lines"]) == 3
    anomaly = next(item for item in body["anomalies"] if item["code"] == "chronological_order_violation")
    assert "2026-11-05" in anomaly["detail"]
    assert "2026-11-12" in anomaly["detail"]
    assert anomaly["remediation"]


def abbreviated_items():
    return {
        "invoice": {
            "invoice_number": "SYN-INV-501",
            "purchase_order_number": "SYN-PO-4500501",
            "items": [{"name": "CLNR-IND", "quantity": 2, "unit_price": "250.00", "line_total": "500.00"}],
            "total": "535.00",
        },
        "purchase_order": {
            "purchase_order_number": "SYN-PO-4500501",
            "items": [{"name": "Spray Cleaner Industrial", "quantity": 2, "unit_price": "250.00", "line_total": "500.00"}],
            "total": "535.00",
        },
    }


def test_saved_item_alias_matches_an_abbreviated_invoice_item(tmp_path):
    client, profile_directory = profile_client(tmp_path)
    service = client.app.state.image_vs_image_service
    before = service.evaluate_extracted(abbreviated_items())
    assert next(item for item in before if item.rule_name == "item_identity_match").status == CheckStatus.FAIL

    body = json.loads((profile_directory / "image_vs_image.json").read_text(encoding="utf-8"))
    body["item_aliases"] = {"Spray Cleaner Industrial": ["CLNR-IND"]}
    saved = client.put("/api/profiles/IMAGE_VS_IMAGE", json=body)
    assert saved.status_code == 200

    after = service.evaluate_extracted(abbreviated_items())
    item_check = next(item for item in after if item.rule_name == "item_identity_match")
    quantity_check = next(item for item in after if item.rule_name == "quantity_match")
    assert item_check.status == CheckStatus.PASS
    assert quantity_check.status == CheckStatus.PASS


def test_backdated_invoice_three_document_set_is_complete(tmp_path):
    client, _ = profile_client(tmp_path)
    for set_id in ("freight_note_mismatch", "backdated_invoice"):
        files = generate_synthetic_billing_set(set_id, "png")
        assert set(files) == {"billing_note", "invoice", "purchase_order"}

    files = generate_synthetic_billing_set("backdated_invoice", "png")
    response = post_three_document_inspection(client, "backdated_invoice", files)

    assert response.status_code == 200
    body = response.json()
    assert body["locale"] == "en"
    assert "billing_note" in body["extracted_data"]
    checks = {item["rule_name"]: item for item in body["checklist"]}
    assert checks["billing_invoice_number_match"]["status"] == "PASS"
    assert checks["billing_total_match"]["status"] == "PASS"
    assert checks["total_match"]["status"] == "PASS"
    anomaly = next(item for item in body["anomalies"] if item["code"] == "chronological_order_violation")
    assert "2026-11-05" in anomaly["detail"]
    assert "2026-11-12" in anomaly["detail"]


def test_backdated_invoice_two_document_pair_still_works_without_a_billing_note(tmp_path):
    client, _ = profile_client(tmp_path)

    response = post_image_vs_image(client, fixture_id="backdated_invoice")

    assert response.status_code == 200
    assert "billing_note" not in response.json()["extracted_data"]
