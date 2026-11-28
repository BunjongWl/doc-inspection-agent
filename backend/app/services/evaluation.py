import base64
import csv
import gc
import io
import json
import struct
import time
import zlib
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.interfaces import OCRResult
from backend.app.providers.mock import MockReasoningProvider
from backend.app.repositories import SQLiteRepository
from backend.app.services.document_media import PNG_SIGNATURE, create_blank_pdf_bytes
from backend.app.services.image_to_record import ImageToRecordService
from backend.app.services.synthetic_samples import generate_synthetic_billing_set

DEFAULT_CASES_PATH = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "phase3_eval_cases.json"
DEFAULT_PROFILES_PATH = Path(__file__).resolve().parents[2] / "data" / "profiles"
PNG_BYTES = b"\x89PNG\r\n\x1a\nsynthetic-evaluation-image"
CORRUPT_PDF_BYTES = b"%PDF-1.7\nbroken"
AGENT_MODES = (
    "AGENT_TRIAGE",
    "AGENT_POLICY",
    "AGENT_ANOMALY",
    "AGENT_COPILOT",
    "AGENT_ROOT_CAUSE",
    "AGENT_CHRONO",
    "AGENT_SYNTHESIS",
    "AGENT_LEARN",
)
AI_POLICY_STATEMENTS = (
    "Every invoice must carry the tax invoice header",
    "Every invoice must be signed by the vendor",
)
ABBREVIATED_INVOICE = {
    "invoice_number": "SYN-INV-501",
    "purchase_order_number": "SYN-PO-4500501",
    "items": [
        {"name": "CLNR-IND", "quantity": 2, "unit_price": "250.00", "line_total": "500.00"}
    ],
    "total": "535.00",
}
ABBREVIATED_PURCHASE_ORDER = {
    "purchase_order_number": "SYN-PO-4500501",
    "items": [
        {
            "name": "Spray Cleaner Industrial",
            "quantity": 2,
            "unit_price": "250.00",
            "line_total": "500.00",
        }
    ],
    "total": "535.00",
}


class MissingRequesterOCRProvider:
    def extract(self, image_bytes: bytes, profile, fixture_id: str | None = None) -> OCRResult:
        if not image_bytes:
            raise ValueError("image input is empty")
        return OCRResult(
            profile_id=profile.profile_id,
            raw_text="Synthetic material request with one unreadable field",
            extracted_data={
                "date": "2026-11-26",
                "requester": None,
                "items": ["Sample Cable"],
                "quantity": [2],
                "unit": ["pieces"],
                "signature_present": True,
            },
            provider="mock-ocr-missing-field",
        )


class WeekendOverLimitReceiptOCRProvider:
    def extract(self, image_bytes: bytes, profile, fixture_id: str | None = None) -> OCRResult:
        if not image_bytes:
            raise ValueError("image input is empty")
        return OCRResult(
            profile_id=profile.profile_id,
            raw_text="Synthetic weekend travel receipt above the policy cap",
            extracted_data={
                "date": "2026-11-28",
                "requester": "Sample Requester",
                "items": ["Taxi fare"],
                "quantity": [1],
                "unit": ["trip"],
                "total": "2500.00",
                "signature_present": True,
            },
            provider="mock-ocr-weekend-over-limit",
        )


class AbbreviatedItemsOCRProvider:
    def extract(self, image_bytes: bytes, profile, fixture_id: str | None = None) -> OCRResult:
        if not image_bytes:
            raise ValueError("image input is empty")
        source = (
            ABBREVIATED_INVOICE
            if str(fixture_id or "").endswith("_invoice")
            else ABBREVIATED_PURCHASE_ORDER
        )
        return OCRResult(
            profile_id=profile.profile_id,
            raw_text="Synthetic abbreviated billing set",
            extracted_data=json.loads(json.dumps(source)),
            provider="mock-ocr-abbreviated-items",
        )


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    payload = chunk_type + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)


def _valid_png() -> bytes:
    header = _png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    scanline = b"\x00\x00\x00\x00"
    return PNG_SIGNATURE + header + _png_chunk(b"IDAT", zlib.compress(scanline)) + _png_chunk(b"IEND", b"")


