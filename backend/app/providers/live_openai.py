import base64
import json
import re
from typing import Any
from urllib.parse import urlsplit

import httpx

from backend.app.contracts import (
    CheckStatus,
    ChecklistItem,
    InspectionResult,
    OverallStatus,
    ProfileDefinition,
    is_rule_enabled,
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
    "billing_note": ("invoice_number", "total", "signed"),
    "invoice": ("invoice_number", "purchase_order_number", "total", "is_tax_invoice", "signed", "items"),
    "purchase_order": ("purchase_order_number", "total", "approver_signed", "items"),
}
TYPHOON_OCR_V15_PROMPT = (
    "Extract all text from the image.\n\n"
    "Instructions:\n"
    "- Extract every piece of text visible on the page, including headers, line items, totals, "
    "footnotes, stamps and handwritten notes.\n"
    "- Preserve the natural reading order of the page and keep the original Thai and English text "
    "exactly as printed.\n"
    "- Do not summarize, translate, correct, or add any text that is not visible in the image.\n"
    "- Keep every number, date, code and unit exactly as printed, including its separators.\n\n"
    "Formatting Rules:\n"
    "- Use Markdown headings, lists, bold and italic where the page shows that structure.\n"
    "- Wrap every table in <table>...</table> with <thead>, <tbody>, <tr>, <th> and <td> rows, and "
    "keep rowspan and colspan when cells merge.\n"
    "- Write inline math as $...$ and block math as $$...$$.\n"
    "- Wrap a figure or a stamp image in <figure>...</figure> and its caption in <figcaption>.\n"
    "- Wrap a page number in <page_number>...</page_number>.\n"
    "- Write an unchecked checkbox as ☐ and a checked checkbox as ☑."
)
ADJUDICATION_CLASSIFICATIONS = ("OCR_UNCERTAIN", "GENUINE_MISMATCH", "KEEP")
DOCUMENT_ROLES = ("billing_note", "invoice", "purchase_order", "equipment_return", "material_request")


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


def _role_extraction_rules(role: str) -> str:
    rules = ""
    if role == "billing_note":
        rules += (
            ' The "invoice_number" value must be the tax-invoice or bill number that the billing note'
            ' references inside its line-item table (a column headed "เลขที่ใบกำกับ" or "เลขที่บิล"),'
            ' never the billing note\'s own header number ("เลขที่ใบวางบิล" or "เลขที่ใบแจ้งหนี้").'
            ' Set "signed" to true when any signature or handwritten sign-off is visible in the'
            ' signature boxes ("ผู้วางบิล" or "ผู้รับวางบิล"), and false when every signature box is blank.'
        )
    if role == "invoice":
        rules += (
            ' Set "signed" to true when any signature or handwritten sign-off is visible in the'
            ' signature boxes ("ผู้รับสินค้า", "ผู้ส่งสินค้า", "ผู้รับเงิน", "ผู้มีอำนาจลงนาม" or'
            ' "Authorized Signature"), and false when every signature box is blank.'
        )
    if role == "purchase_order":
        rules += (
            ' The "purchase_order_number" value must be the purchase order document number'
            ' ("เลขที่เอกสาร" or "PO No."), never the purchase requisition number ("เลขที่ใบขอซื้อ").'
            ' Set "approver_signed" to true only when the page shows an approver signature,'
            " and false otherwise."
        )
    rules += (
        ' Add an optional "uncertain_fields" object that maps a field name to a brief reason whenever'
        " the scanned value looks blurred or garbled (for example a letter mixed into a numeric PO"
        " number) or disagrees with same-page arithmetic (subtotal + VAT) or the Thai-baht amount in"
        ' words; return "uncertain_fields": {} when every value is clear.'
    )
    return rules


def _billing_adjudication_prompt(
    profile: ProfileDefinition,
    extracted_data: dict[str, Any],
    baseline_checklist: list[ChecklistItem],
) -> str:
    return (
        "Review the deterministic checklist of a three-document billing inspection against the "
        "extracted document values and decide whether each failing item is caused by OCR blur or by "
        "a real business mismatch. Return one JSON object and nothing else. The object carries "
        "decisions, a list of objects with rule_name, classification (OCR_UNCERTAIN, "
        "GENUINE_MISMATCH or KEEP) and reason. Use OCR_UNCERTAIN only when the value visibly drifted "
        "on the scan (for example a digit read as a letter) or contradicts same-page arithmetic; use "
        "GENUINE_MISMATCH when the documents really disagree; use KEEP otherwise. Never propose PASS "
        f"for an item the deterministic checklist did not pass. Profile fields: {', '.join(profile.fields)}. "
        f"Extracted values: {json.dumps(extracted_data, ensure_ascii=False)}. "
        f"Checklist: {json.dumps([item.model_dump(mode='json') for item in baseline_checklist], ensure_ascii=False)}."
    )


