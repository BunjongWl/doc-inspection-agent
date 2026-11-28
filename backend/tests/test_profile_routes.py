import base64
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.contracts import CheckStatus, ProfileDefinition
from backend.app.main import create_app
from backend.app.profiles.registry import ProfileRegistry
from backend.app.repositories import SQLiteRepository
from backend.app.services.agent_engine import InspectionAgentEngine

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
        headers={"Origin": "http://localhost:3098", "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3098"


def test_settings_default_to_the_locked_backend_and_frontend_ports():
    settings = Settings()

    assert settings.backend_host == "127.0.0.1"
    assert settings.backend_port == 8098
    assert settings.frontend_port == 3098
    assert settings.allowed_origins == ("http://localhost:3098", "http://127.0.0.1:3098")


def test_settings_read_port_origin_and_database_overrides(monkeypatch):
    monkeypatch.setenv("BACKEND_HOST", "0.0.0.0")
    monkeypatch.setenv("BACKEND_PORT", "8198")
    monkeypatch.setenv("FRONTEND_PORT", "3198")
    monkeypatch.setenv("DATABASE_PATH", "sample/local.sqlite3")
    monkeypatch.setenv("ALLOWED_ORIGINS", " http://localhost:3198 , http://127.0.0.1:3198 ,")

    settings = Settings()

    assert settings.backend_host == "0.0.0.0"
    assert settings.backend_port == 8198
    assert settings.frontend_port == 3198
    assert settings.database_path == "sample/local.sqlite3"
    assert settings.allowed_origins == ("http://localhost:3198", "http://127.0.0.1:3198")


def test_allowed_origins_follow_the_frontend_port_without_an_override(monkeypatch):
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    monkeypatch.setenv("FRONTEND_PORT", "3198")

    assert Settings().allowed_origins == ("http://localhost:3198", "http://127.0.0.1:3198")


def test_settings_fall_back_when_a_port_override_is_empty(monkeypatch):
    monkeypatch.setenv("BACKEND_PORT", "")
    monkeypatch.setenv("FRONTEND_PORT", "   ")

    settings = Settings()

    assert settings.backend_port == 8098
    assert settings.frontend_port == 3098


def test_settings_reject_a_port_override_that_is_not_a_whole_number(monkeypatch):
    monkeypatch.setenv("BACKEND_PORT", "eighty")

    with pytest.raises(ValueError, match="BACKEND_PORT must be a whole number"):
        Settings()


def test_settings_default_to_mock_providers_without_endpoints(monkeypatch):
    for name in (
        "INSPECTION_PROVIDER_MODE",
        "OCR_API_BASE",
        "OCR_API_KEY",
        "OCR_MODEL",
        "OCR_API_STYLE",
        "AI_API_BASE",
        "AI_API_KEY",
        "AI_MODEL",
        "LLM_API_BASE",
        "LLM_API_KEY",
        "LLM_MODEL",
        "PROVIDER_TIMEOUT_SEC",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = Settings()

    assert settings.provider_mode == "mock"
    assert settings.ocr_api_base == ""
    assert settings.ocr_api_key == ""
    assert settings.ocr_model == ""
    assert settings.ocr_api_style == "auto"
    assert settings.ai_api_base == ""
    assert settings.ai_api_key == ""
    assert settings.ai_model == ""
    assert settings.llm_api_base == ""
    assert settings.llm_api_key == ""
    assert settings.llm_model == ""
    assert settings.provider_timeout_sec == 30.0
    assert settings.resolved_ocr_api_style == "mock"
    assert settings.topology == "mock"


def test_settings_read_provider_overrides_and_reject_bad_values(monkeypatch):
    monkeypatch.setenv("INSPECTION_PROVIDER_MODE", "live")
    monkeypatch.setenv("OCR_API_BASE", "https://vision.example/v1")
    monkeypatch.setenv("OCR_API_KEY", "sample-key")
    monkeypatch.setenv("OCR_MODEL", "sample-vision-model")
    monkeypatch.setenv("LLM_API_BASE", "https://reasoning.example/v1")
    monkeypatch.setenv("LLM_API_KEY", "sample-key")
    monkeypatch.setenv("LLM_MODEL", "sample-reasoning-model")
    monkeypatch.setenv("PROVIDER_TIMEOUT_SEC", "12.5")

    settings = Settings()

    assert settings.provider_mode == "live"
    assert settings.ocr_api_base == "https://vision.example/v1"
    assert settings.ocr_model == "sample-vision-model"
    assert settings.llm_api_base == "https://reasoning.example/v1"
    assert settings.llm_model == "sample-reasoning-model"
    assert settings.provider_timeout_sec == 12.5

    monkeypatch.setenv("INSPECTION_PROVIDER_MODE", "invalid")
    with pytest.raises(ValueError, match="INSPECTION_PROVIDER_MODE must be one of"):
        Settings()

    monkeypatch.setenv("INSPECTION_PROVIDER_MODE", "live")
    for invalid_timeout in ("0", "-5"):
        monkeypatch.setenv("PROVIDER_TIMEOUT_SEC", invalid_timeout)
        with pytest.raises(ValueError, match="PROVIDER_TIMEOUT_SEC must be a positive number"):
            Settings()


def test_settings_read_ocr_api_style_case_insensitively_and_reject_unknown_values(monkeypatch):
    monkeypatch.setenv("OCR_API_STYLE", "Ollama_Markdown")
    assert Settings().ocr_api_style == "ollama_markdown"

    monkeypatch.setenv("OCR_API_STYLE", "openai")
    assert Settings().ocr_api_style == "openai"

    monkeypatch.setenv("OCR_API_STYLE", "   ")
    assert Settings().ocr_api_style == "auto"

    monkeypatch.setenv("OCR_API_STYLE", "typhoon")
    with pytest.raises(ValueError, match="OCR_API_STYLE must be one of"):
        Settings()


PROVIDER_ENV_NAMES = (
    "INSPECTION_PROVIDER_MODE",
    "OCR_API_BASE",
    "OCR_API_KEY",
    "OCR_MODEL",
    "OCR_API_STYLE",
    "AI_API_BASE",
    "AI_API_KEY",
    "AI_MODEL",
    "LLM_API_BASE",
    "LLM_API_KEY",
    "LLM_MODEL",
)


def clear_provider_environment(monkeypatch):
    for name in PROVIDER_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def isolated_provider_environment(monkeypatch):
    clear_provider_environment(monkeypatch)


def test_settings_unified_ai_fallbacks_resolve_a_single_model_topology(monkeypatch):
    clear_provider_environment(monkeypatch)
    monkeypatch.setenv("INSPECTION_PROVIDER_MODE", "live")
    monkeypatch.setenv("AI_API_BASE", "https://single.example/v1")
    monkeypatch.setenv("AI_API_KEY", "sample-key")
    monkeypatch.setenv("AI_MODEL", "sample-vision-model")

    settings = Settings()

    assert settings.effective_ocr_api_base == "https://single.example/v1"
    assert settings.effective_ocr_api_key == "sample-key"
    assert settings.effective_ocr_model == "sample-vision-model"
    assert settings.effective_llm_api_base == "https://single.example/v1"
    assert settings.effective_llm_api_key == "sample-key"
    assert settings.effective_llm_model == "sample-vision-model"
    assert settings.resolved_ocr_api_style == "openai"
    assert settings.topology == "single_model"


def test_settings_resolve_openai_markdown_from_cloud_and_markdown_models(monkeypatch):
    clear_provider_environment(monkeypatch)
    monkeypatch.setenv("INSPECTION_PROVIDER_MODE", "live")
    monkeypatch.setenv("OCR_API_BASE", "https://api.opentyphoon.ai/v1")
    monkeypatch.setenv("OCR_API_KEY", "sample-key")
    monkeypatch.setenv("OCR_MODEL", "vendor/typhoon-ocr")
    assert Settings().resolved_ocr_api_style == "openai_markdown"

    monkeypatch.setenv("OCR_API_BASE", "https://ocr.example/v1")
    monkeypatch.setenv("OCR_MODEL", "vendor/ocr-markdown-v1")
    assert Settings().resolved_ocr_api_style == "openai_markdown"

    monkeypatch.setenv("OCR_MODEL", "vendor/typhoon-ocr-mini")
    assert Settings().resolved_ocr_api_style == "openai_markdown"

    monkeypatch.setenv("OCR_MODEL", "sample-vision-model")
    assert Settings().resolved_ocr_api_style == "openai"


def test_settings_keep_scb10x_and_keyless_typhoon_models_on_ollama_markdown(monkeypatch):
    clear_provider_environment(monkeypatch)
    monkeypatch.setenv("INSPECTION_PROVIDER_MODE", "live")
    monkeypatch.setenv("OCR_API_BASE", "https://vision.example/v1")
    monkeypatch.setenv("OCR_API_KEY", "sample-key")
    monkeypatch.setenv("OCR_MODEL", "scb10x/typhoon-ocr1.5-3b")
    assert Settings().resolved_ocr_api_style == "ollama_markdown"

    monkeypatch.setenv("OCR_MODEL", "vendor/typhoon-ocr")
    monkeypatch.setenv("OCR_API_KEY", "")
    assert Settings().resolved_ocr_api_style == "ollama_markdown"

    monkeypatch.setenv("OCR_API_KEY", "sample-key")
    monkeypatch.setenv("OCR_API_BASE", "http://ollama.example:11434")
    assert Settings().resolved_ocr_api_style == "ollama_markdown"

    monkeypatch.setenv("OCR_API_STYLE", "openai_markdown")
    assert Settings().resolved_ocr_api_style == "openai_markdown"


def test_settings_never_reuse_a_markdown_ocr_model_for_reasoning(monkeypatch):
    clear_provider_environment(monkeypatch)
    monkeypatch.setenv("INSPECTION_PROVIDER_MODE", "live")
    monkeypatch.setenv("OCR_API_BASE", "https://vision.example/v1")
    monkeypatch.setenv("OCR_API_KEY", "sample-key")
    monkeypatch.setenv("OCR_MODEL", "scb10x/typhoon-ocr1.5-3b")

    settings = Settings()

    assert settings.effective_llm_api_base == ""
    assert settings.effective_llm_model == ""
    assert settings.topology == "ocr_only"


def test_settings_report_every_topology_shape(monkeypatch):
    clear_provider_environment(monkeypatch)
    monkeypatch.setenv("INSPECTION_PROVIDER_MODE", "live")
    assert Settings().topology == "unconfigured"

    monkeypatch.setenv("LLM_API_BASE", "https://reasoning.example/v1")
    monkeypatch.setenv("LLM_MODEL", "sample-reasoning-model")
    assert Settings().topology == "llm_only"

    monkeypatch.setenv("OCR_API_BASE", "https://vision.example/v1")
    monkeypatch.setenv("OCR_MODEL", "sample-vision-model")
    assert Settings().topology == "split_ocr_llm"

    monkeypatch.setenv("OCR_API_BASE", "https://reasoning.example/v1")
    monkeypatch.setenv("OCR_MODEL", "sample-reasoning-model")
    assert Settings().topology == "single_model"

    monkeypatch.setenv("INSPECTION_PROVIDER_MODE", "mock")
    assert Settings().topology == "mock"


PNG_BYTES = b"\x89PNG\r\n\x1a\nsynthetic-image"


def stage_matching(inspection_client):
    return inspection_client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": "matching",
            "invoice_image_base64": base64.b64encode(PNG_BYTES).decode("ascii"),
            "purchase_order_image_base64": base64.b64encode(PNG_BYTES).decode("ascii"),
        },
    )


