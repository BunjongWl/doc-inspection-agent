import base64
import json
import shutil
import struct
import zlib
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.config import Settings
from backend.app.contracts import CheckStatus, ChecklistItem, ProfileDefinition
from backend.app.main import create_app
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.live_openai import LiveOpenAIReasoningProvider
from backend.app.repositories import SQLiteRepository
from backend.app.services.agent_engine import InspectionAgentEngine
from backend.app.services.synthetic_samples import generate_synthetic_billing_set

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PROFILE_FILE_NAMES = ("image_vs_image.json", "image_vs_api.json", "image_to_record.json")
SAMPLE_PROFILE_DIRECTORY = Path(ProfileRegistry().profile_directory)


def png_chunk(chunk_type, data):
    payload = chunk_type + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)


def valid_png():
    header = png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    return PNG_SIGNATURE + header + png_chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00")) + png_chunk(b"IEND", b"")


def encode(value):
    return base64.b64encode(value).decode("ascii")


def copy_profiles(tmp_path):
    target = tmp_path / "profiles"
    target.mkdir()
    for name in PROFILE_FILE_NAMES:
        shutil.copy(SAMPLE_PROFILE_DIRECTORY / name, target / name)
    return target


def app_client(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    return TestClient(create_app(settings=settings))


def stage_billing(client, fixture_id="synthetic_set_1"):
    files = generate_synthetic_billing_set(fixture_id, "png")
    return client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": fixture_id,
            "billing_note_image_base64": encode(files["billing_note"]),
            "invoice_image_base64": encode(files["invoice"]),
            "purchase_order_image_base64": encode(files["purchase_order"]),
        },
    )


def stage_api(client, fixture_id="matching", contract_no="DEMO-CONTRACT-001"):
    return client.post(
        "/api/inspections/image-vs-api",
        json={"fixture_id": fixture_id, "contract_no": contract_no, "image_base64": encode(valid_png())},
    )


def stage_record(client):
    return client.post(
        "/api/inspections/image-to-record",
        content=valid_png(),
        headers={"content-type": "image/png"},
    )


def tool_names(body):
    return {step["tool_name"] for step in body["agent_steps"] if step["step_type"] == "tool_call"}


def load_profile(file_name):
    return json.loads((SAMPLE_PROFILE_DIRECTORY / file_name).read_text(encoding="utf-8"))


def test_ai_policies_strip_blank_and_reject_invalid_entries(tmp_path):
    profile_directory = copy_profiles(tmp_path)
    settings = Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        profile_directory=str(profile_directory),
    )
    client = TestClient(create_app(settings=settings))
    body = load_profile("image_to_record.json")
    body["ai_policies"] = ["  Invoice total must not exceed 1000 THB  "]

    accepted = client.put("/api/profiles/IMAGE_TO_RECORD", json=body)

    assert accepted.status_code == 200
    assert accepted.json()["ai_policies"] == ["Invoice total must not exceed 1000 THB"]
    body["ai_policies"] = ["   "]
    assert client.put("/api/profiles/IMAGE_TO_RECORD", json=body).status_code == 422
    body["ai_policies"] = ["required signature", "required signature"]
    assert client.put("/api/profiles/IMAGE_TO_RECORD", json=body).status_code == 422
    body["ai_policies"] = ["  invoice the requester  "]
    validated = ProfileDefinition.model_validate(body)
    assert validated.ai_policies == ["invoice the requester"]


def test_blank_ai_policy_fails_model_validation():
    body = load_profile("image_vs_api.json")
    body["ai_policies"] = [""]

    with pytest.raises(ValidationError):
        ProfileDefinition.model_validate(body)


