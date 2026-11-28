import binascii
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from backend.app.services.agent_triage import AgentTriageService
from backend.app.services.review import ReviewError, ReviewService

FixtureId = Literal[
    "auto_billing_3doc",
    "auto_billing_2doc_po_lookup",
    "auto_equipment_return",
    "auto_material_request",
]


class TriageDocumentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1)
    content_type: str | None = None
    data_base64: str = Field(min_length=1)


class TriageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    documents: list[TriageDocumentRequest] = Field(min_length=1, max_length=5)
    hint_text: str | None = None
    fixture_id: FixtureId | None = None
    locale: Literal["th", "en"] = "en"


class CopilotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor: str = Field(min_length=1)
    message: str = Field(min_length=1, max_length=1000)
    locale: Literal["th", "en"] = "th"

    @field_validator("actor", "message")
    @classmethod
    def value_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("value must not be blank")
        return value.strip()


class DraftMemoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor: str = Field(min_length=1)
    tone: Literal["polite_vendor", "internal_escalation"] = "polite_vendor"
    locale: Literal["th", "en"] = "th"

    @field_validator("actor")
    @classmethod
    def actor_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("actor must not be blank")
        return value.strip()


def create_agent_router(triage_service: AgentTriageService, review_service: ReviewService) -> APIRouter:
    router = APIRouter(tags=["agent"])

    def run(operation, *args):
        try:
            return operation(*args)
        except ReviewError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error

    @router.post("/api/agent/triage")
    async def triage(request: Request) -> dict[str, Any]:
        try:
            payload = TriageRequest.model_validate(await request.json())
            return triage_service.triage(
                [document.model_dump() for document in payload.documents],
                payload.hint_text,
                payload.fixture_id,
                payload.locale,
            )
        except (binascii.Error, ValidationError, ValueError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @router.post("/api/inspections/{inspection_id}/copilot")
    def copilot(inspection_id: str, request: CopilotRequest) -> dict[str, Any]:
        return run(review_service.ask_copilot, inspection_id, request.actor, request.message, request.locale)

    @router.post("/api/inspections/{inspection_id}/draft-memo")
    def draft_memo(inspection_id: str, request: DraftMemoRequest) -> dict[str, Any]:
        return run(review_service.draft_memo, inspection_id, request.actor, request.tone, request.locale)

    return router