def _anomaly_prompt(
    profile: ProfileDefinition,
    extracted_data: dict[str, Any],
    baseline_checklist: list[ChecklistItem],
    locale: str = "en",
) -> str:
    language = "Write every title, detail and remediation in Thai." if locale == "th" else "Write every title, detail and remediation in English."
    return (
        "Investigate one business document set for contextual anomalies that a fixed checklist "
        "would miss and return one JSON object and nothing else. The object carries anomalies, a "
        "list of objects with code, severity (WARNING or INFO), title, detail and evidence. Look for "
        "duplicate document numbers, contradictory dates, arithmetic drift, missing signatures, "
        "policy-like risks and any value that looks blurred or garbled. Do not repeat a checklist "
        f"item that already passed. {language} Profile fields: {', '.join(profile.fields)}. "
        f"Extracted values: {json.dumps(extracted_data, ensure_ascii=False)}. "
        f"Checklist: {json.dumps([item.model_dump(mode='json') for item in baseline_checklist], ensure_ascii=False)}."
    )


def _policy_prompt(profile: ProfileDefinition, extracted_data: dict[str, Any], locale: str = "en") -> str:
    language = "Write every reason in Thai." if locale == "th" else "Write every reason in English."
    return (
        "Evaluate each natural-language inspection policy against the extracted document values "
        "and return one JSON object and nothing else. The object carries policies, a list of objects "
        "with policy_index (1-based), status (PASS, WARNING or FAIL) and reason. Use PASS only when "
        "the values clearly satisfy the policy, WARNING when the values are missing or unclear, and "
        f"FAIL when the values violate the policy. {language} Policies: "
        f"{json.dumps(profile.ai_policies, ensure_ascii=False)}. "
        f"Extracted values: {json.dumps(extracted_data, ensure_ascii=False)}."
    )


def _memo_prompt(
    profile: ProfileDefinition,
    extracted_data: dict[str, Any],
    checklist: list[ChecklistItem],
    anomalies: list[dict[str, Any]],
    locale: str = "en",
) -> str:
    language = "Reply in Thai for every field." if locale == "th" else "Reply in English for every field."
    return (
        "Write the final investigation summary for one business document set and return one JSON "
        "object and nothing else. The object carries executive_summary, recommended_action and "
        "draft_vendor_memo. The summary names the document numbers and the specific issues, the "
        "action tells a person what to do next, and the memo is a polite vendor follow-up that a "
        f"person must review before it is sent. Never claim that the documents are approved. {language} "
        f"Profile: {profile.name}. Extracted values: {json.dumps(extracted_data, ensure_ascii=False)}. "
        f"Checklist: {json.dumps([item.model_dump(mode='json') for item in checklist], ensure_ascii=False)}. "
        f"Anomalies: {json.dumps(anomalies, ensure_ascii=False)}."
    )


def _classification_prompt(documents: list[dict[str, str]], hint_text: str | None) -> str:
    listing = json.dumps(
        [
            {"filename": document.get("filename"), "text": (document.get("text") or "")[:1500]}
            for document in documents
        ],
        ensure_ascii=False,
    )
    return (
        "Classify each unlabelled business document into exactly one role and return one JSON object "
        "and nothing else. The object carries documents, a list of objects with filename and role. "
        f"Allowed roles: {', '.join(DOCUMENT_ROLES)}. Use billing_note for a ใบวางบิล or billing "
        "summary, invoice for a ใบแจ้งหนี้ or tax invoice, purchase_order for a ใบสั่งซื้อ or PO, "
        "equipment_return for an equipment return form, and material_request for a material request "
        f"form. Operator hint: {hint_text or 'none'}. Documents: {listing}."
    )