def test_synthesize_returns_a_validated_draft_and_leaves_the_file_unchanged(
    tmp_path, client, profile_directory
):
    target_path = profile_directory / "image_to_record.json"
    original = target_path.read_bytes()

    response = client.post(
        "/api/profiles/IMAGE_TO_RECORD/synthesize",
        json={
            "prompt": "Travel and toll receipts must be attached; reject weekend dates and cap the total at 2,000 THB.",
            "locale": "en",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["profile_id"] == "IMAGE_TO_RECORD"
    assert body["source"] == "deterministic"
    assert body["applied_changes"]
    draft = ProfileDefinition.model_validate(body["draft_profile"])
    assert draft.profile_id.value == "IMAGE_TO_RECORD"
    assert draft.mode.value == "IMAGE_TO_RECORD"
    assert draft.ai_policies
    assert target_path.read_bytes() == original
    engine = InspectionAgentEngine(SQLiteRepository(str(tmp_path / "inspection.sqlite3")))
    items = engine.evaluate_policies(draft, {"date": "2026-11-28", "total": "2500.00"})
    assert any(item.status == CheckStatus.FAIL for item in items)
    passing = engine.evaluate_policies(draft, {"date": "2026-11-27", "total": "1900.00"})
    assert all(item.status == CheckStatus.PASS for item in passing)


def test_synthesize_rejects_a_blank_prompt_an_unsupported_locale_and_an_unknown_profile(client):
    assert client.post("/api/profiles/IMAGE_TO_RECORD/synthesize", json={"prompt": "   "}).status_code == 422
    assert (
        client.post(
            "/api/profiles/IMAGE_TO_RECORD/synthesize",
            json={"prompt": "cap the total at 2,000 THB", "locale": "fr"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/profiles/MISSING_PROFILE/synthesize",
            json={"prompt": "cap the total at 2,000 THB"},
        ).status_code
        == 404
    )


def test_learn_corrections_aggregates_field_edits_and_suggests_an_item_alias(client):
    staged = stage_matching(client)
    assert staged.status_code == 200
    inspection_id = staged.json()["inspection_id"]
    edited_items = [{"item_code": "DEMO-CABLE-001", "name": "Sample Cable Industrial", "quantity": 2}]
    for _ in range(2):
        response = client.patch(
            f"/api/inspections/{inspection_id}/fields",
            json={"field": "invoice.items", "value": edited_items, "actor": "reviewer", "reason": "vendor naming"},
        )
        assert response.status_code == 200

    learned = client.get("/api/profiles/IMAGE_VS_IMAGE/learn-corrections?locale=en")

    assert learned.status_code == 200
    body = learned.json()
    assert body["total_field_edits"] == 2
    assert body["edit_patterns"][0]["count"] == 2
    suggestion = next(item for item in body["suggestions"] if item["kind"] == "item_alias")
    assert suggestion["canonical_item"] == "Sample Cable Industrial"
    assert suggestion["alias_value"] == "Sample Cable"
    assert suggestion["reason"]
    assert body["summary"]


def test_learn_corrections_on_a_cold_database_returns_empty_lists(client):
    response = client.get("/api/profiles/IMAGE_VS_IMAGE/learn-corrections?locale=th")

    assert response.status_code == 200
    body = response.json()
    assert body["total_field_edits"] == 0
    assert body["edit_patterns"] == []
    assert body["suggestions"] == []
    assert body["summary"]
    assert client.get("/api/profiles/IMAGE_VS_IMAGE/learn-corrections?locale=fr").status_code == 422


def test_synthesize_and_learn_corrections_in_thai_avoid_english_templates(client):
    response = client.post(
        "/api/profiles/IMAGE_TO_RECORD/synthesize",
        json={
            "prompt": "Travel and toll receipts must be attached; reject weekend dates and cap the total at 2,000 THB.",
            "locale": "th",
        },
    )

    assert response.status_code == 200
    body = response.json()
    policies = body["draft_profile"]["ai_policies"]
    assert any("\u0e00" <= character <= "\u0e7f" for character in " ".join(policies))
    serialized = json.dumps(body, ensure_ascii=False)
    assert "Any document total must not exceed" not in serialized
    assert "No weekend submission" not in serialized
    draft = ProfileDefinition.model_validate(body["draft_profile"])
    engine = InspectionAgentEngine(SQLiteRepository(str(client.app.state.settings.database_path)))
    failing = engine.evaluate_policies(draft, {"date": "2026-11-28", "total": "2500.00"}, locale="th")
    assert any(item.status == CheckStatus.FAIL for item in failing)
    assert all(any("\u0e00" <= character <= "\u0e7f" for character in item.reason) for item in failing)

    staged = stage_matching(client)
    inspection_id = staged.json()["inspection_id"]
    edited_items = [{"item_code": "DEMO-CABLE-001", "name": "Sample Cable Industrial", "quantity": 2}]
    for _ in range(2):
        edited = client.patch(
            f"/api/inspections/{inspection_id}/fields",
            json={"field": "invoice.items", "value": edited_items, "actor": "reviewer", "reason": "vendor naming"},
        )
        assert edited.status_code == 200
    learned = client.get("/api/profiles/IMAGE_VS_IMAGE/learn-corrections?locale=th")

    assert learned.status_code == 200
    learned_body = learned.json()
    suggestions = learned_body["suggestions"]
    assert suggestions
    assert all(any("\u0e00" <= character <= "\u0e7f" for character in item["title"]) for item in suggestions)
    assert all(any("\u0e00" <= character <= "\u0e7f" for character in item["reason"]) for item in suggestions)
    assert "correction(s) changed" not in json.dumps(learned_body, ensure_ascii=False)
