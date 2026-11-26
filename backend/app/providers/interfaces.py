from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from backend.app.contracts import FieldEvidence, InspectionResult, ProfileDefinition, ProfileId


class OCRResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: ProfileId
    raw_text: str
    extracted_data: dict[str, object]
    field_evidence: dict[str, FieldEvidence] = Field(default_factory=dict)
    provider: str = Field(min_length=1)


class OCRProvider(Protocol):
    def extract(
        self,
        image_bytes: bytes,
        profile: ProfileDefinition,
        fixture_id: str | None = None,
    ) -> OCRResult:
        ...


class ReasoningProvider(Protocol):
    def evaluate(self, profile: ProfileDefinition, ocr_result: OCRResult) -> InspectionResult:
        ...
