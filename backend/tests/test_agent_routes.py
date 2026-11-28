import base64
import json
import struct
import zlib

import httpx
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.live_openai import LiveOpenAIReasoningProvider
from backend.app.repositories import SQLiteRepository
from backend.app.services.review import ReviewService
from backend.app.services.synthetic_samples import generate_synthetic_billing_set

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_chunk(chunk_type, data):
    payload = chunk_type + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)


def valid_png():
    header = png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    return PNG_SIGNATURE + header + png_chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00")) + png_chunk(b"IEND", b"")


def encode(value):
    return base64.b64encode(value).decode("ascii")


def app_client(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    return TestClient(create_app(settings=settings))


def billing_documents(set_id="synthetic_set_1", count=3):
    files = generate_synthetic_billing_set(set_id, "png")
    names = ("billing_note", "invoice", "purchase_order")[:count]
    return [
        {
            "filename": f"{name}.png",
            "content_type": "image/png",
            "data_base64": encode(files[name]),
        }
        for name in names
    ]


def triage(client, documents, fixture_id=None, hint_text=None):
    body = {"documents": documents}
    if fixture_id is not None:
        body["fixture_id"] = fixture_id
    if hint_text is not None:
        body["hint_text"] = hint_text
    return client.post("/api/agent/triage", json=body)


def copilot(client, inspection_id, message="Why did this record fail?", locale="en", actor="sample-reviewer"):
    return client.post(
        f"/api/inspections/{inspection_id}/copilot",
        json={"actor": actor, "message": message, "locale": locale},
    )


def draft_memo(client, inspection_id, tone="polite_vendor", locale="en", actor="sample-reviewer"):
    return client.post(
        f"/api/inspections/{inspection_id}/draft-memo",
        json={"actor": actor, "tone": tone, "locale": locale},
    )


def test_triage_three_document_bundle_routes_to_image_vs_image(tmp_path):
    client = app_client(tmp_path)

    response = triage(client, billing_documents(count=3), "auto_billing_3doc")

    assert response.status_code == 200
    body = response.json()
    assert body["profile_id"] == "IMAGE_VS_IMAGE"
    assert body["triage"]["detected_profile_id"] == "IMAGE_VS_IMAGE"
    assert body["triage"]["auto_lookup_used"] is False
    assert [item["detected_role"] for item in body["triage"]["classified_documents"]] == [
        "billing_note",
        "invoice",
        "purchase_order",
    ]
    assert body["agent_steps"][0]["step_type"] == "classify"
    assert body["agent_steps"][0]["step_index"] == 1
    stored = client.get(f"/api/inspections/{body['inspection_id']}")
    assert stored.status_code == 200
    assert stored.json()["status"] != "CONFIRMED"
    assert stored.json()["original_result"]["agent_steps"][0]["step_type"] == "classify"


def test_triage_two_document_billing_auto_looks_up_the_purchase_order(tmp_path):
    client = app_client(tmp_path)

    response = triage(client, billing_documents(count=2), "auto_billing_2doc_po_lookup")

    assert response.status_code == 200
    body = response.json()
    assert body["triage"]["auto_lookup_used"] is True
    assert "Mock PO ETL" in body["triage"]["routing_reason"]
    purchase_order = body["extracted_data"]["purchase_order"]
    assert purchase_order["purchase_order_number"] == "SYN-PO-4500101"
    assert purchase_order["reference_source"] == "mock_po_etl"
    assert body["agent_steps"][0]["step_type"] == "classify"


def test_triage_routes_an_equipment_return_to_image_vs_api(tmp_path):
    client = app_client(tmp_path)
    documents = [{"filename": "equipment_return.png", "content_type": "image/png", "data_base64": encode(valid_png())}]

    response = triage(client, documents, "auto_equipment_return")

    assert response.status_code == 200
    body = response.json()
    assert body["profile_id"] == "IMAGE_VS_API"
    assert body["triage"]["classified_documents"][0]["detected_role"] == "equipment_return"
    assert body["reference_status"] == "available"


def test_triage_routes_a_material_request_to_image_to_record(tmp_path):
    client = app_client(tmp_path)
    documents = [{"filename": "material_request.png", "content_type": "image/png", "data_base64": encode(valid_png())}]

    response = triage(client, documents, "auto_material_request")

    assert response.status_code == 200
    body = response.json()
    assert body["profile_id"] == "IMAGE_TO_RECORD"
    assert body["triage"]["classified_documents"][0]["detected_role"] == "material_request"


def test_triage_rejects_bad_documents_with_400_and_stages_nothing(tmp_path):
    client = app_client(tmp_path)
    valid = billing_documents(count=1)[0]
    too_many = [valid] * 6

    empty = triage(client, [])
    over_limit = triage(client, too_many, "auto_material_request")
    bad_base64 = triage(
        client,
        [{"filename": "scan.png", "content_type": "image/png", "data_base64": "not base64!!"}],
        "auto_material_request",
    )
    corrupt_pdf = triage(
        client,
        [{"filename": "scan.pdf", "content_type": "application/pdf", "data_base64": encode(b"%PDF-1.4 broken")}],
        "auto_material_request",
    )
    corrupt_png = triage(
        client,
        [{"filename": "scan.png", "content_type": "image/png", "data_base64": encode(PNG_SIGNATURE + b"broken")}],
        "auto_material_request",
    )

    assert empty.status_code == 400
    assert over_limit.status_code == 400
    assert bad_base64.status_code == 400
    assert corrupt_pdf.status_code == 400
    assert corrupt_png.status_code == 400
    assert client.get("/api/inspections").json()["count"] == 0


def test_copilot_answers_in_thai_and_english_with_audit_events(tmp_path):
    client = app_client(tmp_path)
    staged = triage(client, billing_documents(count=3), "auto_billing_3doc").json()

    english = copilot(client, staged["inspection_id"], locale="en")
    thai = copilot(client, staged["inspection_id"], message="ยอดรวมตรงหรือไม่", locale="th")

    assert english.status_code == 200
    assert thai.status_code == 200
    body = english.json()
    assert "SYN-INV-101" in body["answer"]
    assert {"check_duplicate_history_tool", "verify_line_math_tool"} <= set(body["tools_used"])
    assert isinstance(body["suggested_followups"], list)
    last_event = body["audit_events"][-1]
    assert last_event["event_type"] == "agent_copilot"
    assert last_event["details"]["question"] == "Why did this record fail?"
    assert last_event["details"]["tools_used"] == body["tools_used"]
    assert "SYN-INV-101" in thai.json()["answer"]


def test_copilot_rejects_blank_message_and_unknown_inspection(tmp_path):
    client = app_client(tmp_path)
    staged = triage(client, billing_documents(count=3), "auto_billing_3doc").json()

    blank = copilot(client, staged["inspection_id"], message="   ")
    long_message = copilot(client, staged["inspection_id"], message="x" * 1001)
    unknown = copilot(client, "missing-inspection")

    assert blank.status_code == 422
    assert long_message.status_code == 422
    assert unknown.status_code == 404


def test_draft_memo_covers_both_tones_and_locales(tmp_path):
    client = app_client(tmp_path)
    staged = triage(client, billing_documents("synthetic_set_3", 3), "auto_billing_3doc").json()

    responses = [
        draft_memo(client, staged["inspection_id"], tone="polite_vendor", locale="en"),
        draft_memo(client, staged["inspection_id"], tone="internal_escalation", locale="en"),
        draft_memo(client, staged["inspection_id"], tone="polite_vendor", locale="th"),
        draft_memo(client, staged["inspection_id"], tone="internal_escalation", locale="th"),
    ]

    for response in responses:
        assert response.status_code == 200
        body = response.json()
        assert body["subject"]
        assert body["body"]
        assert body["recommended_action"]
        assert body["audit_events"][-1]["event_type"] == "memo_drafted"
    events = [event for event in responses[-1].json()["audit_events"] if event["event_type"] == "memo_drafted"]
    assert len(events) == 4


def test_copilot_and_memo_leave_the_confirmation_gate_closed(tmp_path):
    client = app_client(tmp_path)
    files = generate_synthetic_billing_set("synthetic_set_3", "png")
    staged = client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": "synthetic_set_3",
            "billing_note_image_base64": encode(files["billing_note"]),
            "invoice_image_base64": encode(files["invoice"]),
            "purchase_order_image_base64": encode(files["purchase_order"]),
        },
    ).json()
    inspection_id = staged["inspection_id"]

    assert copilot(client, inspection_id).status_code == 200
    assert draft_memo(client, inspection_id, tone="internal_escalation").status_code == 200
    refused = client.post(
        f"/api/inspections/{inspection_id}/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "Premature confirmation"},
    )

    assert refused.status_code == 409
    assert client.get(f"/api/inspections/{inspection_id}").json()["status"] == "NEEDS_REVIEW"


