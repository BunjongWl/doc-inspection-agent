import base64
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.providers.live_openai import TYPHOON_OCR_V15_PROMPT
from backend.app.services.document_media import create_blank_pdf_bytes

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
    "PROVIDER_TIMEOUT_SEC",
)

INVOICE_DATA = {
    "invoice_number": "INV-001",
    "purchase_order_number": "PO-001",
    "total": 1070,
    "is_tax_invoice": True,
    "signed": True,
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

BILLING_NOTE_DATA = {"invoice_number": "INV-001", "total": 1070, "signed": True}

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
    app.state.image_vs_image_service.reasoning_provider.transport = transport
    app.state.image_to_record_service.ocr_provider.transport = transport
    app.state.image_to_record_service.reasoning_provider.transport = transport
    return app


OLLAMA_MARKDOWN = "# Synthetic invoice\n\n| Item | Quantity |\n|---|---|\n| Synthetic widget | 2 |"


def ollama_settings(
    tmp_path,
    style="auto",
    ocr_base="https://vision.example/v1",
    ocr_model="scb10x/typhoon-ocr1.5-3b",
    llm_base="https://reasoning.example/v1",
    llm_model="sample-reasoning-model",
):
    return Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        provider_mode="live",
        ocr_api_base=ocr_base,
        ocr_api_key="sample-ocr-key",
        ocr_model=ocr_model,
        ocr_api_style=style,
        llm_api_base=llm_base,
        llm_api_key="sample-llm-key",
        llm_model=llm_model,
        provider_timeout_sec=10.0,
    )


def app_for_settings(settings, transport):
    app = create_app(settings=settings)
    app.state.image_vs_image_service.ocr_provider.transport = transport
    app.state.image_vs_image_service.reasoning_provider.transport = transport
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
    assert runtime.json() == {
        "provider_mode": "mock",
        "topology": "mock",
        "ocr_api_style": "mock",
        "ocr_configured": False,
        "llm_configured": False,
        "ocr_auth_configured": False,
        "llm_auth_configured": False,
    }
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

    assert response.json() == {
        "provider_mode": "live",
        "topology": "split_ocr_llm",
        "ocr_api_style": "openai",
        "ocr_configured": True,
        "llm_configured": True,
        "ocr_auth_configured": True,
        "llm_auth_configured": True,
    }
    assert "sample-secret-ocr-key" not in response.text
    assert "sample-secret-llm-key" not in response.text
    assert "sample-vision-model" not in response.text
    assert "sample-reasoning-model" not in response.text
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
    assert len(billing_body["checklist"]) == 10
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


def ollama_two_stage_handler(calls):
    def handler(request):
        body = json.loads(request.content)
        calls.append((str(request.url), body))
        if request.url.path == "/api/chat":
            return httpx.Response(200, json={"message": {"content": OLLAMA_MARKDOWN}, "done": True})
        if "evaluate one document" in body["messages"][0]["content"]:
            return structured_handler(request)
        user_content = body["messages"][-1]["content"]
        if "role is billing_note" in user_content:
            return chat_response(BILLING_NOTE_DATA)
        if "role is purchase_order" in user_content:
            return chat_response(PURCHASE_ORDER_DATA)
        if "role is invoice" in user_content:
            return chat_response(INVOICE_DATA)
        if "requester" in user_content:
            return chat_response(RECORD_DATA)
        return chat_response(REFERENCE_DATA)

    return handler


