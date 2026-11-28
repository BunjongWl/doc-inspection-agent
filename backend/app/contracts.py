from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class InspectionMode(str, Enum):
    IMAGE_VS_IMAGE = "IMAGE_VS_IMAGE"
    IMAGE_VS_API = "IMAGE_VS_API"
    IMAGE_TO_RECORD = "IMAGE_TO_RECORD"


class ProfileId(str, Enum):
    IMAGE_VS_IMAGE = "IMAGE_VS_IMAGE"
    IMAGE_VS_API = "IMAGE_VS_API"
    IMAGE_TO_RECORD = "IMAGE_TO_RECORD"


class CheckStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"


class OverallStatus(str, Enum):
    NEEDS_REVIEW = "NEEDS_REVIEW"
    READY_TO_APPROVE = "READY_TO_APPROVE"


class FieldEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confidence: float | None = Field(default=None, ge=0, le=1)
    source: str | None = None


class ChecklistItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_name: str = Field(min_length=1)
    doc_1_value: Any | None
    reference_value: Any | None
    status: CheckStatus
    reason: str = Field(min_length=1)


class AgentStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_index: int
    step_type: Literal["classify", "plan", "tool_call", "anomaly_scan", "policy_check", "synthesize"]
    tool_name: str | None = None
    summary: str = Field(min_length=1)
    input_summary: str | None = None
    output_summary: str | None = None


class ContextualAnomaly(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1)
    severity: Literal["WARNING", "INFO"] = "WARNING"
    title: str = Field(min_length=1)
    detail: str = Field(min_length=1)
    evidence: str | None = None
    remediation: str | None = None


class InspectionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: ProfileId
    mode: InspectionMode
    overall_status: OverallStatus
    extracted_data: dict[str, Any]
    checklist: list[ChecklistItem]
    processing_node: str = Field(min_length=1)
    latency_sec: float = Field(ge=0)
    field_evidence: dict[str, FieldEvidence] = Field(default_factory=dict)
    agent_steps: list[AgentStep] = Field(default_factory=list)
    anomalies: list[ContextualAnomaly] = Field(default_factory=list)
    executive_summary: str | None = None
    recommended_action: str | None = None
    draft_vendor_memo: str | None = None
    risk_level: Literal["LOW", "MEDIUM", "HIGH"] = "LOW"
    executive_brief_lines: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def ready_only_when_all_checks_pass(self):
        if self.overall_status == OverallStatus.READY_TO_APPROVE:
            if not self.checklist or any(item.status != CheckStatus.PASS for item in self.checklist):
                raise ValueError("READY_TO_APPROVE requires a non-empty checklist with every item passing")
        return self


class ProfileRule(BaseModel):
    model_config = ConfigDict(extra="allow")

    rule_name: str = Field(min_length=1)
    enabled: bool = True


class ProfileDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: ProfileId
    name: str = Field(min_length=1)
    department: str = Field(min_length=1)
    mode: InspectionMode
    input_types: list[str] = Field(min_length=1)
    fields: list[str] = Field(min_length=1)
    lookup_api: list[str] = Field(default_factory=list)
    export_endpoint: str | None = None
    rules: list[ProfileRule] = Field(default_factory=list)
    action_label: str = Field(min_length=1)
    warning_conditions: list[str] = Field(default_factory=list)
    ai_policies: list[str] = Field(default_factory=list)
    item_aliases: dict[str, list[str]] = Field(default_factory=dict)

    @field_validator("item_aliases")
    @classmethod
    def item_aliases_are_trimmed_unique_and_not_blank(
        cls, value: dict[str, list[str]]
    ) -> dict[str, list[str]]:
        normalized: dict[str, list[str]] = {}
        for raw_key, raw_aliases in value.items():
            key = raw_key.strip()
            if not key:
                raise ValueError("item_aliases keys must not be empty")
            if key in normalized:
                raise ValueError(f"duplicate item_aliases key after trimming: {key}")
            aliases: list[str] = []
            for raw_alias in raw_aliases:
                alias = raw_alias.strip()
                if not alias:
                    raise ValueError("item_aliases entries must not be blank")
                if alias not in aliases:
                    aliases.append(alias)
            normalized[key] = aliases
        return normalized

    @field_validator("lookup_api")
    @classmethod
    def lookup_api_entries_are_not_blank_or_duplicated(cls, value: list[str]) -> list[str]:
        entries = [entry.strip() for entry in value]
        if any(not entry for entry in entries):
            raise ValueError("lookup_api entries must not be empty")
        if len(entries) != len(set(entries)):
            raise ValueError("duplicate entry in profile lookup_api")
        return entries

    @field_validator("ai_policies")
    @classmethod
    def ai_policies_are_not_blank_or_duplicated(cls, value: list[str]) -> list[str]:
        entries = [entry.strip() for entry in value]
        if any(not entry for entry in entries):
            raise ValueError("ai_policies entries must not be empty")
        if len(entries) != len(set(entries)):
            raise ValueError("duplicate entry in profile ai_policies")
        return entries

    @field_validator("export_endpoint")
    @classmethod
    def blank_export_endpoint_is_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @model_validator(mode="after")
    def profile_id_matches_mode(self):
        if self.profile_id.value != self.mode.value:
            raise ValueError("profile_id and mode must identify the same inspection mode")
        if len(self.fields) != len(set(self.fields)):
            raise ValueError("duplicate field in profile fields")
        for rule in self.rules:
            required_fields = rule.model_dump().get("required_fields", [])
            if len(required_fields) != len(set(required_fields)):
                raise ValueError("duplicate field in rule required_fields")
        return self

    @model_validator(mode="after")
    def at_least_one_enabled_rule(self):
        if self.rules and not any(rule.enabled for rule in self.rules):
            raise ValueError("at least one profile rule must be enabled")
        return self


def is_rule_enabled(profile: ProfileDefinition, rule_name: str) -> bool:
    if rule_name in {"item_identity_match", "quantity_match"}:
        composite = next((rule for rule in profile.rules if rule.rule_name == "item_and_quantity_match"), None)
        if composite is not None and not composite.enabled:
            return False
    rule = next((candidate for candidate in profile.rules if candidate.rule_name == rule_name), None)
    if rule is None:
        return True
    return rule.enabled