def _encode_payload(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def _has_thai(value: Any) -> bool:
    return isinstance(value, str) and any("\u0e00" <= character <= "\u0e7f" for character in value)


def _build_app(settings: Settings, case: dict[str, Any]):
    if case.get("scenario") == "missing_field":
        image_to_record_service = ImageToRecordService(
            repository=SQLiteRepository(settings.database_path),
            profile_registry=ProfileRegistry(settings.profile_directory),
            ocr_provider=MissingRequesterOCRProvider(),
            reasoning_provider=MockReasoningProvider(),
            provider_mode=settings.provider_mode,
        )
        return create_app(settings=settings, image_to_record_service=image_to_record_service)
    if case.get("scenario") in {"prompt_to_profile_generator", "thai_prompt_to_profile_generator"}:
        image_to_record_service = ImageToRecordService(
            repository=SQLiteRepository(settings.database_path),
            profile_registry=ProfileRegistry(settings.profile_directory),
            ocr_provider=WeekendOverLimitReceiptOCRProvider(),
            reasoning_provider=MockReasoningProvider(),
            provider_mode=settings.provider_mode,
        )
        return create_app(settings=settings, image_to_record_service=image_to_record_service)
    return create_app(settings=settings)


def _stage_image_vs_image(client: TestClient, case: dict[str, Any]):
    scenario = case["scenario"]
    stage_locale = case.get("inspection_locale", "en")
    if case.get("documents"):
        media = create_blank_pdf_bytes() if case["media_format"] == "pdf" else _valid_png()
        documents = set(case["documents"])
        payload: dict[str, Any] = {"fixture_id": case["fixture_id"], "locale": stage_locale}
        if "billing_note" in documents:
            payload["billing_note_image_base64"] = _encode_payload(media)
        payload["invoice_image_base64"] = _encode_payload(media)
        if "purchase_order" in documents:
            payload["purchase_order_image_base64"] = _encode_payload(media)
        return client.post("/api/inspections/image-vs-image", json=payload)
    if case.get("omit_purchase_order_image"):
        files = generate_synthetic_billing_set(case["fixture_id"], case["media_format"])
        payload: dict[str, Any] = {
            "fixture_id": case["fixture_id"],
            "billing_note_image_base64": _encode_payload(files["billing_note"]),
            "invoice_image_base64": _encode_payload(files["invoice"]),
            "locale": stage_locale,
        }
        if case.get("purchase_order_number"):
            payload["purchase_order_number"] = case["purchase_order_number"]
        return client.post("/api/inspections/image-vs-image", json=payload)
    if scenario.startswith("synthetic_set_"):
        files = generate_synthetic_billing_set(scenario, case["media_format"])
        response = client.post(
            "/api/inspections/image-vs-image",
            json={
                "fixture_id": case["fixture_id"],
                "billing_note_image_base64": _encode_payload(files["billing_note"]),
                "invoice_image_base64": _encode_payload(files["invoice"]),
                "purchase_order_image_base64": _encode_payload(files["purchase_order"]),
                "locale": stage_locale,
            },
        )
        return response
    media = create_blank_pdf_bytes() if case["media_format"] == "pdf" else PNG_BYTES
    response = client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": case["fixture_id"],
            "invoice_image_base64": _encode_payload(media),
            "purchase_order_image_base64": _encode_payload(media),
            "locale": stage_locale,
        },
    )
    return response


def _stage_image_vs_api(client: TestClient, case: dict[str, Any]):
    media = create_blank_pdf_bytes() if case["media_format"] == "pdf" else PNG_BYTES
    payload: dict[str, Any] = {
        "fixture_id": case["fixture_id"],
        "image_base64": _encode_payload(media),
    }
    if case.get("contract_no"):
        payload["contract_no"] = case["contract_no"]
    return client.post("/api/inspections/image-vs-api", json=payload)


def _stage_image_to_record(client: TestClient, case: dict[str, Any]):
    if case["scenario"] == "corrupt_pdf":
        return client.post(
            "/api/inspections/image-to-record",
            content=CORRUPT_PDF_BYTES,
            headers={"content-type": "application/pdf"},
        )
    media = create_blank_pdf_bytes() if case["media_format"] == "pdf" else _valid_png()
    content_type = "application/pdf" if case["media_format"] == "pdf" else "image/png"
    return client.post(
        "/api/inspections/image-to-record",
        content=media,
        headers={"content-type": content_type},
    )