def test_three_modes_return_agent_steps_and_anomaly_fields(tmp_path):
    client = app_client(tmp_path)

    billing = stage_billing(client)
    api = stage_api(client)
    record = stage_record(client)

    for response in (billing, api, record):
        assert response.status_code == 200
        body = response.json()
        assert len(body["agent_steps"]) >= 3
        assert any(step["step_type"] == "tool_call" for step in body["agent_steps"])
        assert isinstance(body["anomalies"], list)
        assert body["executive_summary"]
        assert body["recommended_action"]
    assert {"lookup_purchase_order_tool", "check_duplicate_history_tool", "verify_line_math_tool"} <= tool_names(
        billing.json()
    )
    assert "lookup_contract_tool" in tool_names(api.json())
    assert "check_duplicate_history_tool" in tool_names(record.json())


def test_duplicate_history_tool_finds_the_same_invoice_number(tmp_path):
    client = app_client(tmp_path)

    first = stage_billing(client)
    second = stage_billing(client)

    assert first.status_code == 200
    assert second.status_code == 200
    assert "duplicate_document_history" not in {item["code"] for item in first.json()["anomalies"]}
    body = second.json()
    duplicate = next(item for item in body["anomalies"] if item["code"] == "duplicate_document_history")
    assert "SYN-INV-101" in duplicate["detail"]
    assert duplicate["severity"] == "WARNING"
    step = next(step for step in body["agent_steps"] if step["tool_name"] == "check_duplicate_history_tool")
    assert "duplicate" in step["output_summary"]


def test_ai_policy_blocks_confirm_until_edited_and_rechecked(tmp_path):
    profile_directory = copy_profiles(tmp_path)
    profile_path = profile_directory / "image_vs_image.json"
    body = json.loads(profile_path.read_text(encoding="utf-8"))
    body["ai_policies"] = ["Invoice total must not exceed 1000 THB"]
    profile_path.write_text(json.dumps(body, indent=2, ensure_ascii=False), encoding="utf-8")
    settings = Settings(
        database_path=str(tmp_path / "inspection.sqlite3"),
        profile_directory=str(profile_directory),
    )
    client = TestClient(create_app(settings=settings))

    staged = stage_billing(client)
    inspection_id = staged.json()["inspection_id"]
    policy = next(item for item in staged.json()["checklist"] if item["rule_name"] == "ai_policy_1")
    assert policy["status"] == "FAIL"
    assert staged.json()["overall_status"] == "NEEDS_REVIEW"
    assert staged.json()["draft_vendor_memo"]
    refused = client.post(
        f"/api/inspections/{inspection_id}/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "Premature confirmation"},
    )
    assert refused.status_code == 409
    assert "ai_policy_1" in refused.json()["detail"]
    for field in ("billing_note.total", "invoice.total", "purchase_order.total"):
        edited = client.patch(
            f"/api/inspections/{inspection_id}/fields",
            json={"field": field, "value": "900.00", "actor": "sample-reviewer", "reason": "Corrected total"},
        )
        assert edited.status_code == 200

    rechecked = client.post(f"/api/inspections/{inspection_id}/recheck", json={"actor": "sample-reviewer"})
    assert rechecked.status_code == 200
    assert rechecked.json()["status"] == "READY_TO_APPROVE"
    rechecked_policy = next(item for item in rechecked.json()["checklist"] if item["rule_name"] == "ai_policy_1")
    assert rechecked_policy["status"] == "PASS"
    confirmed = client.post(
        f"/api/inspections/{inspection_id}/confirm",
        json={"action": "confirm", "actor": "sample-reviewer", "reason": "Checked against source"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "CONFIRMED"


def test_missing_signature_produces_anomaly_and_vendor_memo(tmp_path):
    client = app_client(tmp_path)

    response = stage_billing(client, "synthetic_set_3")

    assert response.status_code == 200
    body = response.json()
    codes = {item["code"] for item in body["anomalies"]}
    assert "unsigned_document" in codes
    assert "SYN-PO-4500303" in body["draft_vendor_memo"]
    assert "signature" in body["draft_vendor_memo"].lower()
    assert "SYN-PO-4500303" in body["executive_summary"]


def test_line_math_tool_reports_a_wrong_line_total(tmp_path):
    engine = InspectionAgentEngine(SQLiteRepository(str(tmp_path / "inspection.sqlite3")))
    extracted = {
        "invoice": {
            "invoice_number": "SYN-INV-900",
            "total": "1070.00",
            "items": [
                {"item_code": "A-1", "quantity": 2, "unit_price": "500.00", "discount_percent": 0, "line_total": "999.00"}
            ],
        }
    }

    findings = engine.verify_line_math_tool(extracted)

    assert any(item.code == "line_math_discrepancy" and "999" in item.detail for item in findings)


def think_response(payload):
    content = "<think>private chain of thought</think>\n" + json.dumps(payload)
    return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}]})