def think_response(payload):
    content = "<think>private chain of thought</think>\n" + json.dumps(payload)
    return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}]})


def live_handler(request):
    body = json.loads(request.content)
    prompt = body["messages"][-1]["content"]
    if "Classify each unlabelled" in prompt:
        return think_response(
            {
                "documents": [
                    {"filename": "scan1.pdf", "role": "billing_note"},
                    {"filename": "scan2.pdf", "role": "invoice"},
                ]
            }
        )
    if "Answer the reviewer" in prompt:
        return think_response(
            {"answer": "SYN-INV-101 fails one check.", "suggested_followups": ["Fix the total", "Recheck"]}
        )
    return think_response(
        {
            "subject": "Correction for SYN-INV-101",
            "body": "Please correct the total on SYN-INV-101.",
            "recommended_action": "Send after a person reviews it.",
        }
    )


def live_provider():
    return LiveOpenAIReasoningProvider(
        "https://reasoning.example/v1",
        "sample-key",
        "sample-model",
        5.0,
        transport=httpx.MockTransport(live_handler),
    )


def test_live_agent_helpers_strip_think_blocks(tmp_path):
    provider = live_provider()

    classified = provider.classify_documents(
        [{"filename": "scan1.pdf", "text": "billing note"}, {"filename": "scan2.pdf", "text": "invoice"}]
    )
    answer = provider.answer_copilot({"human_values": {"invoice": {"invoice_number": "SYN-INV-101"}}}, "Why?", "en", {})
    memo = provider.draft_vendor_memo({"human_values": {}}, "polite_vendor", "en")

    assert [item["detected_role"] for item in classified] == ["billing_note", "invoice"]
    assert answer["answer"] == "SYN-INV-101 fails one check."
    assert "private chain of thought" not in json.dumps([answer, memo])
    assert memo["subject"] == "Correction for SYN-INV-101"