def _copilot_prompt(
    inspection: dict[str, Any],
    message: str,
    locale: str,
    tool_findings: dict[str, Any],
) -> str:
    return (
        "Answer the reviewer's question about one stored inspection and return one JSON object and "
        "nothing else. The object carries answer, a grounded answer that quotes the actual document "
        "values, the check statuses and the tool findings, and suggested_followups, a list of short "
        "next-step suggestions. Never claim the inspection is approved or confirmed. Reply in "
        f"{'Thai' if locale == 'th' else 'English'}. Question: {message}. "
        f"Inspection: {json.dumps(inspection, ensure_ascii=False)}. "
        f"Tool findings: {json.dumps(tool_findings, ensure_ascii=False)}."
    )


def _draft_memo_prompt(inspection: dict[str, Any], tone: str, locale: str) -> str:
    return (
        "Draft a follow-up memo for one stored inspection and return one JSON object and nothing "
        "else. The object carries subject, body and recommended_action. A polite_vendor memo asks the "
        "vendor to correct or replace the flagged values; an internal_escalation memo summarizes the "
        "risk for a supervisor. Ground every finding in the stored values and checks, and never claim "
        "the inspection is approved or confirmed. Reply in "
        f"{'Thai' if locale == 'th' else 'English'}. Tone: {tone}. "
        f"Inspection: {json.dumps(inspection, ensure_ascii=False)}."
    )


def _profile_synthesis_prompt(profile: ProfileDefinition, prompt: str, locale: str) -> str:
    return (
        "Rewrite one inspection profile from a natural-language instruction and return one JSON "
        "object and nothing else. The object may carry name, department, action_label, fields, "
        "ai_policies, warning_conditions and item_aliases. Keep every value the instruction does not "
        "mention exactly as it is, keep profile_id and mode unchanged, and never invent a field the "
        "profile cannot validate. Reply in "
        f"{'Thai' if locale == 'th' else 'English'} for every new policy and label. "
        f"Profile: {json.dumps(profile.model_dump(mode='json'), ensure_ascii=False)}. "
        f"Instruction: {prompt}."
    )