def live_handler(request):
    body = json.loads(request.content)
    prompt = body["messages"][-1]["content"]
    if "natural-language inspection policy" in prompt:
        return think_response(
            {"policies": [{"policy_index": 1, "status": "FAIL", "reason": "Total exceeds the policy limit"}]}
        )
    if "contextual anomalies" in prompt:
        return think_response(
            {
                "anomalies": [
                    {
                        "code": "llm_contract_risk",
                        "severity": "WARNING",
                        "title": "Contract value looks inconsistent",
                        "detail": "The invoice value is far above the contract band",
                        "evidence": "invoice.total",
                    }
                ]
            }
        )
    return think_response(
        {
            "executive_summary": "Live summary for SYN-INV-900.",
            "recommended_action": "Ask the vendor to confirm the value.",
            "draft_vendor_memo": "Dear vendor, please confirm the value on SYN-INV-900.",
        }
    )


def timeout_handler(request):
    raise httpx.ReadTimeout("synthetic timeout", request=request)


def live_profile():
    body = load_profile("image_vs_image.json")
    body["ai_policies"] = ["Invoice total must not exceed 1000 THB"]
    return ProfileDefinition.model_validate(body)


def live_extracted():
    return {
        "invoice": {
            "invoice_number": "SYN-INV-900",
            "purchase_order_number": "SYN-PO-900",
            "total": "5000.00",
            "items": [
                {"item_code": "A-1", "quantity": 2, "unit_price": "500.00", "discount_percent": 0, "line_total": "1000.00"}
            ],
        },
        "purchase_order": {
            "purchase_order_number": "SYN-PO-900",
            "total": "5000.00",
            "approver_signed": True,
        },
    }


def live_engine(tmp_path, transport):
    provider = LiveOpenAIReasoningProvider(
        "https://reasoning.example/v1",
        "sample-key",
        "sample-model",
        5.0,
        transport=httpx.MockTransport(transport),
    )
    return InspectionAgentEngine(
        repository=SQLiteRepository(str(tmp_path / "inspection.sqlite3")),
        reasoning_provider=provider,
        provider_mode="live",
    )


def baseline_checklist():
    return [
        ChecklistItem(
            rule_name="baseline_check",
            doc_1_value=True,
            reference_value=True,
            status=CheckStatus.PASS,
            reason="Synthetic baseline passed",
        )
    ]


def test_live_agent_strips_think_blocks_from_policies_anomalies_and_memo(tmp_path):
    engine = live_engine(tmp_path, live_handler)

    analysis = engine.analyze(live_profile(), live_extracted(), baseline_checklist())

    policy = analysis.policy_items[0]
    assert policy.rule_name == "ai_policy_1"
    assert policy.status == CheckStatus.FAIL
    assert policy.reason == "Total exceeds the policy limit"
    assert any(item.code == "llm_contract_risk" for item in analysis.anomalies)
    assert analysis.executive_summary == "Live summary for SYN-INV-900."
    assert analysis.draft_vendor_memo == "Dear vendor, please confirm the value on SYN-INV-900."
    rendered = json.dumps(
        {
            "policy": policy.reason,
            "anomalies": [item.model_dump() for item in analysis.anomalies],
            "summary": analysis.executive_summary,
            "memo": analysis.draft_vendor_memo,
        }
    )
    assert "private chain of thought" not in rendered
    assert any(step.step_type == "policy_check" for step in analysis.steps)