def _stage_agent_triage(client: TestClient, case: dict[str, Any]):
    media_format = case["media_format"]
    extension = "pdf" if media_format == "pdf" else "png"
    content_type = "application/pdf" if media_format == "pdf" else "image/png"
    fixture_id = case.get("fixture_id")
    files = generate_synthetic_billing_set(fixture_id, media_format) if fixture_id else {}
    documents = []
    for index, role in enumerate(case["documents"], start=1):
        content = files[role] if role in files else _valid_png()
        documents.append(
            {
                "filename": f"scan-{index}.{extension}",
                "content_type": content_type,
                "data_base64": _encode_payload(content),
            }
        )
    payload: dict[str, Any] = {"documents": documents}
    if case.get("triage_fixture_id"):
        payload["fixture_id"] = case["triage_fixture_id"]
    return client.post("/api/agent/triage", json=payload)


def _stage_agent_case(client: TestClient, case: dict[str, Any], detail: dict[str, Any]):
    mode = case["mode"]
    if mode == "AGENT_POLICY":
        return _stage_image_vs_image(client, case)
    if mode in {"AGENT_ROOT_CAUSE", "AGENT_CHRONO"}:
        return _stage_image_vs_image(client, case)
    if mode == "AGENT_SYNTHESIS":
        return _stage_agent_synthesis(client, case, detail)
    if mode == "AGENT_LEARN":
        return _stage_agent_learn(client, case, detail)
    return _stage_agent_triage(client, case)


def _stage_agent_synthesis(client: TestClient, case: dict[str, Any], detail: dict[str, Any]):
    profile_id = case.get("synthesis_profile_id") or "IMAGE_TO_RECORD"
    response = client.post(
        f"/api/profiles/{profile_id}/synthesize",
        json={
            "prompt": case["synthesis_prompt"],
            "locale": case.get("synthesis_locale", "en"),
        },
    )
    detail["synthesis_status"] = response.status_code
    if response.status_code == 200:
        body = response.json()
        draft = body.get("draft_profile") or {}
        detail["synthesis_policies"] = list(draft.get("ai_policies") or [])
        detail["synthesis_policy_count"] = len(detail["synthesis_policies"])
        detail["synthesis_change_count"] = len(body.get("applied_changes") or [])
        saved = client.put(f"/api/profiles/{profile_id}", json=draft)
        detail["synthesis_save_status"] = saved.status_code
    stage_locale = case.get("stage_locale", "en")
    if case["media_format"] == "pdf":
        return client.post(
            "/api/inspections/image-to-record",
            content=create_blank_pdf_bytes(),
            headers={"content-type": "application/pdf"},
            params={"locale": stage_locale},
        )
    return client.post(
        "/api/inspections/image-to-record",
        content=_valid_png(),
        headers={"content-type": "image/png"},
        params={"locale": stage_locale},
    )


def _stage_abbreviated_inspection(client: TestClient, case: dict[str, Any]):
    media = create_blank_pdf_bytes() if case["media_format"] == "pdf" else _valid_png()
    return client.post(
        "/api/inspections/image-vs-image",
        json={
            "fixture_id": case["fixture_id"],
            "invoice_image_base64": _encode_payload(media),
            "purchase_order_image_base64": _encode_payload(media),
        },
    )


def _stage_agent_learn(client: TestClient, case: dict[str, Any], detail: dict[str, Any]):
    service = client.app.state.image_vs_image_service
    original_provider = service.ocr_provider
    service.ocr_provider = AbbreviatedItemsOCRProvider()
    try:
        seeded = _stage_abbreviated_inspection(client, case)
        seeded_body = seeded.json() if seeded.status_code == 200 else {}
        detail["learning_seed_status"] = seeded_body.get("overall_status")
        inspection_id = seeded_body.get("inspection_id")
        edit_statuses = []
        for _ in range(int(case.get("learning_edit_repeats", 2))):
            response = client.patch(
                f"/api/inspections/{inspection_id}/fields",
                json={
                    "field": "invoice.items",
                    "value": case["learning_edits"],
                    "actor": f"eval-{case['test_id']}",
                    "reason": "Evaluation alias correction",
                },
            )
            edit_statuses.append(response.status_code)
        detail["learning_edit_statuses"] = edit_statuses
        learned = client.get("/api/profiles/IMAGE_VS_IMAGE/learn-corrections?locale=en")
        learned_body = learned.json() if learned.status_code == 200 else {}
        suggestions = learned_body.get("suggestions") or []
        detail["learning_status"] = learned.status_code
        detail["learning_edit_count"] = learned_body.get("total_field_edits")
        detail["learning_suggestion_count"] = len(suggestions)
        aliases: dict[str, list[str]] = {}
        for suggestion in suggestions:
            if suggestion.get("kind") == "item_alias":
                aliases.setdefault(suggestion["canonical_item"], []).append(suggestion["alias_value"])
        detail["learning_alias_count"] = sum(len(values) for values in aliases.values())
        profile = client.get("/api/profiles/IMAGE_VS_IMAGE").json()
        profile["item_aliases"] = aliases
        saved = client.put("/api/profiles/IMAGE_VS_IMAGE", json=profile)
        detail["learning_profile_save_status"] = saved.status_code
        return _stage_abbreviated_inspection(client, case)
    finally:
        service.ocr_provider = original_provider


