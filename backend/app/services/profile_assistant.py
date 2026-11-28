import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ValidationError

from backend.app.contracts import ProfileDefinition
from backend.app.profiles.registry import ProfileRegistry, ProfileValidationError
from backend.app.repositories import SQLiteRepository

LOCALES = ("th", "en")
WEEKEND_TOKENS = ("weekend", "saturday", "sunday", "เสาร์", "อาทิตย์")
CAP_TOKENS = ("not exceed", "no more than", "not more than", "cap", "limit", "ไม่เกิน")
SIGNATURE_TOKENS = ("signature", "signed", "ลงนาม", "เซ็น")
TRAVEL_TOKENS = ("travel", "toll", "fuel", "เดินทาง", "ทางด่วน", "น้ำมัน")
PROFILE_FIELDS = (
    "name",
    "department",
    "input_types",
    "fields",
    "lookup_api",
    "export_endpoint",
    "rules",
    "action_label",
    "warning_conditions",
    "ai_policies",
    "item_aliases",
)


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _signature(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _names(value: Any) -> list[str]:
    entries = value if isinstance(value, list) else [value]
    names: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name") or entry.get("description")
        if isinstance(name, str) and name.strip():
            names.append(name.strip())
    return names


def _cap_value(text: str) -> str | None:
    match = re.search(r"(\d[\d,]*(?:\.\d+)?)", text)
    if match is None:
        return None
    try:
        amount = Decimal(match.group(1).replace(",", ""))
    except InvalidOperation:
        return None
    return f"{amount.normalize():f}"


class ProfileAssistantService:
    def __init__(
        self,
        profile_registry: ProfileRegistry,
        repository: SQLiteRepository | None = None,
        reasoning_provider: Any | None = None,
        provider_mode: str = "mock",
    ):
        self.profile_registry = profile_registry
        self.repository = repository
        self.reasoning_provider = reasoning_provider
        self.provider_mode = provider_mode

    def synthesize_profile(self, profile_id: str, prompt: Any, locale: str = "th") -> dict[str, Any]:
        profile = self.profile_registry.load(profile_id)
        text = _text(prompt)
        if not text:
            raise ProfileValidationError("prompt must be a non-blank instruction")
        if locale not in LOCALES:
            raise ProfileValidationError("locale must be th or en")
        original = profile.model_dump(mode="json")
        draft: dict[str, Any] | None = None
        source = "deterministic"
        if self.provider_mode == "live":
            synthesize = getattr(self.reasoning_provider, "synthesize_profile", None)
            if callable(synthesize):
                try:
                    live = synthesize(profile, text, locale)
                except Exception:
                    live = None
                if isinstance(live, dict):
                    draft = live.get("draft_profile") if isinstance(live.get("draft_profile"), dict) else live
                    source = "live"
        if draft is None:
            draft = self._deterministic_draft(profile, text, locale)
        validated = self._validated_draft(profile, draft)
        if validated is None:
            draft = self._deterministic_draft(profile, text, locale)
            validated = self._validated_draft(profile, draft)
            source = "deterministic"
        draft_payload = validated.model_dump(mode="json")
        applied = [
            {"field": field_name, "before": original.get(field_name), "after": draft_payload.get(field_name)}
            for field_name in PROFILE_FIELDS
            if original.get(field_name) != draft_payload.get(field_name)
        ]
        if locale == "th":
            summary = (
                f"สร้างร่างโปรไฟล์ {profile_id} จากคำสั่งของผู้ใช้ พร้อมการเปลี่ยนแปลง "
                f"{len(applied)} รายการ; ต้องให้เจ้าหน้าที่ตรวจสอบก่อนบันทึก"
            )
        else:
            summary = (
                f"Synthesized a draft for {profile_id} with {len(applied)} change(s); "
                "a person must review it before saving"
            )
        return {
            "profile_id": profile_id,
            "draft_profile": draft_payload,
            "synthesis_summary": summary,
            "applied_changes": applied,
            "source": source,
        }

    def learn_from_corrections(self, profile_id: str, locale: str = "th") -> dict[str, Any]:
        profile = self.profile_registry.load(profile_id)
        if locale not in LOCALES:
            raise ProfileValidationError("locale must be th or en")
        edits: list[dict[str, Any]] = []
        if self.repository is not None:
            edits = self.repository.list_profile_field_edits(profile_id)
        patterns = self._edit_patterns(edits)
        suggestions: list[dict[str, Any]] = []
        live_summary = ""
        if self.provider_mode == "live":
            recommend = getattr(self.reasoning_provider, "recommend_profile_updates", None)
            if callable(recommend):
                try:
                    live = recommend(profile, edits, locale)
                except Exception:
                    live = None
                if isinstance(live, dict) and isinstance(live.get("suggestions"), list):
                    for item in live["suggestions"]:
                        if not isinstance(item, dict):
                            continue
                        validated = self._validated_suggestion(item)
                        if validated is not None:
                            suggestions.append(validated)
                    if isinstance(live.get("summary"), str) and live["summary"].strip():
                        live_summary = live["summary"].strip()
        if not suggestions:
            suggestions = self._deterministic_suggestions(patterns, locale)
        if locale == "th":
            if edits:
                summary = (
                    f"พบประวัติการแก้ไข {len(edits)} ครั้งใน {len(patterns)} รูปแบบ "
                    f"และมีข้อเสนอ {len(suggestions)} รายการให้เจ้าหน้าที่ตรวจสอบ"
                )
            else:
                summary = f"ยังไม่มีประวัติการแก้ไขฟิลด์สำหรับโปรไฟล์ {profile_id}"
        else:
            if edits:
                summary = (
                    f"Found {len(edits)} field edit(s) across {len(patterns)} pattern(s) and "
                    f"{len(suggestions)} suggestion(s) for a person to review"
                )
            else:
                summary = f"No field-edit history exists for profile {profile_id} yet"
        if live_summary:
            summary = live_summary
        return {
            "profile_id": profile_id,
            "total_field_edits": len(edits),
            "edit_patterns": patterns,
            "suggestions": suggestions,
            "summary": summary,
        }

    def _validated_draft(self, profile: ProfileDefinition, draft: dict[str, Any]) -> ProfileDefinition | None:
        payload = profile.model_dump(mode="json")
        payload.update({key: value for key, value in draft.items() if key in PROFILE_FIELDS or key in {"profile_id", "mode"}})
        payload["profile_id"] = profile.profile_id.value
        payload["mode"] = profile.mode.value
        try:
            return ProfileDefinition.model_validate(payload)
        except ValidationError:
            return None

    def _deterministic_draft(self, profile: ProfileDefinition, text: str, locale: str = "en") -> dict[str, Any]:
        thai = locale == "th"
        payload = profile.model_dump(mode="json")
        policies = list(payload.get("ai_policies") or [])
        warnings = list(payload.get("warning_conditions") or [])
        lowered = text.casefold()
        cap = _cap_value(text)
        if cap is not None and any(token in lowered for token in CAP_TOKENS):
            policy = (
                f"ยอดรวมของเอกสารต้องไม่เกิน {cap} บาท"
                if thai
                else f"Any document total must not exceed {cap} THB."
            )
            if policy not in policies:
                policies.append(policy)
            if "policy_limit_exceeded" not in warnings:
                warnings.append("policy_limit_exceeded")
        if any(token in lowered for token in WEEKEND_TOKENS):
            policy = (
                "ห้ามส่งเบิกเอกสารที่ลงวันที่วันเสาร์หรือวันอาทิตย์"
                if thai
                else "No weekend submission: documents dated Saturday or Sunday must be rejected."
            )
            if policy not in policies:
                policies.append(policy)
            if "weekend_date" not in warnings:
                warnings.append("weekend_date")
        if any(token in lowered for token in SIGNATURE_TOKENS):
            policy = (
                "เอกสารทุกฉบับต้องมีลายเซ็นผู้มีอำนาจครบถ้วน"
                if thai
                else "A signature must be present on every submitted document."
            )
            if policy not in policies:
                policies.append(policy)
            if "signature_unclear" not in warnings:
                warnings.append("signature_unclear")
        if any(token in lowered for token in TRAVEL_TOKENS):
            policy = (
                "การเบิกค่าเดินทาง ทางด่วน และค่าน้ำมันต้องแนบใบเสร็จครบทุกครั้ง"
                if thai
                else "Travel, toll and fuel receipts must be attached to every claim."
            )
            if policy not in policies:
                policies.append(policy)
            if "missing_attachment" not in warnings:
                warnings.append("missing_attachment")
        if not policies:
            policies.append(
                f"ปฏิบัติตามกฎที่ระบุ: {text[:200]}"
                if thai
                else f"Follow the stated rule: {text[:200]}"
            )
        payload["ai_policies"] = policies
        payload["warning_conditions"] = warnings
        return payload

    def _edit_patterns(self, edits: list[dict[str, Any]]) -> list[dict[str, Any]]:
        grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
        for edit in edits:
            field_name = _text(edit.get("field"))
            original_value = _signature(edit.get("original_value"))
            edited_value = _signature(edit.get("edited_value"))
            key = (field_name, original_value, edited_value)
            entry = grouped.get(key)
            if entry is None:
                entry = {
                    "field": field_name,
                    "original_value": edit.get("original_value"),
                    "edited_value": edit.get("edited_value"),
                    "count": 0,
                    "inspection_ids": [],
                }
                grouped[key] = entry
            entry["count"] += 1
            inspection_id = edit.get("inspection_id")
            if inspection_id and inspection_id not in entry["inspection_ids"]:
                entry["inspection_ids"].append(inspection_id)
        return sorted(grouped.values(), key=lambda entry: (-entry["count"], entry["field"]))

    def _deterministic_suggestions(self, patterns: list[dict[str, Any]], locale: str = "en") -> list[dict[str, Any]]:
        thai = locale == "th"
        suggestions: list[dict[str, Any]] = []
        for index, pattern in enumerate(patterns[:10], start=1):
            field_name = _text(pattern.get("field"))
            lowered = field_name.casefold()
            canonical_names = _names(pattern.get("edited_value"))
            alias_names = _names(pattern.get("original_value"))
            canonical = canonical_names[0] if canonical_names else _text(pattern.get("edited_value"))
            alias = alias_names[0] if alias_names else _text(pattern.get("original_value"))
            fallback = _signature(pattern.get("edited_value"))
            if thai:
                reason = (
                    f"มีการแก้ไข {pattern['count']} ครั้ง เปลี่ยน {field_name or 'ฟิลด์'} จาก "
                    f"{_signature(pattern.get('original_value'))} เป็น {_signature(pattern.get('edited_value'))}"
                )
            else:
                reason = (
                    f"{pattern['count']} correction(s) changed {field_name or 'a field'} from "
                    f"{_signature(pattern.get('original_value'))} to {_signature(pattern.get('edited_value'))}"
                )
            if canonical and alias and ("item" in lowered or "name" in lowered or "description" in lowered):
                suggestions.append(
                    {
                        "suggestion_id": f"learn-{index}",
                        "kind": "item_alias",
                        "title": (
                            f"ถือว่า '{alias}' เป็นชื่อเรียกเดียวกับ '{canonical}'"
                            if thai
                            else f"Treat '{alias}' as an alias of '{canonical}'"
                        ),
                        "reason": reason,
                        "canonical_item": canonical,
                        "alias_value": alias,
                    }
                )
            elif "policy" in lowered or "limit" in lowered or "rule" in lowered:
                suggestions.append(
                    {
                        "suggestion_id": f"learn-{index}",
                        "kind": "ai_policy",
                        "title": (
                            f"กำหนดการแก้ไข '{field_name}' ที่เกิดซ้ำเป็นนโยบาย"
                            if thai
                            else f"Codify the repeated '{field_name}' correction as a policy"
                        ),
                        "reason": reason,
                        "policy_text": (
                            f"{field_name or 'ฟิลด์นี้'} ต้องเป็น {canonical or fallback or 'ค่าที่ตรวจแก้'} ตามที่ตรวจสอบ"
                            if thai
                            else f"{field_name or 'This field'} must be {canonical or fallback or 'corrected'} as reviewed"
                        ),
                    }
                )
            else:
                suggestions.append(
                    {
                        "suggestion_id": f"learn-{index}",
                        "kind": "warning_condition",
                        "title": (
                            f"เฝ้าระวังการแก้ไข '{field_name}' ที่เกิดซ้ำ"
                            if thai
                            else f"Watch for the repeated '{field_name}' correction"
                        ),
                        "reason": reason,
                        "warning_text": (
                            f"{field_name or 'ฟิลด์นี้'} ถูกแก้ไขซ้ำเป็น {canonical or fallback or 'ค่าที่ตรวจแก้'}"
                            if thai
                            else f"{field_name or 'This field'} was repeatedly corrected to {canonical or fallback or 'a reviewed value'}"
                        ),
                    }
                )
        return suggestions

    def _validated_suggestion(self, item: dict[str, Any]) -> dict[str, Any] | None:
        kind = _text(item.get("kind"))
        title = _text(item.get("title"))
        reason = _text(item.get("reason"))
        if kind not in {"item_alias", "ai_policy", "warning_condition"} or not title or not reason:
            return None
        suggestion = {
            "suggestion_id": _text(item.get("suggestion_id")) or f"live-{kind}",
            "kind": kind,
            "title": title,
            "reason": reason,
        }
        if kind == "item_alias":
            canonical = _text(item.get("canonical_item"))
            alias = _text(item.get("alias_value"))
            if not canonical or not alias:
                return None
            suggestion["canonical_item"] = canonical
            suggestion["alias_value"] = alias
        elif kind == "ai_policy":
            policy_text = _text(item.get("policy_text"))
            if not policy_text:
                return None
            suggestion["policy_text"] = policy_text
        else:
            warning_text = _text(item.get("warning_text"))
            if not warning_text:
                return None
            suggestion["warning_text"] = warning_text
        return suggestion
