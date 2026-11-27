import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.contracts import ProfileDefinition
from backend.app.main import create_app
from backend.app.profiles.registry import ProfileRegistry

PROFILE_FILE_NAMES = ("image_vs_image.json", "image_vs_api.json", "image_to_record.json")
PROFILE_ORDER = ("IMAGE_VS_IMAGE", "IMAGE_VS_API", "IMAGE_TO_RECORD")
SAMPLE_PROFILE_DIRECTORY = Path(ProfileRegistry().profile_directory)


@pytest.fixture
def profile_directory(tmp_path):
    target = tmp_path / "profiles"
    target.mkdir()
    for file_name in PROFILE_FILE_NAMES:
        shutil.copy(SAMPLE_PROFILE_DIRECTORY / file_name, target / file_name)
    return target


@pytest.fixture
def client(tmp_path, profile_directory):
    settings = Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        profile_directory=str(profile_directory),
    )
    return TestClient(create_app(settings=settings))


def read_profile(profile_directory, file_name):
    return json.loads((profile_directory / file_name).read_text(encoding="utf-8"))


def test_list_profiles_returns_all_three_validated_profiles(client):
    response = client.get("/api/profiles")

    assert response.status_code == 200
    profiles = response.json()
    assert [profile["profile_id"] for profile in profiles] == list(PROFILE_ORDER)
    for profile in profiles:
        validated = ProfileDefinition.model_validate(profile)
        assert validated.profile_id.value == validated.mode.value


def test_get_profile_returns_one_profile(client):
    response = client.get("/api/profiles/IMAGE_TO_RECORD")

    assert response.status_code == 200
    profile = response.json()
    assert profile["profile_id"] == "IMAGE_TO_RECORD"
    assert profile["action_label"] == "Review material request"


def test_update_profile_persists_a_validated_change(client, profile_directory):
    body = read_profile(profile_directory, "image_to_record.json")
    body["action_label"] = "Confirm material request"
    body["warning_conditions"] = ["signature_unclear"]

    response = client.put("/api/profiles/IMAGE_TO_RECORD", json=body)

    assert response.status_code == 200
    assert response.json()["action_label"] == "Confirm material request"
    saved = read_profile(profile_directory, "image_to_record.json")
    assert saved["action_label"] == "Confirm material request"
    assert saved["warning_conditions"] == ["signature_unclear"]
    detail = client.get("/api/profiles/IMAGE_TO_RECORD")
    assert detail.status_code == 200
    assert detail.json()["action_label"] == "Confirm material request"
    service = client.app.state.image_to_record_service
    assert service.profile_registry.load("IMAGE_TO_RECORD").action_label == "Confirm material request"


def test_update_rejects_a_body_profile_id_that_differs_from_the_path(client, profile_directory):
    target_path = profile_directory / "image_vs_image.json"
    original = target_path.read_bytes()
    body = read_profile(profile_directory, "image_to_record.json")

    response = client.put("/api/profiles/IMAGE_VS_IMAGE", json=body)

    assert response.status_code == 422
    assert "must match the path profile_id" in response.json()["detail"]
    assert target_path.read_bytes() == original


def test_update_rejects_profile_id_and_mode_that_disagree(client, profile_directory):
    target_path = profile_directory / "image_to_record.json"
    original = target_path.read_bytes()
    body = read_profile(profile_directory, "image_to_record.json")
    body["mode"] = "IMAGE_VS_IMAGE"

    response = client.put("/api/profiles/IMAGE_TO_RECORD", json=body)

    assert response.status_code == 422
    assert "profile_id and mode" in response.json()["detail"]
    assert target_path.read_bytes() == original


def test_update_rejects_duplicate_fields(client, profile_directory):
    target_path = profile_directory / "image_to_record.json"
    original = target_path.read_bytes()
    body = read_profile(profile_directory, "image_to_record.json")
    body["fields"] = body["fields"] + ["date"]

    response = client.put("/api/profiles/IMAGE_TO_RECORD", json=body)

    assert response.status_code == 422
    assert "duplicate field" in response.json()["detail"]
    assert target_path.read_bytes() == original


def test_update_rejects_empty_fields(client, profile_directory):
    target_path = profile_directory / "image_to_record.json"
    original = target_path.read_bytes()
    body = read_profile(profile_directory, "image_to_record.json")
    body["fields"] = []

    response = client.put("/api/profiles/IMAGE_TO_RECORD", json=body)

    assert response.status_code == 422
    assert "fields" in response.json()["detail"]
    assert target_path.read_bytes() == original


def test_unknown_profile_id_is_rejected_without_creating_a_file(client, profile_directory):
    files_before = sorted(path.name for path in profile_directory.iterdir())
    body = read_profile(profile_directory, "image_to_record.json")
    body["profile_id"] = "UNKNOWN"
    body["mode"] = "UNKNOWN"

    detail_response = client.get("/api/profiles/UNKNOWN")
    update_response = client.put("/api/profiles/UNKNOWN", json=body)

    assert detail_response.status_code == 404
    assert "unknown profile_id" in detail_response.json()["detail"]
    assert update_response.status_code == 404
    assert sorted(path.name for path in profile_directory.iterdir()) == files_before


def test_cors_preflight_allows_the_local_frontend_origin(client):
    response = client.options(
        "/api/profiles",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