def test_live_agent_timeout_falls_back_without_raising(tmp_path):
    engine = live_engine(tmp_path, timeout_handler)

    analysis = engine.analyze(live_profile(), live_extracted(), baseline_checklist())

    assert analysis.policy_items[0].status == CheckStatus.FAIL
    assert analysis.executive_summary
    assert analysis.draft_vendor_memo
    assert "Subject:" in analysis.draft_vendor_memo
    assert "private chain of thought" not in (analysis.executive_summary or "")


def freight_extracted():
    return {
        "billing_note": {
            "invoice_number": "SYN-INV-201",
            "total": "5800.00",
            "notes": "Freight charge 450.00 THB included in invoice total",
            "items": [
                {"item_code": "BUY-MAT-902", "name": "Freight and Logistics Service", "quantity": 1, "unit_price": "5350.00", "line_total": "5350.00"}
            ],
        },
        "invoice": {
            "invoice_number": "SYN-INV-201",
            "purchase_order_number": "SYN-PO-4500201",
            "total": "5800.00",
            "invoice_date": "2026-11-10",
            "items": [
                {"item_code": "BUY-MAT-902", "name": "Freight and Logistics Service", "quantity": 1, "unit_price": "5350.00", "line_total": "5350.00"}
            ],
        },
        "purchase_order": {
            "purchase_order_number": "SYN-PO-4500201",
            "total": "5350.00",
            "purchase_order_date": "2026-11-08",
            "items": [
                {"item_code": "BUY-MAT-902", "name": "Freight and Logistics Service", "quantity": 1, "unit_price": "5350.00", "line_total": "5350.00"}
            ],
        },
    }


def failing_total_checklist():
    return [
        ChecklistItem(
            rule_name="total_match",
            doc_1_value="5800.00",
            reference_value="5350.00",
            status=CheckStatus.FAIL,
            reason="total does not match",
        )
    ]


def test_root_cause_tool_traces_a_freight_charge_in_a_document_note(tmp_path):
    engine = InspectionAgentEngine(SQLiteRepository(str(tmp_path / "inspection.sqlite3")))
    profile = ProfileDefinition.model_validate(load_profile("image_vs_image.json"))
    checklist = failing_total_checklist()

    analysis = engine.analyze(profile, freight_extracted(), checklist)

    findings = [item for item in analysis.anomalies if item.code == "cross_doc_root_cause"]
    assert len(findings) == 1
    assert "450.00" in findings[0].detail
    assert findings[0].remediation
    assert any(step.tool_name == "investigate_root_causes_tool" for step in analysis.steps)
    assert "root cause" in checklist[0].reason
    assert analysis.risk_level == "HIGH"
    assert len(analysis.executive_brief_lines) == 3


def test_chronological_anomaly_cites_both_dates_with_remediation(tmp_path):
    engine = InspectionAgentEngine(SQLiteRepository(str(tmp_path / "inspection.sqlite3")))
    profile = ProfileDefinition.model_validate(load_profile("image_vs_image.json"))
    extracted = {
        "invoice": {"invoice_number": "SYN-INV-202", "total": "1070.00", "invoice_date": "2026-11-05"},
        "purchase_order": {"purchase_order_number": "SYN-PO-4500202", "total": "1070.00", "purchase_order_date": "2026-11-12"},
    }

    analysis = engine.analyze(profile, extracted, [])

    findings = [item for item in analysis.anomalies if item.code == "chronological_order_violation"]
    assert findings
    assert "2026-11-05" in findings[0].detail and "2026-11-12" in findings[0].detail
    assert findings[0].remediation
    assert analysis.risk_level == "HIGH"