def _stage_case(client: TestClient, case: dict[str, Any], detail: dict[str, Any]):
    mode = case["mode"]
    if mode in AGENT_MODES:
        return _stage_agent_case(client, case, detail)
    if mode == "IMAGE_VS_IMAGE":
        return _stage_image_vs_image(client, case)
    if mode == "IMAGE_VS_API":
        return _stage_image_vs_api(client, case)
    if mode == "IMAGE_TO_RECORD":
        return _stage_image_to_record(client, case)
    raise ValueError(f"unknown evaluation mode: {mode}")


def _run_follow_up(client: TestClient, case: dict[str, Any], inspection_id: str) -> tuple[bool, dict[str, Any]]:
    follow_up = case["follow_up_review"]
    actor = f"eval-{case['test_id']}"
    detail: dict[str, Any] = {}
    matched = True
    if follow_up.get("premature_confirm"):
        response = client.post(
            f"/api/inspections/{inspection_id}/confirm",
            json={"action": "confirm", "actor": actor, "reason": "Evaluation premature confirmation"},
        )
        detail["premature_confirm_status"] = response.status_code
        matched = matched and response.status_code == 409
    edit_statuses = []
    for edit in follow_up.get("edits", []):
        response = client.patch(
            f"/api/inspections/{inspection_id}/fields",
            json={
                "field": edit["field"],
                "value": edit["value"],
                "actor": actor,
                "reason": "Evaluation correction",
            },
        )
        edit_statuses.append(response.status_code)
        matched = matched and response.status_code == 200
    if edit_statuses:
        detail["edit_statuses"] = edit_statuses
    if follow_up.get("recheck"):
        response = client.post(f"/api/inspections/{inspection_id}/recheck", json={"actor": actor})
        detail["recheck_status"] = response.status_code
        recheck_body = response.json() if response.status_code == 200 else {}
        detail["recheck_overall_status"] = recheck_body.get("status")
        matched = matched and response.status_code == 200 and recheck_body.get("status") == "READY_TO_APPROVE"
    if follow_up.get("confirm"):
        response = client.post(
            f"/api/inspections/{inspection_id}/confirm",
            json={"action": "confirm", "actor": actor, "reason": "Evaluation human confirmation"},
        )
        detail["confirm_status"] = response.status_code
        confirm_body = response.json() if response.status_code == 200 else {}
        detail["confirm_overall_status"] = confirm_body.get("status")
        matched = matched and response.status_code == 200 and confirm_body.get("status") == "CONFIRMED"
    return matched, detail