def test_ollama_markdown_two_stage_runs_all_three_workflows(tmp_path):
    calls = []
    client = TestClient(
        app_for_settings(ollama_settings(tmp_path), httpx.MockTransport(ollama_two_stage_handler(calls)))
    )

    record = post_record(client)
    image_vs_image = post_image_vs_image(client)
    image_vs_api = post_image_vs_api(client)

    for response in (record, image_vs_image, image_vs_api):
        assert response.status_code == 200
        assert response.json()["processing_source"] == "live-ocr"

    record_body = record.json()
    assert record_body["overall_status"] == "READY_TO_APPROVE"
    assert record_body["extracted_data"]["requester"] == "Sample Requester"

    billing_body = image_vs_image.json()
    assert billing_body["overall_status"] == "READY_TO_APPROVE"
    assert len(billing_body["checklist"]) == 10
    assert all(item["status"] == "PASS" for item in billing_body["checklist"])

    api_body = image_vs_api.json()
    assert api_body["overall_status"] == "READY_TO_APPROVE"
    assert api_body["extracted_data"]["contract_no"] == "DEMO-CONTRACT-001"

    stage_one = [body for url, body in calls if url == "https://vision.example/api/chat"]
    stage_two = [body for url, body in calls if url.startswith("https://reasoning.example/v1/chat/completions")]

    assert len(stage_one) == 5
    assert len(stage_two) == 6
    for body in stage_one:
        message = body["messages"][0]
        assert message["role"] == "user"
        assert message["content"] == TYPHOON_OCR_V15_PROMPT
        assert len(message["images"]) == 1
        assert message["images"][0]
        assert body["stream"] is False
        assert body["options"] == {"temperature": 0, "num_predict": 4096}
    for body in stage_two:
        assert body["max_tokens"] == 8192
        assert body["chat_template_kwargs"] == {"enable_thinking": False}
        assert body["messages"][0]["content"].startswith("/no_think")
        assert body["messages"][-1]["content"].startswith("/no_think")
    structuring = [
        body for body in stage_two if "OCR Markdown:" in body["messages"][-1]["content"]
    ]
    assert len(structuring) == 5
    assert all(body["temperature"] == 0 for body in structuring)
    assert any('"approver_signed"' in body["messages"][-1]["content"] for body in structuring)


@pytest.mark.parametrize(
    ("style", "ocr_model"),
    [("auto", "sample-vision-model"), ("openai", "scb10x/typhoon-ocr1.5-3b")],
)
def test_one_stage_openai_path_is_kept_for_other_styles_and_models(tmp_path, style, ocr_model):
    calls = []
    settings = ollama_settings(tmp_path, style=style, ocr_model=ocr_model)

    def handler(request):
        calls.append(str(request.url))
        return structured_handler(request)

    client = TestClient(app_for_settings(settings, httpx.MockTransport(handler)))

    response = post_image_vs_api(client)

    assert response.status_code == 200
    assert response.json()["overall_status"] == "READY_TO_APPROVE"
    assert calls
    assert all(url == "https://vision.example/v1/chat/completions" for url in calls)


@pytest.mark.parametrize(
    "ocr_base",
    ["https://vision.example/v1", "https://vision.example/v1/chat/completions"],
)
def test_ollama_markdown_derives_the_native_chat_endpoint(tmp_path, ocr_base):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if request.url.path == "/api/chat":
            return httpx.Response(200, json={"message": {"content": OLLAMA_MARKDOWN}})
        return chat_response(REFERENCE_DATA)

    settings = ollama_settings(tmp_path, ocr_base=ocr_base)
    client = TestClient(app_for_settings(settings, httpx.MockTransport(handler)))

    response = post_image_vs_api(client)

    assert response.status_code == 200
    assert calls[0] == "https://vision.example/api/chat"


def test_ollama_markdown_retries_without_chat_template_kwargs_on_http_400(tmp_path):
    calls = []

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        if request.url.path == "/api/chat":
            return httpx.Response(200, json={"message": {"content": OLLAMA_MARKDOWN}})
        if "chat_template_kwargs" in body:
            return httpx.Response(400, json={"detail": "synthetic unsupported field"})
        if "evaluate one document" in body["messages"][0]["content"]:
            return structured_handler(request)
        return chat_response(RECORD_DATA)

    client = TestClient(app_for_settings(ollama_settings(tmp_path), httpx.MockTransport(handler)))

    response = post_record(client)

    assert response.status_code == 200
    assert response.json()["overall_status"] == "READY_TO_APPROVE"
    rejected = [body for body in calls if "chat_template_kwargs" in body]
    retried = [body for body in calls if "max_tokens" in body and "chat_template_kwargs" not in body]
    assert len(rejected) == 2
    assert len(retried) == 2
    assert len(calls) == 5