def test_weekend_policy_fails_on_a_saturday_document_date(tmp_path):
    engine = InspectionAgentEngine(SQLiteRepository(str(tmp_path / "inspection.sqlite3")))
    body = load_profile("image_to_record.json")
    body["ai_policies"] = ["No weekend submission: Saturday or Sunday dates must be rejected."]
    profile = ProfileDefinition.model_validate(body)

    items = engine.evaluate_policies(profile, {"date": "2026-11-28", "total": "100.00"})

    assert items[0].status == CheckStatus.FAIL
    assert "2026-11-28" in items[0].reason
    passing = engine.evaluate_policies(profile, {"date": "2026-11-27", "total": "100.00"})
    assert passing[0].status == CheckStatus.PASS


def test_clean_inspection_reports_low_risk_with_three_brief_lines(tmp_path):
    engine = InspectionAgentEngine(SQLiteRepository(str(tmp_path / "inspection.sqlite3")))
    profile = ProfileDefinition.model_validate(load_profile("image_vs_api.json"))
    checklist = [
        ChecklistItem(
            rule_name="asset_id_match",
            doc_1_value="A-1",
            reference_value="A-1",
            status=CheckStatus.PASS,
            reason="asset id matches",
        )
    ]

    analysis = engine.analyze(profile, {"asset_id": "A-1"}, checklist)

    assert analysis.risk_level == "LOW"
    assert len(analysis.executive_brief_lines) == 3
    assert all(line.strip() for line in analysis.executive_brief_lines)


def test_item_aliases_are_trimmed_deduplicated_and_reject_blank_entries():
    body = load_profile("image_vs_image.json")
    body["item_aliases"] = {"  Spray Cleaner Industrial  ": [" SPRAY CLEAN ", "SPRAY CLEAN"]}

    validated = ProfileDefinition.model_validate(body)

    assert validated.item_aliases == {"Spray Cleaner Industrial": ["SPRAY CLEAN"]}
    body["item_aliases"] = {"": ["SPRAY CLEAN"]}
    with pytest.raises(ValidationError):
        ProfileDefinition.model_validate(body)
    body["item_aliases"] = {"Spray Cleaner Industrial": ["   "]}
    with pytest.raises(ValidationError):
        ProfileDefinition.model_validate(body)


def has_thai(value):
    return isinstance(value, str) and any("\u0e00" <= character <= "\u0e7f" for character in value)


def stage_three_document_fixture(client, fixture_id, locale="en"):
    files = generate_synthetic_billing_set(fixture_id, "png")
    return client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": fixture_id,
            "locale": locale,
            "billing_note_image_base64": encode(files["billing_note"]),
            "invoice_image_base64": encode(files["invoice"]),
            "purchase_order_image_base64": encode(files["purchase_order"]),
        },
    )


def stage_thai_triage(client):
    files = generate_synthetic_billing_set("synthetic_set_1", "png")
    documents = [
        {"filename": "scan-1.png", "content_type": "image/png", "data_base64": encode(files["billing_note"])},
        {"filename": "scan-2.png", "content_type": "image/png", "data_base64": encode(files["invoice"])},
        {"filename": "scan-3.png", "content_type": "image/png", "data_base64": encode(files["purchase_order"])},
    ]
    return client.post(
        "/api/agent/triage",
        json={"documents": documents, "fixture_id": "auto_billing_3doc", "locale": "th"},
    )


def test_thai_locale_localizes_freight_and_backdated_image_vs_image(tmp_path):
    client = app_client(tmp_path)

    for fixture_id in ("freight_note_mismatch", "backdated_invoice"):
        response = stage_three_document_fixture(client, fixture_id, "th")
        assert response.status_code == 200
        body = response.json()
        assert body["locale"] == "th"
        assert body["risk_level"] == "HIGH"
        assert len(body["executive_brief_lines"]) == 3
        for line in body["executive_brief_lines"]:
            assert has_thai(line)
        assert has_thai(body["executive_summary"])
        assert has_thai(body["recommended_action"])
        assert has_thai(body["draft_vendor_memo"])
        assert "หัวเรื่อง:" in body["draft_vendor_memo"]
        assert "เรียนผู้ขาย" in body["draft_vendor_memo"]
        for anomaly in body["anomalies"]:
            assert has_thai(anomaly["title"])
            assert has_thai(anomaly["detail"])
            if anomaly.get("remediation"):
                assert has_thai(anomaly["remediation"])
        for step in body["agent_steps"]:
            assert has_thai(step["summary"])
        for item in body["checklist"]:
            assert has_thai(item["reason"])
        text = json.dumps(body, ensure_ascii=False)
        assert "Risk HIGH:" not in text
        assert "Primary finding:" not in text
        assert "Approver action before confirm:" not in text


