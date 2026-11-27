import base64
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.services.document_media import create_blank_pdf_bytes

PROVIDER_ENV_NAMES = (
    "INSPECTION_PROVIDER_MODE",
    "OCR_API_BASE",
    "OCR_API_KEY",
    "OCR_MODEL",
    "LLM_API_BASE",
    "LLM_API_KEY",
    "LLM_MODEL",
    "PROVIDER_TIMEOUT_SEC",
)

INVOICE_DATA = {
    "invoice_number": "INV-001",
    "purchase_order_number": "PO-001",
    "total": 1070,
    "is_tax_invoice": True,
    "items": [
        {
            "item_code": "A-1",
            "name": "Synthetic widget",
            "quantity": 2,
            "unit": "pcs",
            "unit_price": 535,
            "discount_percent": 0,
            "line_total": 1070,
        }
    ],
}

PURCHASE_ORDER_DATA = {
    "purchase_order_number": "PO-001",
    "total": 1070,
    "approver_signed": True,
    "items": [
        {
            "item_code": "A-1",
            "name": "Synthetic widget",
            "quantity": 2,
            "unit": "pcs",
            "unit_price": 535,
            "discount_percent": 0,
            "line_total": 1070,
        }
    ],
}

BILLING_NOTE_DATA = {"invoice_number": "INV-001", "total": 1070}

RECORD_DATA = {
    "date": "2026-11-27",
    "requester": "Sample Requester",
    "items": ["Synthetic widget"],
    "quantity": 2,
    "unit": "pcs",
    "signature_present": True,
}

REFERENCE_DATA = {
    "contract_no": "DEMO-CONTRACT-001",
    "asset_id": "DEMO-ASSET-001",
    "returned_quantity": 1,
}


@pytest.fixture(autouse=True)
def clear_provider_environment(monkeypatch):
    for name in PROVIDER_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def chat_response(payload):
    content = "```json\n" + json.dumps(payload) + "\n```"
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}]},
    )


def structured_handler(request):
    body = json.loads(request.content)
    user_content = body["messages"][-1]["content"]
    if isinstance(user_content, str):
        return chat_response(
            {
                "overall_status": "READY_TO_APPROVE",
                "checklist": [
                    {
                        "rule_name": "record_complete",
                        "doc_1_value": None,
                        "reference_value": None,
                        "status": "PASS",
                        "reason": "Every required value is present",
                    }
                ],
            }
        )
    prompt = user_content[0]["text"]
    if "role is billing_note" in prompt:
        return chat_response(BILLING_NOTE_DATA)
    if "role is purchase_order" in prompt:
        return chat_response(PURCHASE_ORDER_DATA)
    if "role is invoice" in prompt:
        return chat_response(INVOICE_DATA)
    if "requester" in prompt:
        return chat_response(RECORD_DATA)
    return chat_response(REFERENCE_DATA)


def live_settings(tmp_path, base=""):
    return Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        provider_mode="live",
        ocr_api_base=f"{base}vision.example/v1" if base else "",
        ocr_api_key="sample-ocr-key",
        ocr_model="sample-vision-model" if base else "",
        llm_api_base=f"{base}reasoning.example/v1" if base else "",
        llm_api_key="sample-llm-key",
        llm_model="sample-reasoning-model" if base else "",
        provider_timeout_sec=10.0,
    )


def app_with_transport(tmp_path, transport):
    app = create_app(settings=live_settings(tmp_path, base="https://"))
    app.state.image_vs_image_service.ocr_provider.transport = transport
    app.state.image_to_record_service.ocr_provider.transport = transport
    app.state.image_to_record_service.reasoning_provider.transport = transport
    return app


def pdf_base64():
    return base64.b64encode(create_blank_pdf_bytes()).decode("ascii")


def post_record(client):
    return client.post(
        "/api/inspections/image-to-record",
        content=create_blank_pdf_bytes(),
        headers={"content-type": "application/pdf"},
    )


def post_image_vs_image(client):
    return client.post(
        "/api/inspections/image-vs-image",
        json={
            "invoice_image_base64": pdf_base64(),
            "purchase_order_image_base64": pdf_base64(),
            "billing_note_image_base64": pdf_base64(),
            "fixture_id": "synthetic_set_1",
        },
    )


def post_image_vs_api(client):
    return client.post(
        "/api/inspections/image-vs-api",
        json={"image_base64": pdf_base64(), "fixture_id": "matching"},
    )


def test_runtime_endpoint_reports_mock_default_and_keeps_health_unchanged(tmp_path):
    settings = Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        provider_mode="mock",
        ocr_api_base="",
        ocr_api_key="",
        ocr_model="",
        llm_api_base="",
        llm_api_key="",
        llm_model="",
        provider_timeout_sec=30.0,
    )
    client = TestClient(create_app(settings=settings))

    runtime = client.get("/api/runtime")
    health = client.get("/health")

    assert runtime.status_code == 200
    assert runtime.json() == {"provider_mode": "mock", "ocr_configured": False, "llm_configured": False}
    assert health.json() == {"status": "ok"}