@pytest.mark.parametrize("failure", ["http-503", "empty-content"])
def test_ollama_markdown_failures_stage_reviewable_results(tmp_path, failure):
    def handler(request):
        if failure == "http-503":
            return httpx.Response(503, json={"detail": "synthetic outage"})
        return httpx.Response(200, json={"message": {"content": "   "}})

    client = TestClient(app_for_settings(ollama_settings(tmp_path), httpx.MockTransport(handler)))

    for response in (post_record(client), post_image_vs_image(client), post_image_vs_api(client)):
        assert response.status_code == 200
        body = response.json()
        assert body["overall_status"] == "NEEDS_REVIEW"
        assert any(item["status"] == "WARNING" for item in body["checklist"])
        assert "vision.example" not in response.text
        assert "sample-ocr-key" not in response.text


def test_ollama_markdown_requires_llm_endpoint_without_raising(tmp_path):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, json={"message": {"content": OLLAMA_MARKDOWN}})

    settings = ollama_settings(tmp_path, llm_base="", llm_model="")
    client = TestClient(app_for_settings(settings, httpx.MockTransport(handler)))

    response = post_image_vs_api(client)

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "NEEDS_REVIEW"
    assert any("structuring LLM endpoint is not configured" in item["reason"] for item in body["checklist"])
    assert calls == []
    assert "vision.example" not in response.text


MISMATCHED_BILLING_NOTE_DATA = {
    "invoice_number": "451C061129",
    "total": 1070,
    "uncertain_fields": {"invoice_number": "the digit 0 looks like the letter C"},
}


def billing_set_handler(
    calls,
    decisions=None,
    billing_note_data=None,
    purchase_order_data=None,
    adjudication_failure=None,
):
    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        if request.url.path == "/api/chat":
            return httpx.Response(200, json={"message": {"content": OLLAMA_MARKDOWN}})
        if "adjudicate billing" in body["messages"][0]["content"]:
            if adjudication_failure == "http-503":
                return httpx.Response(503, json={"detail": "synthetic outage"})
            if adjudication_failure == "non-json":
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": "not json at all"}, "finish_reason": "stop"}]},
                )
            return chat_response({"decisions": decisions or []})
        user_content = body["messages"][-1]["content"]
        if "role is billing_note" in user_content:
            return chat_response(MISMATCHED_BILLING_NOTE_DATA if billing_note_data is None else billing_note_data)
        if "role is purchase_order" in user_content:
            return chat_response(PURCHASE_ORDER_DATA if purchase_order_data is None else purchase_order_data)
        return chat_response(INVOICE_DATA)

    return handler


def test_typhoon_ocr_prompt_carries_the_full_v15_rules_and_role_guidance(tmp_path):
    calls = []
    handler = billing_set_handler(calls, decisions=[])
    client = TestClient(app_for_settings(ollama_settings(tmp_path), httpx.MockTransport(handler)))

    response = post_image_vs_image(client)

    assert response.status_code == 200
    stage_one = [body for body in calls if "images" in body["messages"][0]]
    assert len(stage_one) == 3
    prompt = stage_one[0]["messages"][0]["content"]
    assert prompt.startswith("Extract all text from the image.")
    assert "Instructions:" in prompt
    assert "Formatting Rules:" in prompt
    for token in (
        "<table>...</table>",
        "$...$",
        "$$...$$",
        "<figure>...</figure>",
        "<page_number>",
        "☐",
        "☑",
    ):
        assert token in prompt

    structuring = [
        body["messages"][-1]["content"]
        for body in calls
        if "OCR Markdown:" in body["messages"][-1]["content"]
    ]
    assert len(structuring) == 3
    billing_prompt = next(item for item in structuring if "role is billing_note" in item)
    assert "เลขที่ใบกำกับ" in billing_prompt
    assert "เลขที่ใบวางบิล" in billing_prompt
    assert '"signed"' in billing_prompt
    assert "ผู้วางบิล" in billing_prompt
    assert "ผู้รับวางบิล" in billing_prompt
    invoice_prompt = next(item for item in structuring if "role is invoice" in item)
    assert '"signed"' in invoice_prompt
    for token in ("ผู้รับสินค้า", "ผู้ส่งสินค้า", "ผู้รับเงิน", "ผู้มีอำนาจลงนาม", "Authorized Signature"):
        assert token in invoice_prompt
    purchase_prompt = next(item for item in structuring if "role is purchase_order" in item)
    assert "เลขที่เอกสาร" in purchase_prompt
    assert "เลขที่ใบขอซื้อ" in purchase_prompt
    assert all('"uncertain_fields"' in item for item in structuring)