def _profile_learning_prompt(
    profile: ProfileDefinition,
    edits: list[dict[str, Any]],
    locale: str,
) -> str:
    return (
        "Analyze repeated human field corrections on one inspection profile and return one JSON "
        "object and nothing else. The object carries summary (a string) and suggestions (a list). "
        "Each suggestion carries suggestion_id, kind (item_alias, ai_policy or warning_condition), "
        "title, reason, and its payload: canonical_item plus alias_value for item_alias, policy_text "
        "for ai_policy, or warning_text for warning_condition. Base every suggestion on the edits and "
        f"never claim a profile was saved. Reply in {'Thai' if locale == 'th' else 'English'}. "
        f"Profile: {json.dumps(profile.model_dump(mode='json'), ensure_ascii=False)}. "
        f"Edits: {json.dumps(edits, ensure_ascii=False)}."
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


def _signature_review_item(ocr_result: OCRResult) -> ChecklistItem:
    value = ocr_result.extracted_data.get("signature_present")
    present = value is True
    return ChecklistItem(
        rule_name="signature_review",
        doc_1_value=value,
        reference_value=True,
        status=CheckStatus.PASS if present else CheckStatus.WARNING,
        reason="Signature is present" if present else "Signature is missing or unclear; human review is required",
    )


def _apply_signature_rule(
    profile: ProfileDefinition,
    ocr_result: OCRResult,
    checklist: list[ChecklistItem],
) -> list[ChecklistItem]:
    rule = next((candidate for candidate in profile.rules if candidate.rule_name == "signature_review"), None)
    if rule is None:
        return checklist
    if not is_rule_enabled(profile, "signature_review"):
        return [item for item in checklist if item.rule_name != "signature_review"]
    if any(item.rule_name == "signature_review" for item in checklist):
        return checklist
    return checklist + [_signature_review_item(ocr_result)]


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

    def _headers(self, api_key: str | None = None) -> dict[str, str]:
        headers = {"content-type": "application/json"}
        key = self.api_key if api_key is None else api_key.strip()
        if key:
            headers["authorization"] = f"Bearer {key}"
        return headers

    def _send(self, url: str, payload: dict[str, Any], api_key: str | None = None) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout_sec, transport=self.transport) as client:
            response = client.post(url, json=payload, headers=self._headers(api_key))
            response.raise_for_status()
            data = response.json()
        if not isinstance(data, dict):
            raise ValueError("the provider returned an unusable response")
        return data

    def _post(
        self,
        messages: list[dict[str, Any]],
        max_tokens: int,
        api_base: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        extra: dict[str, Any] | None = None,
        retry_without_template_kwargs: bool = False,
    ) -> str:
        payload: dict[str, Any] = {"model": model or self.model, "messages": messages, "max_tokens": max_tokens}
        if extra:
            payload.update(extra)
        url = _endpoint(api_base or self.api_base)
        try:
            data = self._send(url, payload, api_key)
        except httpx.HTTPStatusError as error:
            if (
                not retry_without_template_kwargs
                or error.response.status_code != 400
                or "chat_template_kwargs" not in payload
            ):
                raise
            payload.pop("chat_template_kwargs")
            data = self._send(url, payload, api_key)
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
    def __init__(
        self,
        api_base: str,
        api_key: str,
        model: str,
        timeout_sec: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        llm_api_base: str = "",
        llm_api_key: str = "",
        llm_model: str = "",
        ocr_api_style: str = "auto",
    ):
        super().__init__(api_base, api_key, model, timeout_sec, transport)
        self.llm_api_base = (llm_api_base or "").strip()
        self.llm_api_key = (llm_api_key or "").strip()
        self.llm_model = (llm_model or "").strip()
        self.ocr_api_style = (ocr_api_style or "auto").strip().lower()

    @property
    def uses_openai_markdown(self) -> bool:
        if self.ocr_api_style == "openai_markdown":
            return True
        return self.ocr_api_style == "auto" and (
            "opentyphoon.ai" in self.api_base.lower() or "ocr-markdown" in self.model.lower()
        )

    @property
    def uses_ollama_markdown(self) -> bool:
        if self.ocr_api_style == "ollama_markdown":
            return True
        return self.ocr_api_style == "auto" and "typhoon-ocr" in self.model.lower()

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
        if self.uses_openai_markdown:
            return self._extract_openai_markdown(encoded, profile, role)
        if self.uses_ollama_markdown:
            return self._extract_markdown(encoded, profile, role)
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

    def _extract_markdown(self, encoded: str, profile: ProfileDefinition, role: str) -> OCRResult:
        if not (self.llm_api_base and self.llm_model):
            return self._error_result(profile, "the structuring LLM endpoint is not configured")
        try:
            markdown = self._markdown(encoded)
            extracted = self._structure(markdown, profile, role)
        except (httpx.HTTPError, ValueError) as error:
            return self._error_result(profile, f"OCR provider failed: {_safe_reason(error)}")
        return OCRResult(
            profile_id=profile.profile_id,
            raw_text=markdown,
            extracted_data=extracted,
            provider="live-ocr",
        )

    def _extract_openai_markdown(self, encoded: str, profile: ProfileDefinition, role: str) -> OCRResult:
        if not (self.llm_api_base and self.llm_model):
            return self._error_result(profile, "the structuring LLM endpoint is not configured")
        try:
            markdown = self._openai_markdown(encoded)
            extracted = self._structure(markdown, profile, role)
        except (httpx.HTTPError, ValueError) as error:
            return self._error_result(profile, f"OCR provider failed: {_safe_reason(error)}")
        return OCRResult(
            profile_id=profile.profile_id,
            raw_text=markdown,
            extracted_data=extracted,
            provider="live-ocr",
        )

    def _openai_markdown(self, encoded: str) -> str:
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
                    {"type": "text", "text": TYPHOON_OCR_V15_PROMPT},
                ],
            }
        ]
        content = self._post(messages, 4096, extra={"temperature": 0})
        if not content.strip():
            raise ValueError("the OCR model returned no text")
        return content

    def _markdown(self, encoded: str) -> str:
        parts = urlsplit(self.api_base)
        if not parts.scheme or not parts.netloc:
            raise ValueError("the OCR endpoint is not a valid URL")
        payload = {
            "model": self.model,
            "messages": [
                {"role": "user", "content": TYPHOON_OCR_V15_PROMPT, "images": [encoded]}
            ],
            "stream": False,
            "options": {"temperature": 0, "num_predict": 4096},
        }
        data = self._send(f"{parts.scheme}://{parts.netloc}/api/chat", payload)
        message = data.get("message") or {}
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("the OCR model returned no text")
        return content

    def _structure(self, markdown: str, profile: ProfileDefinition, role: str) -> dict[str, Any]:
        prompt = _extraction_prompt(profile, role) + _role_extraction_rules(role)
        messages = [
            {
                "role": "system",
                "content": "/no_think You turn OCR Markdown into the requested JSON object. Return only JSON.",
            },
            {"role": "user", "content": f"/no_think {prompt}\n\nOCR Markdown:\n{markdown}"},
        ]
        content = self._post(
            messages,
            8192,
            api_base=self.llm_api_base,
            api_key=self.llm_api_key,
            model=self.llm_model,
            extra={"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}},
            retry_without_template_kwargs=True,
        )
        return _parse_content(content)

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
                "content": "/no_think You evaluate one document against its inspection rules. Return only JSON.",
            },
            {"role": "user", "content": f"/no_think {_reasoning_prompt(profile, ocr_result)}"},
        ]
        try:
            content = self._post(
                messages,
                8192,
                extra={"chat_template_kwargs": {"enable_thinking": False}},
                retry_without_template_kwargs=True,
            )
            evaluated = _parse_content(content)
            checklist = self._checklist(evaluated)
        except (httpx.HTTPError, ValueError) as error:
            return self._fallback(profile, ocr_result, f"LLM provider failed: {_safe_reason(error)}")
        return self._result(profile, ocr_result, evaluated, checklist)

    def adjudicate_billing(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        baseline_checklist: list[ChecklistItem],
    ) -> tuple[list[ChecklistItem], bool]:
        if not self.configured:
            return baseline_checklist, False
        messages = [
            {
                "role": "system",
                "content": (
                    "/no_think You adjudicate billing checklist items that may be caused by OCR"
                    " uncertainty. Return only JSON."
                ),
            },
            {
                "role": "user",
                "content": f"/no_think {_billing_adjudication_prompt(profile, extracted_data, baseline_checklist)}",
            },
        ]
        try:
            content = self._post(
                messages,
                8192,
                extra={"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}},
                retry_without_template_kwargs=True,
            )
            decisions = self._adjudication_decisions(_parse_content(content))
        except (httpx.HTTPError, ValueError):
            return baseline_checklist, False
        return self._merge_adjudication(baseline_checklist, decisions), True

    def discover_anomalies(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        baseline_checklist: list[ChecklistItem],
        locale: str = "en",
    ) -> list[dict[str, Any]]:
        if not self.configured:
            raise ValueError("the LLM endpoint is not configured")
        messages = [
            {
                "role": "system",
                "content": "/no_think You investigate a business document set for contextual anomalies. Return only JSON.",
            },
            {"role": "user", "content": f"/no_think {_anomaly_prompt(profile, extracted_data, baseline_checklist, locale)}"},
        ]
        content = self._post(
            messages,
            8192,
            extra={"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}},
            retry_without_template_kwargs=True,
        )
        parsed = _parse_content(content)
        raw_anomalies = parsed.get("anomalies")
        if not isinstance(raw_anomalies, list):
            raise ValueError("the model returned no anomalies list")
        anomalies: list[dict[str, Any]] = []
        for raw in raw_anomalies:
            if not isinstance(raw, dict):
                continue
            code = raw.get("code")
            title = raw.get("title")
            detail = raw.get("detail")
            if not isinstance(code, str) or not code.strip():
                continue
            if not isinstance(title, str) or not title.strip():
                continue
            if not isinstance(detail, str) or not detail.strip():
                continue
            severity = str(raw.get("severity") or "WARNING").strip().upper()
            anomalies.append(
                {
                    "code": code.strip(),
                    "severity": severity if severity in {"WARNING", "INFO"} else "WARNING",
                    "title": title.strip(),
                    "detail": detail.strip(),
                    "evidence": raw.get("evidence") if isinstance(raw.get("evidence"), str) else None,
                }
            )
        return anomalies

    def evaluate_policies(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        locale: str = "en",
    ) -> list[dict[str, Any]]:
        if not profile.ai_policies:
            return []
        if not self.configured:
            raise ValueError("the LLM endpoint is not configured")
        messages = [
            {
                "role": "system",
                "content": "/no_think You evaluate natural-language inspection policies. Return only JSON.",
            },
            {"role": "user", "content": f"/no_think {_policy_prompt(profile, extracted_data, locale)}"},
        ]
        content = self._post(
            messages,
            4096,
            extra={"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}},
            retry_without_template_kwargs=True,
        )
        parsed = _parse_content(content)
        raw_policies = parsed.get("policies")
        if not isinstance(raw_policies, list):
            raise ValueError("the model returned no policies list")
        policies: list[dict[str, Any]] = []
        for raw in raw_policies:
            if not isinstance(raw, dict):
                raise ValueError("a policy decision is not a JSON object")
            policy_index = raw.get("policy_index")
            if isinstance(policy_index, str) and policy_index.strip().isdigit():
                policy_index = int(policy_index.strip())
            if not isinstance(policy_index, int):
                raise ValueError("a policy decision has no policy_index")
            status = str(raw.get("status") or "").strip()
            if status not in {item.value for item in CheckStatus}:
                raise ValueError("a policy decision has an invalid status")
            reason = raw.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError("a policy decision has no reason")
            policies.append({"policy_index": policy_index, "status": status, "reason": reason.strip()})
        return policies

    def synthesize_memo(
        self,
        profile: ProfileDefinition,
        extracted_data: dict[str, Any],
        checklist: list[ChecklistItem],
        anomalies: list[dict[str, Any]],
        locale: str = "en",
    ) -> dict[str, str]:
        if not self.configured:
            raise ValueError("the LLM endpoint is not configured")
        messages = [
            {
                "role": "system",
                "content": "/no_think You write a document investigation summary. Return only JSON.",
            },
            {
                "role": "user",
                "content": f"/no_think {_memo_prompt(profile, extracted_data, checklist, anomalies, locale)}",
            },
        ]
        content = self._post(
            messages,
            4096,
            extra={"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}},
            retry_without_template_kwargs=True,
        )
        parsed = _parse_content(content)
        result: dict[str, str] = {}
        for field_name in ("executive_summary", "recommended_action", "draft_vendor_memo"):
            value = parsed.get(field_name)
            if isinstance(value, str) and value.strip():
                result[field_name] = value.strip()
        if not result:
            raise ValueError("the model returned no memo text")
        return result

    def classify_documents(
        self,
        documents: list[dict[str, str]],
        hint_text: str | None = None,
    ) -> list[dict[str, str]]:
        if not documents:
            raise ValueError("no documents were supplied for classification")
        if not self.configured:
            raise ValueError("the LLM endpoint is not configured")
        messages = [
            {
                "role": "system",
                "content": "/no_think You classify unlabelled business documents by role. Return only JSON.",
            },
            {"role": "user", "content": f"/no_think {_classification_prompt(documents, hint_text)}"},
        ]
        content = self._post(
            messages,
            2048,
            extra={"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}},
            retry_without_template_kwargs=True,
        )
        parsed = _parse_content(content)
        raw_documents = parsed.get("documents")
        if not isinstance(raw_documents, list) or len(raw_documents) != len(documents):
            raise ValueError("the model returned no document classification list")
        classified: list[dict[str, str]] = []
        for index, document in enumerate(documents):
            entry = raw_documents[index]
            role = str(entry.get("role") if isinstance(entry, dict) else "").strip()
            if role not in DOCUMENT_ROLES:
                raise ValueError("the model returned an unknown document role")
            classified.append(
                {
                    "filename": str(document.get("filename") or ""),
                    "detected_role": role,
                }
            )
        return classified

    def answer_copilot(
        self,
        inspection: dict[str, Any],
        message: str,
        locale: str = "th",
        tool_findings: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.configured:
            raise ValueError("the LLM endpoint is not configured")
        messages = [
            {
                "role": "system",
                "content": "/no_think You answer a reviewer's question about a stored inspection. Return only JSON.",
            },
            {
                "role": "user",
                "content": f"/no_think {_copilot_prompt(inspection, message, locale, tool_findings or {})}",
            },
        ]
        content = self._post(
            messages,
            4096,
            extra={"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}},
            retry_without_template_kwargs=True,
        )
        parsed = _parse_content(content)
        answer = parsed.get("answer")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("the model returned no answer")
        raw_followups = parsed.get("suggested_followups")
        followups = (
            [item.strip() for item in raw_followups if isinstance(item, str) and item.strip()]
            if isinstance(raw_followups, list)
            else []
        )
        return {"answer": answer.strip(), "suggested_followups": followups[:5]}

    def draft_vendor_memo(
        self,
        inspection: dict[str, Any],
        tone: str = "polite_vendor",
        locale: str = "th",
    ) -> dict[str, str]:
        if not self.configured:
            raise ValueError("the LLM endpoint is not configured")
        messages = [
            {
                "role": "system",
                "content": "/no_think You draft a document follow-up memo. Return only JSON.",
            },
            {
                "role": "user",
                "content": f"/no_think {_draft_memo_prompt(inspection, tone, locale)}",
            },
        ]
        content = self._post(
            messages,
            4096,
            extra={"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}},
            retry_without_template_kwargs=True,
        )
        parsed = _parse_content(content)
        memo: dict[str, str] = {}
        for field_name in ("subject", "body", "recommended_action"):
            value = parsed.get(field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"the model returned no {field_name}")
            memo[field_name] = value.strip()
        return memo

    def synthesize_profile(
        self,
        profile: ProfileDefinition,
        prompt: str,
        locale: str = "th",
    ) -> dict[str, Any]:
        if not self.configured:
            raise ValueError("the LLM endpoint is not configured")
        messages = [
            {
                "role": "system",
                "content": "/no_think You rewrite one inspection profile from an instruction. Return only JSON.",
            },
            {
                "role": "user",
                "content": f"/no_think {_profile_synthesis_prompt(profile, prompt, locale)}",
            },
        ]
        content = self._post(
            messages,
            4096,
            extra={"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}},
            retry_without_template_kwargs=True,
        )
        return _parse_content(content)

    def recommend_profile_updates(
        self,
        profile: ProfileDefinition,
        edits: list[dict[str, Any]],
        locale: str = "th",
    ) -> dict[str, Any]:
        if not self.configured:
            raise ValueError("the LLM endpoint is not configured")
        messages = [
            {
                "role": "system",
                "content": "/no_think You learn profile improvements from human corrections. Return only JSON.",
            },
            {
                "role": "user",
                "content": f"/no_think {_profile_learning_prompt(profile, edits, locale)}",
            },
        ]
        content = self._post(
            messages,
            4096,
            extra={"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}},
            retry_without_template_kwargs=True,
        )
        return _parse_content(content)

    def _adjudication_decisions(self, evaluated: dict[str, Any]) -> dict[str, tuple[str, str]]:
        raw_decisions = evaluated.get("decisions")
        if not isinstance(raw_decisions, list):
            raise ValueError("the model returned no decisions list")
        decisions: dict[str, tuple[str, str]] = {}
        for raw in raw_decisions:
            if not isinstance(raw, dict):
                raise ValueError("an adjudication decision is not a JSON object")
            rule_name = raw.get("rule_name")
            if not isinstance(rule_name, str) or not rule_name.strip():
                continue
            classification = str(raw.get("classification") or "").strip()
            if classification not in ADJUDICATION_CLASSIFICATIONS:
                continue
            reason = raw.get("reason")
            decisions[rule_name] = (classification, reason if isinstance(reason, str) else "")
        return decisions

    def _merge_adjudication(
        self,
        baseline_checklist: list[ChecklistItem],
        decisions: dict[str, tuple[str, str]],
    ) -> list[ChecklistItem]:
        merged: list[ChecklistItem] = []
        for item in baseline_checklist:
            decision = decisions.get(item.rule_name)
            if (
                decision is not None
                and item.status == CheckStatus.FAIL
                and decision[0] == "OCR_UNCERTAIN"
                and decision[1].strip()
            ):
                merged.append(
                    item.model_copy(
                        update={
                            "status": CheckStatus.WARNING,
                            "reason": f"[OCR_UNCERTAIN] {decision[1].strip()}",
                        }
                    )
                )
                continue
            merged.append(item)
        return merged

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
        required_enabled = is_rule_enabled(profile, "required_fields_present")
        if not required_enabled:
            checklist = [item for item in checklist if not item.rule_name.endswith("_required")]
            present_names = {item.rule_name for item in checklist}
        missing = (
            [field for field in _required_fields(profile) if not _is_present(ocr_result.extracted_data.get(field))]
            if required_enabled
            else []
        )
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
        checklist = _apply_signature_rule(profile, ocr_result, checklist)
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
        if is_rule_enabled(profile, "required_fields_present"):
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
        checklist = _apply_signature_rule(profile, ocr_result, checklist)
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