def _run_agent_probes(
    client: TestClient,
    case: dict[str, Any],
    inspection_id: str,
    body: dict[str, Any],
    stage_detail: dict[str, Any] | None = None,
) -> tuple[bool, dict[str, Any]]:
    probes = case.get("agent_probes") or {}
    detail: dict[str, Any] = {}
    matched = True
    if probes.get("expect_profile_id"):
        profile_id = (body.get("triage") or {}).get("detected_profile_id")
        detail["detected_profile_id"] = profile_id
        matched = matched and profile_id == probes["expect_profile_id"]
    if probes.get("expect_auto_lookup"):
        auto_lookup = (body.get("triage") or {}).get("auto_lookup_used")
        detail["auto_lookup_used"] = auto_lookup
        matched = matched and auto_lookup is True
    if probes.get("expect_step_tool"):
        tool_names = [step.get("tool_name") for step in body.get("agent_steps") or []]
        detail["agent_step_tools"] = tool_names
        matched = matched and probes["expect_step_tool"] in tool_names
    if probes.get("expect_anomaly_code"):
        anomaly_codes = [item.get("code") for item in body.get("anomalies") or []]
        detail["anomaly_codes"] = anomaly_codes
        matched = matched and probes["expect_anomaly_code"] in anomaly_codes
    if probes.get("expect_anomaly_detail_contains") or probes.get("expect_remediation"):
        anomaly = next(
            (
                item
                for item in body.get("anomalies") or []
                if item.get("code") == probes.get("expect_anomaly_code")
            ),
            None,
        )
        detail["anomaly_detail"] = anomaly.get("detail") if anomaly else None
        for token in probes.get("expect_anomaly_detail_contains") or []:
            matched = matched and anomaly is not None and token in (anomaly.get("detail") or "")
        if probes.get("expect_remediation"):
            matched = matched and anomaly is not None and bool(
                (anomaly.get("remediation") or "").strip()
            )
    if probes.get("expect_risk_level"):
        detail["risk_level"] = body.get("risk_level")
        matched = matched and body.get("risk_level") == probes["expect_risk_level"]
    if probes.get("expect_brief_lines"):
        brief = body.get("executive_brief_lines") or []
        detail["executive_brief_line_count"] = len(brief)
        detail["executive_brief_lines"] = brief
        matched = matched and len(brief) == int(probes["expect_brief_lines"])
        matched = matched and all(str(line).strip() for line in brief)
    if probes.get("expect_thai_brief"):
        brief = body.get("executive_brief_lines") or []
        detail["thai_brief"] = all(_has_thai(line) for line in brief)
        matched = matched and bool(brief) and detail["thai_brief"]
    if probes.get("expect_brief_line_contains"):
        brief = body.get("executive_brief_lines") or []
        for index, token in probes["expect_brief_line_contains"].items():
            position = int(index)
            matched = matched and position < len(brief) and token in str(brief[position])
    if probes.get("expect_thai_anomalies"):
        anomalies = body.get("anomalies") or []
        detail["thai_anomalies"] = all(
            _has_thai(item.get("title")) and _has_thai(item.get("detail")) for item in anomalies
        )
        matched = matched and bool(anomalies) and detail["thai_anomalies"]
    if probes.get("expect_thai_agent_steps"):
        steps = body.get("agent_steps") or []
        detail["thai_agent_steps"] = all(_has_thai(step.get("summary")) for step in steps)
        matched = matched and bool(steps) and detail["thai_agent_steps"]
    if probes.get("expect_thai_checklist_reasons"):
        checklist = body.get("checklist") or []
        detail["thai_checklist"] = all(_has_thai(item.get("reason")) for item in checklist)
        matched = matched and bool(checklist) and detail["thai_checklist"]
    if probes.get("expect_synthesis_policies_thai"):
        policies = (stage_detail or {}).get("synthesis_policies") or []
        detail["synthesis_policies_thai"] = all(_has_thai(policy) for policy in policies)
        matched = matched and bool(policies) and detail["synthesis_policies_thai"]
    if probes.get("draft_memo"):
        response = client.post(
            f"/api/inspections/{inspection_id}/draft-memo",
            json={
                "actor": f"eval-{case['test_id']}",
                "tone": "polite_vendor",
                "locale": probes.get("draft_memo_locale", "en"),
            },
        )
        memo = response.json() if response.status_code == 200 else {}
        detail["draft_memo_status"] = response.status_code
        detail["draft_memo_body_chars"] = len(memo.get("body") or "")
        matched = matched and response.status_code == 200 and bool((memo.get("body") or "").strip())
        if probes.get("expect_memo_thai"):
            detail["memo_thai"] = _has_thai(memo.get("body"))
            matched = matched and detail["memo_thai"]
        for token in probes.get("forbid_memo_contains") or []:
            memo_text = f"{memo.get('subject') or ''}\n{memo.get('body') or ''}"
            matched = matched and token not in memo_text
    if probes.get("copilot"):
        response = client.post(
            f"/api/inspections/{inspection_id}/copilot",
            json={
                "actor": f"eval-{case['test_id']}",
                "message": probes.get("message") or "Why did this record need review?",
                "locale": probes.get("copilot_locale", "en"),
            },
        )
        answer = response.json() if response.status_code == 200 else {}
        events = answer.get("audit_events") or []
        last_event = events[-1] if events else {}
        tools_used = answer.get("tools_used") or []
        detail["copilot_status"] = response.status_code
        detail["copilot_answer_chars"] = len(answer.get("answer") or "")
        detail["copilot_tools_used"] = tools_used
        detail["copilot_last_event"] = last_event.get("event_type")
        matched = matched and response.status_code == 200 and bool((answer.get("answer") or "").strip())
        matched = matched and last_event.get("event_type") == "agent_copilot"
        if probes.get("expect_copilot_thai"):
            detail["copilot_thai"] = _has_thai(answer.get("answer"))
            matched = matched and detail["copilot_thai"]
        for token in probes.get("forbid_copilot_contains") or []:
            matched = matched and token not in (answer.get("answer") or "")
        for tool_name in probes.get("expect_tools") or []:
            matched = matched and tool_name in tools_used
    return matched, detail