def test_live_adjudication_downgrades_an_ocr_uncertain_fail_to_warning(tmp_path):
    calls = []
    decisions = [
        {
            "rule_name": "billing_invoice_number_match",
            "classification": "OCR_UNCERTAIN",
            "reason": "the 0 was read as C on the billing note",
        }
    ]
    handler = billing_set_handler(calls, decisions=decisions)
    client = TestClient(app_for_settings(ollama_settings(tmp_path), httpx.MockTransport(handler)))

    response = post_image_vs_image(client)

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "NEEDS_REVIEW"
    assert body["processing_node"] == "live-ocr+live-reasoning"
    assert [entry["rule_name"] for entry in body["checklist"]] == [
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
    item = next(entry for entry in body["checklist"] if entry["rule_name"] == "billing_invoice_number_match")
    assert item["status"] == "WARNING"
    assert item["reason"].startswith("[OCR_UNCERTAIN] ")
    assert item["doc_1_value"] == "451C061129"
    assert item["reference_value"] == "INV-001"

    adjudication = [call for call in calls if "adjudicate billing" in call["messages"][0]["content"]]
    assert len(adjudication) == 1
    assert adjudication[0]["max_tokens"] == 8192
    assert adjudication[0]["temperature"] == 0
    assert adjudication[0]["chat_template_kwargs"] == {"enable_thinking": False}
    assert adjudication[0]["messages"][0]["content"].startswith("/no_think")
    assert adjudication[0]["messages"][-1]["content"].startswith("/no_think")
    assert "uncertain_fields" in adjudication[0]["messages"][-1]["content"]


def test_live_adjudication_keeps_a_genuine_mismatch_as_fail(tmp_path):
    calls = []
    decisions = [
        {
            "rule_name": "billing_invoice_number_match",
            "classification": "GENUINE_MISMATCH",
            "reason": "the billing note references a different invoice",
        }
    ]
    handler = billing_set_handler(calls, decisions=decisions)
    client = TestClient(app_for_settings(ollama_settings(tmp_path), httpx.MockTransport(handler)))

    response = post_image_vs_image(client)

    body = response.json()
    assert body["processing_node"] == "live-ocr+live-reasoning"
    item = next(entry for entry in body["checklist"] if entry["rule_name"] == "billing_invoice_number_match")
    assert item["status"] == "FAIL"
    assert item["reason"] == "billing note invoice number does not match"


def test_live_adjudication_never_upgrades_a_fail_or_warning_to_pass(tmp_path):
    calls = []
    decisions = [
        {"rule_name": "billing_invoice_number_match", "classification": "PASS", "reason": "assume it is fine"},
        {"rule_name": "po_approver_signature_check", "classification": "PASS", "reason": "treat as signed"},
        {"rule_name": "billing_total_match", "classification": "OCR_UNCERTAIN", "reason": "unrelated change"},
        {"rule_name": "invented_rule", "classification": "OCR_UNCERTAIN", "reason": "invented rule name"},
    ]
    purchase_order = {**PURCHASE_ORDER_DATA, "approver_signed": False}
    handler = billing_set_handler(calls, decisions=decisions, purchase_order_data=purchase_order)
    client = TestClient(app_for_settings(ollama_settings(tmp_path), httpx.MockTransport(handler)))

    response = post_image_vs_image(client)

    body = response.json()
    by_name = {entry["rule_name"]: entry for entry in body["checklist"]}
    assert by_name["billing_invoice_number_match"]["status"] == "FAIL"
    assert by_name["po_approver_signature_check"]["status"] == "WARNING"
    assert by_name["billing_total_match"]["status"] == "PASS"
    assert "invented_rule" not in by_name
    assert body["overall_status"] == "NEEDS_REVIEW"


def test_live_adjudication_is_skipped_when_every_check_passes(tmp_path):
    calls = []
    handler = billing_set_handler(calls, billing_note_data=BILLING_NOTE_DATA)
    client = TestClient(app_for_settings(ollama_settings(tmp_path), httpx.MockTransport(handler)))

    response = post_image_vs_image(client)

    body = response.json()
    assert body["overall_status"] == "READY_TO_APPROVE"
    assert body["processing_node"] == "live-ocr+deterministic-checks"
    assert not [call for call in calls if "adjudicate billing" in call["messages"][0]["content"]]


@pytest.mark.parametrize("failure", ["http-503", "non-json"])
def test_live_adjudication_failure_keeps_the_deterministic_checklist(tmp_path, failure):
    calls = []
    handler = billing_set_handler(calls, adjudication_failure=failure)
    client = TestClient(app_for_settings(ollama_settings(tmp_path), httpx.MockTransport(handler)))

    response = post_image_vs_image(client)

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "NEEDS_REVIEW"
    assert body["processing_node"] == "live-ocr+deterministic-checks"
    item = next(entry for entry in body["checklist"] if entry["rule_name"] == "billing_invoice_number_match")
    assert item["status"] == "FAIL"
    assert body["extracted_data"]["invoice"]["invoice_number"] == "INV-001"
    assert body["extracted_data"]["billing_note"]["invoice_number"] == "451C061129"
    assert "vision.example" not in response.text
    assert "sample-llm-key" not in response.text


def unified_ai_settings(tmp_path):
    return Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        provider_mode="live",
        ocr_api_base="",
        ocr_api_key="",
        ocr_model="",
        ocr_api_style="auto",
        ai_api_base="https://single.example/v1",
        ai_api_key="sample-ai-key",
        ai_model="sample-vision-model",
        llm_api_base="",
        llm_api_key="",
        llm_model="",
        provider_timeout_sec=10.0,
    )


