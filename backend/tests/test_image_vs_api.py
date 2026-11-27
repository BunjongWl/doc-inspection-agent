import base64
import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.profiles.registry import ProfileRegistry
from backend.app.repositories import SQLiteRepository
from backend.app.services.document_media import create_blank_pdf_bytes
from backend.app.services.image_vs_api import ImageVsAPIService


PNG_BYTES = b"\x89PNG\r\n\x1a\nsynthetic-return-form"


def service_for(tmp_path, reference_provider=None):
    return ImageVsAPIService(
        SQLiteRepository(str(tmp_path / "inspection.sqlite3")),
        ProfileRegistry(),
        reference_provider=reference_provider,
    )


def test_matching_fixture_passes_and_labels_reference_as_mock(tmp_path):
    result = service_for(tmp_path).inspect(PNG_BYTES, "DEMO-CONTRACT-001")

    assert result["overall_status"] == "READY_TO_APPROVE"
    assert all(item["status"] == "PASS" for item in result["checklist"])
    assert result["reference_source"] == "mock_reference"
    assert result["processing_source"] == "mock-ocr"


def test_quantity_mismatch_fails_with_reason(tmp_path):
    result = service_for(tmp_path).inspect(PNG_BYTES, "DEMO-CONTRACT-001", "quantity_mismatch")
    quantity_check = next(item for item in result["checklist"] if item["rule_name"] == "returned_quantity_match")

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert quantity_check["status"] == "FAIL"
    assert "does not match mock reference" in quantity_check["reason"]


def test_unknown_contract_returns_warning_and_needs_review(tmp_path):
    result = service_for(tmp_path).inspect(PNG_BYTES, "DEMO-CONTRACT-UNKNOWN")

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert result["reference_status"] == "not_found"
    assert all(item["status"] == "WARNING" for item in result["checklist"])
    assert all("not found" in item["reason"] for item in result["checklist"])


def test_unavailable_provider_returns_reviewable_warnings(tmp_path):
    result = service_for(tmp_path).inspect(PNG_BYTES, "DEMO-API-UNAVAILABLE")

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert result["reference_status"] == "unavailable"
    assert all(item["status"] == "WARNING" for item in result["checklist"])
    assert all("unavailable" in item["reason"] for item in result["checklist"])


def test_missing_contract_does_not_call_reference_provider(tmp_path):
    class MustNotLookup:
        def lookup(self, contract_no):
            raise AssertionError("empty contract lookup was attempted")

    result = service_for(tmp_path, MustNotLookup()).inspect(PNG_BYTES, None, "missing_contract")

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert result["reference_status"] == "missing_contract_reference"
    assert all("lookup was not attempted" in item["reason"] for item in result["checklist"])


def test_provider_exception_is_converted_to_reviewable_warning(tmp_path):
    class BrokenProvider:
        def lookup(self, contract_no):
            raise RuntimeError("synthetic provider outage")

    result = service_for(tmp_path, BrokenProvider()).inspect(PNG_BYTES, "DEMO-CONTRACT-001")

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert all(item["status"] == "WARNING" for item in result["checklist"])
    assert all("provider is unavailable" in item["reason"] for item in result["checklist"])


def test_pdf_return_form_is_accepted_in_place_of_png(tmp_path):
    result = service_for(tmp_path).inspect(create_blank_pdf_bytes(), "DEMO-CONTRACT-001")

    assert result["overall_status"] == "READY_TO_APPROVE"
    assert result["reference_status"] == "available"


def test_route_accepts_base64_pdf_and_rejects_corrupt_pdf(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))
    payload = {
        "fixture_id": "matching",
        "contract_no": "DEMO-CONTRACT-001",
    }

    accepted = client.post(
        "/api/inspections/image-vs-api",
        json={**payload, "image_base64": base64.b64encode(create_blank_pdf_bytes()).decode("ascii")},
    )
    rejected = client.post(
        "/api/inspections/image-vs-api",
        json={**payload, "image_base64": base64.b64encode(b"%PDF-1.7\ncorrupt").decode("ascii")},
    )

    assert accepted.status_code == 200
    assert accepted.json()["overall_status"] == "READY_TO_APPROVE"
    assert rejected.status_code == 400


def test_route_returns_staged_reviewable_result_and_rejects_non_png(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))

    response = client.post(
        "/api/inspections/image-vs-api",
        json={
            "fixture_id": "matching",
            "contract_no": "DEMO-CONTRACT-001",
            "image_base64": base64.b64encode(PNG_BYTES).decode("ascii"),
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["profile_id"] == "IMAGE_VS_API"
    assert body["reference_source"] == "mock_reference"
    assert body["reference_status"] == "available"
    assert body["overall_status"] == "READY_TO_APPROVE"
    assert all(item["status"] == "PASS" for item in body["checklist"])
    repository = SQLiteRepository(settings.database_path)
    stored = repository.get_inspection(body["inspection_id"])
    assert stored["status"] == "READY_TO_APPROVE"
    assert repository.list_audit_events(body["inspection_id"]) == []

    rejected = client.post(
        "/api/inspections/image-vs-api",
        json={
            "fixture_id": "matching",
            "contract_no": "DEMO-CONTRACT-001",
            "image_base64": base64.b64encode(b"not-png").decode("ascii"),
        },
    )

    assert rejected.status_code == 400
    assert "PNG" in rejected.json()["detail"]


def test_disabling_returned_quantity_focus_rule_skips_the_check(tmp_path):
    profile_directory = tmp_path / "profiles"
    profile_directory.mkdir()
    target = profile_directory / "image_vs_api.json"
    shutil.copy(Path(ProfileRegistry().profile_directory) / "image_vs_api.json", target)
    payload = json.loads(target.read_text(encoding="utf-8"))
    for rule in payload["rules"]:
        if rule["rule_name"] == "returned_quantity_match":
            rule["enabled"] = False
    target.write_text(json.dumps(payload), encoding="utf-8")
    settings = Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        profile_directory=str(profile_directory),
    )
    client = TestClient(create_app(settings=settings))

    response = client.post(
        "/api/inspections/image-vs-api",
        json={
            "fixture_id": "quantity_mismatch",
            "contract_no": "DEMO-CONTRACT-001",
            "image_base64": base64.b64encode(PNG_BYTES).decode("ascii"),
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "READY_TO_APPROVE"
    assert [item["rule_name"] for item in body["checklist"]] == ["asset_id_match"]