def test_thai_locale_localizes_triage_recheck_and_copilot(tmp_path):
    client = app_client(tmp_path)
    staged = stage_thai_triage(client)
    assert staged.status_code == 200
    body = staged.json()
    inspection_id = body["inspection_id"]
    assert has_thai(body["triage"]["routing_reason"])
    assert has_thai(body["agent_steps"][0]["summary"])
    assert has_thai(body["agent_steps"][0]["output_summary"])

    rechecked = client.post(f"/api/inspections/{inspection_id}/recheck", json={"actor": "reviewer", "locale": "th"})
    assert rechecked.status_code == 200
    for item in rechecked.json()["checklist"]:
        assert has_thai(item["reason"])
    assert "Risk level:" not in rechecked.json()["checklist"][0]["reason"]

    copilot = client.post(
        f"/api/inspections/{inspection_id}/copilot",
        json={"actor": "reviewer", "message": "ยอดรวมตรงหรือไม่", "locale": "th"},
    )
    assert copilot.status_code == 200
    assert has_thai(copilot.json()["answer"])
    assert "Primary finding:" not in copilot.json()["answer"]

    memo = client.post(
        f"/api/inspections/{inspection_id}/draft-memo",
        json={"actor": "reviewer", "tone": "polite_vendor", "locale": "th"},
    )
    assert memo.status_code == 200
    assert has_thai(memo.json()["subject"])
    assert has_thai(memo.json()["body"])
    assert has_thai(memo.json()["recommended_action"])
    assert "Risk level:" not in memo.json()["body"]


def test_duplicate_history_aggregates_to_one_anomaly_and_root_cause_ranks_first(tmp_path):
    client = app_client(tmp_path)

    for _ in range(3):
        response = stage_three_document_fixture(client, "synthetic_set_1")
        assert response.status_code == 200
    duplicates = [item for item in response.json()["anomalies"] if item["code"] == "duplicate_document_history"]
    assert len(duplicates) == 1
    assert "2 stored inspection(s)" in duplicates[0]["detail"]

    first = stage_three_document_fixture(client, "freight_note_mismatch")
    second = stage_three_document_fixture(client, "freight_note_mismatch")
    assert first.status_code == 200
    assert second.status_code == 200
    body = second.json()
    duplicates = [item for item in body["anomalies"] if item["code"] == "duplicate_document_history"]
    assert len(duplicates) == 1
    assert "450.00" in body["executive_brief_lines"][1]
    assert body["executive_brief_lines"][1].startswith("Primary finding: Total mismatch traced")


def test_engine_accepts_a_thai_locale_without_changing_the_record_shape(tmp_path):
    engine = InspectionAgentEngine(SQLiteRepository(str(tmp_path / "inspection.sqlite3")))
    profile = ProfileDefinition.model_validate(load_profile("image_vs_api.json"))
    checklist = [
        ChecklistItem(
            rule_name="asset_id_match",
            doc_1_value="A-1",
            reference_value="A-1",
            status=CheckStatus.PASS,
            reason="asset id matches",
        )
    ]

    analysis = engine.analyze(profile, {"asset_id": "A-1"}, checklist, locale="th")

    assert analysis.risk_level == "LOW"
    assert len(analysis.executive_brief_lines) == 3
    assert all(has_thai(line) for line in analysis.executive_brief_lines)
    assert has_thai(analysis.executive_summary)
    assert has_thai(analysis.steps[0].summary)