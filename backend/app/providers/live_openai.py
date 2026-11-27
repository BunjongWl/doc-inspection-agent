import base64
import json
import re
from typing import Any

import httpx

from backend.app.contracts import (
    CheckStatus,
    ChecklistItem,
    InspectionResult,
    OverallStatus,
    ProfileDefinition,
)
from backend.app.providers.interfaces import OCRResult

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)
ITEM_FIELDS = (
    "item_code",
    "name",
    "quantity",
    "unit",
    "unit_price",
    "discount_percent",
    "line_total",
)
ROLE_FIELDS = {
    "billing_note": ("invoice_number", "total"),
    "invoice": ("invoice_number", "purchase_order_number", "total", "is_tax_invoice", "items"),
    "purchase_order": ("purchase_order_number", "total", "approver_signed", "items"),
}


def _endpoint(api_base: str) -> str:
    base = api_base.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def _role_for(fixture_id: str | None) -> str:
    if not fixture_id:
        return "document"
    for role in ("billing_note", "invoice", "purchase_order"):
        if fixture_id.endswith(role):
            return role
    return "document"


def _extraction_prompt(profile: ProfileDefinition, role: str) -> str:
    fields = ROLE_FIELDS.get(role, tuple(profile.fields))
    extra = ""
    if "items" in fields:
        extra = f' Each row of "items" carries {", ".join(ITEM_FIELDS)}.'
    return (
        "Read this one business document and return one JSON object and nothing else. "
        f"The document role is {role}. "
        f"Return these keys: {', '.join(fields)}.{extra} "
        'Set "is_tax_invoice" to false when the page shows "ไม่ใช่ใบกำกับภาษี". '
        "Use null for a value the page does not show and never invent a value."
    )


def _reasoning_prompt(profile: ProfileDefinition, ocr_result: OCRResult) -> str:
    return (
        "Compare the extracted document values with the profile rules and return one JSON object "
        "and nothing else. The object carries overall_status (READY_TO_APPROVE or NEEDS_REVIEW) and "
        "checklist, a list of objects with rule_name, doc_1_value, reference_value, status "
        "(PASS, FAIL or WARNING) and reason. Never return READY_TO_APPROVE when a required field is "
        "missing. Profile fields: "
        f"{', '.join(profile.fields)}. Profile rules: "
        f"{json.dumps([rule.model_dump() for rule in profile.rules], ensure_ascii=False)}. "
        "Extracted values: "
        f"{json.dumps(ocr_result.extracted_data, ensure_ascii=False)}."
    )


def _strip_fences(text: str) -> str:
    cleaned = THINK_BLOCK.sub("", text).strip()
    if "```" not in cleaned:
        return cleaned
    blocks = [part.strip() for part in cleaned.split("```") if part.strip()]
    if not blocks:
        return cleaned
    candidate = blocks[-1]
    if candidate.lower().startswith("json"):
        candidate = candidate[4:].lstrip()
    return candidate


def _parse_content(content: str) -> dict[str, Any]:
    text = _strip_fences(content)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("model content carries no JSON object")
        parsed = json.loads(text[start:end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("model content is not a JSON object")
    return parsed


def _is_present(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict, set, frozenset)):
        return len(value) > 0
    return True


def _required_fields(profile: ProfileDefinition) -> list[str]:
    for rule in profile.rules:
        required = rule.model_dump().get("required_fields")
        if required:
            return list(required)
    return list(profile.fields)


def _safe_reason(error: Exception) -> str:
    if isinstance(error, httpx.TimeoutException):
        return "the provider timed out"
    if isinstance(error, httpx.HTTPStatusError):
        return f"the provider returned HTTP {error.response.status_code}"
    if isinstance(error, httpx.HTTPError):
        return "the provider request failed"
    return f"the provider returned an unusable response ({error})"


class _OpenAICompatibleProvider:
    def __init__(
        self,
        api_base: str,
        api_key: str,
        model: str,
        timeout_sec: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ):
        self.api_base = (api_base or "").strip()
        self.api_key = (api_key or "").strip()
        self.model = (model or "").strip()
        self.timeout_sec = float(timeout_sec)
        self.transport = transport

    @property
    def configured(self) -> bool:
        return bool(self.api_base and self.model)

    def _headers(self) -> dict[str, str]:
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        return headers

    def _post(self, messages: list[dict[str, Any]], max_tokens: int) -> str:
        payload = {"model": self.model, "messages": messages, "max_tokens": max_tokens}
        with httpx.Client(timeout=self.timeout_sec, transport=self.transport) as client:
            response = client.post(_endpoint(self.api_base), json=payload, headers=self._headers())
            response.raise_for_status()
            data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise ValueError("the model returned no choices")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if content is None:
            raise ValueError(f"the model returned no content (finish_reason: {choices[0].get('finish_reason')})")
        if not isinstance(content, str):
            raise ValueError("the model content is not text")
        return content


class LiveOpenAIOCRProvider(_OpenAICompatibleProvider):
    def extract(
        self,
        image_bytes: bytes,
        profile: ProfileDefinition,
        fixture_id: str | None = None,
    ) -> OCRResult:
        if not image_bytes:
            raise ValueError("image input is empty")
        if not self.configured:
            return self._error_result(profile, "the OCR endpoint is not configured")
        role = _role_for(fixture_id)
        encoded = base64.b64encode(image_bytes).decode("ascii")
        messages = [
            {
                "role": "system",
                "content": "You extract structured JSON from one business document. Return only JSON.",
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": _extraction_prompt(profile, role)},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
                ],
            },
        ]
        try:
            content = self._post(messages, 2048)
            extracted = _parse_content(content)
        except (httpx.HTTPError, ValueError) as error:
            return self._error_result(profile, f"OCR provider failed: {_safe_reason(error)}")
        return OCRResult(
            profile_id=profile.profile_id,
            raw_text=json.dumps(extracted, ensure_ascii=False),
            extracted_data=extracted,
            provider="live-ocr",
        )

    def _error_result(self, profile: ProfileDefinition, reason: str) -> OCRResult:
        return OCRResult(
            profile_id=profile.profile_id,
            raw_text="",
            extracted_data={"_provider_error": reason},
            provider="live-ocr-error",
        )