def _run_case(
    case: dict[str, Any],
    settings: Settings,
    policy_profile_directory: Path | None = None,
    temp_profile_directory: Path | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    case_settings = settings
    if temp_profile_directory is not None:
        case_settings = replace(settings, profile_directory=str(temp_profile_directory))
    elif case.get("use_policy_profile") and policy_profile_directory is not None:
        case_settings = replace(settings, profile_directory=str(policy_profile_directory))
    with TestClient(_build_app(case_settings, case)) as client:
        stage_detail: dict[str, Any] = {}
        response = _stage_case(client, case, stage_detail)
        inspection_id = response.json().get("inspection_id") if response.status_code == 200 else None
        row: dict[str, Any] = {
            "test_id": case["test_id"],
            "mode": case["mode"],
            "media_format": case["media_format"],
            "scenario": case["scenario"],
            "expected_http_status": case["expected_http_status"],
            "actual_http_status": response.status_code,
            "expected_overall_status": case.get("expected_overall_status"),
            "actual_overall_status": None,
            "check_matches": "0/0",
            "checks": {},
            "follow_up": dict(stage_detail),
            "inspection_id": inspection_id,
            "expect_in_csv": case["expect_in_csv"],
            "in_csv": False,
            "in_json": False,
        }
        matched = response.status_code == case["expected_http_status"]
        if response.status_code == 200:
            body = response.json()
            row["actual_overall_status"] = body.get("overall_status")
            matched = matched and body.get("overall_status") == case.get("expected_overall_status")
            expected_checks = case.get("expected_check_statuses", {})
            actual_checks = {item["rule_name"]: item["status"] for item in body.get("checklist", [])}
            row["checks"] = actual_checks
            matched_checks = sum(1 for name, status in expected_checks.items() if actual_checks.get(name) == status)
            row["check_matches"] = f"{matched_checks}/{len(expected_checks)}"
            matched = matched and matched_checks == len(expected_checks)
            probe_matched, probe_detail = _run_agent_probes(
                client, case, inspection_id, body, stage_detail
            )
            if probe_detail:
                row["follow_up"].update(probe_detail)
            matched = matched and probe_matched
            follow_up = case.get("follow_up_review")
            if follow_up:
                follow_up_matched, follow_up_detail = _run_follow_up(client, case, inspection_id)
                row["follow_up"].update(follow_up_detail)
                matched = matched and follow_up_matched
        row["matched"] = matched
        row["latency_sec"] = round(time.perf_counter() - started, 4)
        return row


def _read_confirmed_csv(settings: Settings) -> list[dict[str, str]]:
    with TestClient(create_app(settings=settings)) as client:
        response = client.get("/api/exports/confirmed.csv")
        if response.status_code != 200:
            raise ValueError(f"confirmed.csv returned HTTP {response.status_code}")
        return list(csv.DictReader(io.StringIO(response.text, newline="")))


def _read_confirmed_json(settings: Settings) -> list[dict[str, Any]]:
    with TestClient(create_app(settings=settings)) as client:
        response = client.get("/api/exports/confirmed.json")
        if response.status_code != 200:
            raise ValueError(f"confirmed.json returned HTTP {response.status_code}")
        return list(response.json()["records"])


def _prepare_profile_directory(workspace: Path, name: str) -> Path:
    target = workspace / name
    target.mkdir(parents=True, exist_ok=True)
    for source_path in DEFAULT_PROFILES_PATH.glob("*.json"):
        target.joinpath(source_path.name).write_text(
            source_path.read_text(encoding="utf-8"), encoding="utf-8"
        )
    return target


def _prepare_policy_profile_directory(workspace: Path) -> Path:
    target = _prepare_profile_directory(workspace, "profiles-policy")
    profile_path = target / "image_vs_image.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    profile["ai_policies"] = list(AI_POLICY_STATEMENTS)
    profile_path.write_text(
        json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return target


def run_phase3_evaluation(cases_path: str | Path | None = None) -> dict[str, Any]:
    cases_file = Path(cases_path) if cases_path is not None else DEFAULT_CASES_PATH
    cases = json.loads(cases_file.read_text(encoding="utf-8"))["cases"]
    started = time.perf_counter()
    with TemporaryDirectory(prefix="phase3-eval-") as workspace:
        settings = Settings(database_path=str(Path(workspace) / "inspection.sqlite3"), provider_mode="mock")
        policy_profile_directory = (
            _prepare_policy_profile_directory(Path(workspace))
            if any(case.get("use_policy_profile") for case in cases)
            else None
        )
        temp_profile_directories = {
            case["test_id"]: _prepare_profile_directory(
                Path(workspace), f"profiles-{case['test_id'].lower()}"
            )
            for case in cases
            if case.get("use_temp_profiles")
        }
        rows = [
            _run_case(
                case,
                settings,
                policy_profile_directory,
                temp_profile_directories.get(case["test_id"]),
            )
            for case in cases
        ]
        csv_rows = _read_confirmed_csv(settings)
        json_rows = _read_confirmed_json(settings)
        csv_actors = {row["confirmation_actor"] for row in csv_rows}
        json_actors = {row["confirmation_actor"] for row in json_rows}
        expected_actors = {f"eval-{case['test_id']}" for case in cases if case["expect_in_csv"]}
        for row in rows:
            actor = f"eval-{row['test_id']}"
            row["in_csv"] = actor in csv_actors
            row["in_json"] = actor in json_actors
            if row["in_csv"] != row["expect_in_csv"] or row["in_json"] != row["expect_in_csv"]:
                row["matched"] = False
        summary = {
            "matched_count": sum(1 for row in rows if row["matched"]),
            "total_cases": len(rows),
            "confirmed_csv_rows": len(csv_rows),
            "confirmed_json_rows": len(json_rows),
            "unconfirmed_csv_rows": sum(1 for row in csv_rows if row["confirmation_actor"] not in expected_actors),
            "unconfirmed_json_rows": sum(1 for row in json_rows if row["confirmation_actor"] not in expected_actors),
            "total_latency_sec": round(time.perf_counter() - started, 4),
            "database_path": settings.database_path,
            "cases_path": str(cases_file),
            "cases": rows,
        }
        gc.collect()
    return summary


def format_evaluation_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "| Test ID | Mode | Scenario | Expected HTTP | Actual HTTP | Expected status | Actual status | Checks matched | Latency (s) | In CSV |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in summary["cases"]:
        lines.append(
            "| {test_id} | {mode} | {scenario} | {expected_http_status} | {actual_http_status} | "
            "{expected_status} | {actual_status} | {check_matches} | {latency_sec} | {in_csv} |".format(
                test_id=row["test_id"],
                mode=row["mode"],
                scenario=row["scenario"],
                expected_http_status=row["expected_http_status"],
                actual_http_status=row["actual_http_status"],
                expected_status=row["expected_overall_status"] or "n/a",
                actual_status=row["actual_overall_status"] or "n/a",
                check_matches=row["check_matches"],
                latency_sec=row["latency_sec"],
                in_csv="yes" if row["in_csv"] else "no",
            )
        )
    lines.append("")
    lines.append(
        f"matched {summary['matched_count']}/{summary['total_cases']}; "
        f"confirmed CSV rows {summary['confirmed_csv_rows']}; "
        f"unconfirmed CSV rows {summary['unconfirmed_csv_rows']}."
    )
    return "\n".join(lines) + "\n"