class FailingCopilotProvider:
    def answer_copilot(self, inspection, message, locale, tool_findings):
        raise httpx.ReadTimeout("synthetic timeout")

    def draft_vendor_memo(self, inspection, tone, locale):
        raise httpx.ReadTimeout("synthetic timeout")


def seed_image_vs_image(tmp_path):
    repository = SQLiteRepository(str(tmp_path / "inspection.sqlite3"))
    repository.initialize()
    repository.create_inspection(
        {
            "inspection_id": "sample-inspection-046",
            "profile_id": "IMAGE_VS_IMAGE",
            "mode": "IMAGE_VS_IMAGE",
            "status": "NEEDS_REVIEW",
            "result": {
                "profile_id": "IMAGE_VS_IMAGE",
                "mode": "IMAGE_VS_IMAGE",
                "overall_status": "NEEDS_REVIEW",
                "extracted_data": {
                    "invoice": {"invoice_number": "SYN-INV-101", "purchase_order_number": "SYN-PO-4500101", "total": "5350.00"},
                    "purchase_order": {"purchase_order_number": "SYN-PO-4500101", "total": "5350.00"},
                },
                "checklist": [],
                "processing_node": "mock-ocr+deterministic-checks",
                "latency_sec": 0,
                "field_evidence": {},
                "anomalies": [],
            },
            "created_at": "2026-11-28T00:00:00Z",
            "updated_at": "2026-11-28T00:00:00Z",
        }
    )
    return repository


def test_copilot_falls_back_to_the_deterministic_answer_when_the_provider_fails(tmp_path):
    repository = seed_image_vs_image(tmp_path)
    service = ReviewService(repository, ProfileRegistry(), reasoning_provider=FailingCopilotProvider())

    answer = service.ask_copilot("sample-inspection-046", "sample-reviewer", "Why did it fail?", "en")
    memo = service.draft_memo("sample-inspection-046", "sample-reviewer", "polite_vendor", "en")

    assert "SYN-INV-101" in answer["answer"]
    assert answer["tools_used"]
    assert memo["subject"]
    assert memo["body"]
    assert repository.list_audit_events("sample-inspection-046")[-1]["event_type"] == "memo_drafted"


def test_triage_and_image_to_record_accept_a_thai_locale(tmp_path):
    client = app_client(tmp_path)
    documents = billing_documents("synthetic_set_1", 3)

    response = client.post(
        "/api/agent/triage",
        json={"documents": documents, "fixture_id": "auto_billing_3doc", "locale": "th"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["locale"] == "th"
    assert any("\u0e00" <= character <= "\u0e7f" for character in body["triage"]["routing_reason"])
    assert any("\u0e00" <= character <= "\u0e7f" for character in body["executive_brief_lines"][0])
    assert "Primary finding:" not in json.dumps(body, ensure_ascii=False)

    record = client.post(
        "/api/inspections/image-to-record?locale=th",
        content=valid_png(),
        headers={"content-type": "image/png"},
    )
    assert record.status_code == 200
    assert record.json()["locale"] == "th"
    assert all(
        any("\u0e00" <= character <= "\u0e7f" for character in item["reason"])
        for item in record.json()["checklist"]
    )
    default_record = client.post(
        "/api/inspections/image-to-record",
        content=valid_png(),
        headers={"content-type": "image/png"},
    )
    assert default_record.json()["locale"] == "en"

    rejected = client.post(
        "/api/agent/triage",
        json={"documents": documents, "fixture_id": "auto_billing_3doc", "locale": "fr"},
    )
    assert rejected.status_code == 400