def test_single_model_ai_configuration_runs_all_three_workflows(tmp_path):
    settings = unified_ai_settings(tmp_path)
    client = TestClient(app_for_settings(settings, httpx.MockTransport(structured_handler)))

    runtime = client.get("/api/runtime")
    record = post_record(client)
    image_vs_image = post_image_vs_image(client)
    image_vs_api = post_image_vs_api(client)

    assert runtime.json() == {
        "provider_mode": "live",
        "topology": "single_model",
        "ocr_api_style": "openai",
        "ocr_configured": True,
        "llm_configured": True,
        "ocr_auth_configured": True,
        "llm_auth_configured": True,
    }
    for response in (record, image_vs_image, image_vs_api):
        assert response.status_code == 200
        assert response.json()["overall_status"] == "READY_TO_APPROVE"
        assert response.json()["processing_source"] == "live-ocr"
    assert "sample-ai-key" not in runtime.text
    assert "single.example" not in runtime.text
    assert "sample-vision-model" not in runtime.text


def test_ocr_only_single_vlm_reuses_the_model_for_reasoning(tmp_path):
    settings = Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        provider_mode="live",
        ocr_api_base="https://vision.example/v1",
        ocr_api_key="sample-ocr-key",
        ocr_model="sample-vision-model",
        ocr_api_style="auto",
        ai_api_base="",
        ai_api_key="",
        ai_model="",
        llm_api_base="",
        llm_api_key="",
        llm_model="",
        provider_timeout_sec=10.0,
    )
    client = TestClient(app_for_settings(settings, httpx.MockTransport(structured_handler)))

    runtime = client.get("/api/runtime")
    response = post_record(client)

    assert runtime.json()["topology"] == "single_model"
    assert runtime.json()["llm_configured"] is True
    assert response.status_code == 200
    assert response.json()["overall_status"] == "READY_TO_APPROVE"