class LiveOpenAIReasoningProvider(_OpenAICompatibleProvider):
    def evaluate(self, profile: ProfileDefinition, ocr_result: OCRResult) -> InspectionResult:
        if ocr_result.profile_id != profile.profile_id:
            raise ValueError("OCR result profile_id does not match selected profile")
        provider_error = ocr_result.extracted_data.get("_provider_error")
        if provider_error:
            return self._fallback(profile, ocr_result, str(provider_error))
        if not self.configured:
            return self._fallback(profile, ocr_result, "the LLM endpoint is not configured")
        messages = [
            {
                "role": "system",
                "content": "You evaluate one document against its inspection rules. Return only JSON.",
            },
            {"role": "user", "content": _reasoning_prompt(profile, ocr_result)},
        ]
        try:
            content = self._post(messages, 2048)
            evaluated = _parse_content(content)
            checklist = self._checklist(evaluated)
        except (httpx.HTTPError, ValueError) as error:
            return self._fallback(profile, ocr_result, f"LLM provider failed: {_safe_reason(error)}")
        return self._result(profile, ocr_result, evaluated, checklist)

    def _checklist(self, evaluated: dict[str, Any]) -> list[ChecklistItem]:
        raw_items = evaluated.get("checklist")
        if not isinstance(raw_items, list) or not raw_items:
            raise ValueError("the model returned an empty checklist")
        checklist = []
        for raw in raw_items:
            if not isinstance(raw, dict):
                raise ValueError("a checklist item is not a JSON object")
            rule_name = raw.get("rule_name")
            reason = raw.get("reason")
            if not isinstance(rule_name, str) or not rule_name.strip():
                raise ValueError("a checklist item has no rule_name")
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError("a checklist item has no reason")
            checklist.append(
                ChecklistItem(
                    rule_name=rule_name,
                    doc_1_value=raw.get("doc_1_value"),
                    reference_value=raw.get("reference_value"),
                    status=CheckStatus(str(raw.get("status"))),
                    reason=reason,
                )
            )
        return checklist

    def _result(
        self,
        profile: ProfileDefinition,
        ocr_result: OCRResult,
        evaluated: dict[str, Any],
        checklist: list[ChecklistItem],
    ) -> InspectionResult:
        present_names = {item.rule_name for item in checklist}
        missing = [field for field in _required_fields(profile) if not _is_present(ocr_result.extracted_data.get(field))]
        for field in missing:
            rule_name = f"{field}_required"
            if rule_name not in present_names:
                checklist.append(
                    ChecklistItem(
                        rule_name=rule_name,
                        doc_1_value=ocr_result.extracted_data.get(field),
                        reference_value=None,
                        status=CheckStatus.WARNING,
                        reason="Required value is missing",
                    )
                )
                present_names.add(rule_name)
        claimed = str(evaluated.get("overall_status") or "")
        ready = (
            claimed == OverallStatus.READY_TO_APPROVE.value
            and not missing
            and checklist
            and all(item.status == CheckStatus.PASS for item in checklist)
        )
        return InspectionResult(
            profile_id=profile.profile_id,
            mode=profile.mode,
            overall_status=OverallStatus.READY_TO_APPROVE if ready else OverallStatus.NEEDS_REVIEW,
            extracted_data=ocr_result.extracted_data,
            checklist=checklist,
            processing_node="live-ocr+live-reasoning",
            latency_sec=0,
            field_evidence=ocr_result.field_evidence,
        )

    def _fallback(self, profile: ProfileDefinition, ocr_result: OCRResult, reason: str) -> InspectionResult:
        checklist = [
            ChecklistItem(
                rule_name="provider_status",
                doc_1_value=None,
                reference_value=None,
                status=CheckStatus.WARNING,
                reason=f"Live reasoning is unavailable; deterministic checks ran instead: {reason}",
            )
        ]
        for field in _required_fields(profile):
            present = _is_present(ocr_result.extracted_data.get(field))
            checklist.append(
                ChecklistItem(
                    rule_name=f"{field}_required",
                    doc_1_value=ocr_result.extracted_data.get(field),
                    reference_value=None,
                    status=CheckStatus.PASS if present else CheckStatus.WARNING,
                    reason="Extracted value is present" if present else "Required value is missing",
                )
            )
        return InspectionResult(
            profile_id=profile.profile_id,
            mode=profile.mode,
            overall_status=OverallStatus.NEEDS_REVIEW,
            extracted_data=ocr_result.extracted_data,
            checklist=checklist,
            processing_node="live-reasoning+deterministic-checks",
            latency_sec=0,
            field_evidence=ocr_result.field_evidence,
        )