def test_runtime_endpoint_never_reveals_keys_or_urls(tmp_path):
    settings = Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        provider_mode="live",
        ocr_api_base="https://vision.example/v1",
        ocr_api_key="sample-secret-ocr-key",
        ocr_model="sample-vision-model",
        llm_api_base="https://reasoning.example/v1",
        llm_api_key="sample-secret-llm-key",
        llm_model="sample-reasoning-model",
        provider_timeout_sec=30.0,
    )
    client = TestClient(create_app(settings=settings))

    response = client.get("/api/runtime")

    assert response.json() == {"provider_mode": "live", "ocr_configured": True, "llm_configured": True}
    assert "sample-secret-ocr-key" not in response.text
    assert "sample-secret-llm-key" not in response.text
    assert "vision.example" not in response.text
    assert "reasoning.example" not in response.text


def test_live_providers_stage_all_three_workflows(tmp_path):
    transport = httpx.MockTransport(structured_handler)
    client = TestClient(app_with_transport(tmp_path, transport))

    record = post_record(client)
    image_vs_image = post_image_vs_image(client)
    image_vs_api = post_image_vs_api(client)

    for response in (record, image_vs_image, image_vs_api):
        assert response.status_code == 200
        body = response.json()
        assert body["processing_source"] == "live-ocr"
        assert body["latency_sec"] >= 0

    record_body = record.json()
    assert record_body["overall_status"] == "READY_TO_APPROVE"
    assert record_body["extracted_data"]["requester"] == "Sample Requester"

    billing_body = image_vs_image.json()
    assert billing_body["overall_status"] == "READY_TO_APPROVE"
    assert len(billing_body["checklist"]) == 8
    assert all(item["status"] == "PASS" for item in billing_body["checklist"])
    assert billing_body["extracted_data"]["invoice"]["invoice_number"] == "INV-001"

    api_body = image_vs_api.json()
    assert api_body["overall_status"] == "READY_TO_APPROVE"
    assert api_body["reference_status"] == "available"
    assert api_body["extracted_data"]["contract_no"] == "DEMO-CONTRACT-001"


@pytest.mark.parametrize("failure", ["unconfigured", "timeout", "http-503", "non-json"])
def test_live_provider_failures_stage_reviewable_results(tmp_path, failure):
    if failure == "unconfigured":
        app = create_app(settings=live_settings(tmp_path))
    else:
        def failing_handler(request, failure=failure):
            if failure == "timeout":
                raise httpx.TimeoutException("synthetic timeout")
            if failure == "http-503":
                return httpx.Response(503, json={"detail": "synthetic outage"})
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "not json at all"}, "finish_reason": "stop"}]},
            )

        app = app_with_transport(tmp_path, httpx.MockTransport(failing_handler))
    client = TestClient(app)

    for response in (post_record(client), post_image_vs_image(client), post_image_vs_api(client)):
        assert response.status_code == 200
        body = response.json()
        assert body["overall_status"] == "NEEDS_REVIEW"
        assert any(item["status"] == "WARNING" for item in body["checklist"])
        assert any(
            "OCR is unavailable" in item["reason"] or "unavailable" in item["reason"]
            for item in body["checklist"]
        )
        assert "vision.example" not in response.text
        assert "sample-ocr-key" not in response.text


def test_live_ocr_parses_thinking_and_fenced_content(tmp_path):
    def thinking_handler(request):
        body = json.loads(request.content)
        prompt = body["messages"][-1]["content"][0]["text"]
        if "role is billing_note" in prompt:
            payload = BILLING_NOTE_DATA
        elif "role is purchase_order" in prompt:
            payload = PURCHASE_ORDER_DATA
        else:
            payload = INVOICE_DATA
        content = "<think>The page is a document.</think>\n```json\n" + json.dumps(payload) + "\n```"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}]},
        )

    client = TestClient(app_with_transport(tmp_path, httpx.MockTransport(thinking_handler)))

    response = post_image_vs_image(client)

    assert response.status_code == 200
    assert response.json()["overall_status"] == "READY_TO_APPROVE"


def test_live_ocr_null_content_falls_back_to_review(tmp_path):
    def null_content_handler(request):
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": None}, "finish_reason": "length"}]},
        )

    client = TestClient(app_with_transport(tmp_path, httpx.MockTransport(null_content_handler)))

    response = post_record(client)

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "NEEDS_REVIEW"
    assert body["checklist"][0]["rule_name"] == "ocr_provider_status"
    assert "no content" in body["checklist"][0]["reason"]


def test_live_reasoning_never_approves_a_missing_required_field(tmp_path):
    def handler(request):
        body = json.loads(request.content)
        user_content = body["messages"][-1]["content"]
        if isinstance(user_content, str):
            return chat_response(
                {
                    "overall_status": "READY_TO_APPROVE",
                    "checklist": [
                        {
                            "rule_name": "record_complete",
                            "doc_1_value": None,
                            "reference_value": None,
                            "status": "PASS",
                            "reason": "Every required value is present",
                        }
                    ],
                }
            )
        return chat_response({"requester": "Sample Requester"})

    client = TestClient(app_with_transport(tmp_path, httpx.MockTransport(handler)))

    response = post_record(client)

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "NEEDS_REVIEW"
    assert any(item["status"] == "WARNING" and item["rule_name"].endswith("_required") for item in body["checklist"])


def test_live_reasoning_falls_back_when_the_llm_fails(tmp_path):
    def handler(request):
        body = json.loads(request.content)
        if isinstance(body["messages"][-1]["content"], str):
            return httpx.Response(503, json={"detail": "synthetic outage"})
        return chat_response(RECORD_DATA)

    client = TestClient(app_with_transport(tmp_path, httpx.MockTransport(handler)))

    response = post_record(client)

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "NEEDS_REVIEW"
    assert any(item["rule_name"] == "provider_status" for item in body["checklist"])