def test_markdown_ocr_without_a_reasoning_endpoint_reports_ocr_only_and_reviews_safely(tmp_path):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, json={"message": {"content": OLLAMA_MARKDOWN}})

    settings = ollama_settings(tmp_path, llm_base="", llm_model="")
    client = TestClient(app_for_settings(settings, httpx.MockTransport(handler)))

    runtime = client.get("/api/runtime")
    response = post_image_vs_api(client)

    assert runtime.json()["topology"] == "ocr_only"
    assert runtime.json()["ocr_api_style"] == "ollama_markdown"
    assert runtime.json()["llm_configured"] is False
    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "NEEDS_REVIEW"
    assert any(
        "structuring LLM endpoint is not configured" in item["reason"] for item in body["checklist"]
    )
    assert calls == []


def text_response(text):
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": text}, "finish_reason": "stop"}]},
    )


@pytest.mark.parametrize("style", ["auto", "openai_markdown"])
def test_openai_markdown_sends_bearer_auth_and_structures_in_two_stages(tmp_path, style):
    calls = []

    def handler(request):
        body = json.loads(request.content)
        calls.append((str(request.url), dict(request.headers), body))
        user_content = body["messages"][-1]["content"]
        if isinstance(user_content, list):
            return text_response(OLLAMA_MARKDOWN)
        if "evaluate one document" in body["messages"][0]["content"]:
            return structured_handler(request)
        if "role is billing_note" in user_content:
            return chat_response(BILLING_NOTE_DATA)
        if "role is purchase_order" in user_content:
            return chat_response(PURCHASE_ORDER_DATA)
        if "role is invoice" in user_content:
            return chat_response(INVOICE_DATA)
        if "requester" in user_content:
            return chat_response(RECORD_DATA)
        return chat_response(REFERENCE_DATA)

    if style == "auto":
        ocr_base = "https://api.opentyphoon.ai/v1"
        ocr_model = "vendor/markdown-ocr-model"
        expected_url = "https://api.opentyphoon.ai/v1/chat/completions"
    else:
        ocr_base = "https://ocr.example/v1"
        ocr_model = "vendor/typhoon-ocr-model"
        expected_url = "https://ocr.example/v1/chat/completions"

    settings = Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        provider_mode="live",
        ocr_api_base=ocr_base,
        ocr_api_key="sample-ocr-key",
        ocr_model=ocr_model,
        ocr_api_style=style,
        ai_api_base="",
        ai_api_key="",
        ai_model="",
        llm_api_base="https://reasoning.example/v1",
        llm_api_key="sample-llm-key",
        llm_model="sample-reasoning-model",
        provider_timeout_sec=10.0,
    )
    client = TestClient(app_for_settings(settings, httpx.MockTransport(handler)))

    runtime = client.get("/api/runtime")
    response = post_image_vs_api(client)

    assert runtime.json()["ocr_api_style"] == "openai_markdown"
    assert runtime.json()["topology"] == "split_ocr_llm"
    assert response.status_code == 200
    assert response.json()["overall_status"] == "READY_TO_APPROVE"
    assert response.json()["processing_source"] == "live-ocr"

    stage_one = [call for call in calls if isinstance(call[2]["messages"][-1]["content"], list)]
    assert len(stage_one) == 1
    url, headers, body = stage_one[0]
    assert url == expected_url
    assert headers["authorization"] == "Bearer sample-ocr-key"
    assert body["model"] == ocr_model
    assert body["max_tokens"] == 4096
    assert body["temperature"] == 0
    content = body["messages"][-1]["content"]
    assert content[0]["type"] == "image_url"
    assert content[0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert content[1] == {"type": "text", "text": TYPHOON_OCR_V15_PROMPT}

    stage_two = [call for call in calls if isinstance(call[2]["messages"][-1]["content"], str)]
    assert all(call[0].startswith("https://reasoning.example/v1/chat/completions") for call in stage_two)
    structuring = [
        call for call in stage_two if "OCR Markdown:" in call[2]["messages"][-1]["content"]
    ]
    assert len(structuring) == 1
    assert OLLAMA_MARKDOWN in structuring[0][2]["messages"][-1]["content"]
    assert structuring[0][1]["authorization"] == "Bearer sample-llm-key"
