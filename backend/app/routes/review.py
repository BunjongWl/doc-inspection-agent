from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.app.services.review import ReviewError, ReviewService


class FieldEditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str = Field(min_length=1)
    value: Any
    actor: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class RecheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor: str = Field(min_length=1)
    locale: Literal["th", "en"] | None = None


class ConfirmationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(min_length=1)
    actor: str = Field(min_length=1)
    reason: str = Field(min_length=1)


def create_review_router(service: ReviewService) -> APIRouter:
    router = APIRouter(prefix="/api/inspections", tags=["review"])

    def run(operation, *args):
        try:
            return operation(*args)
        except ReviewError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error

    @router.get("")
    def list_recent(limit: int = Query(default=20, ge=1, le=100)) -> dict[str, Any]:
        return run(service.list_recent, limit)

    @router.get("/{inspection_id}")
    def get_review(inspection_id: str) -> dict[str, Any]:
        return run(service.get, inspection_id)

    @router.patch("/{inspection_id}/fields")
    def edit_field(inspection_id: str, request: FieldEditRequest) -> dict[str, Any]:
        return run(service.edit, inspection_id, request.field, request.value, request.actor, request.reason)

    @router.post("/{inspection_id}/recheck")
    def recheck(inspection_id: str, request: RecheckRequest) -> dict[str, Any]:
        return run(service.recheck, inspection_id, request.actor, request.locale)

    @router.post("/{inspection_id}/confirm")
    def confirm(inspection_id: str, request: ConfirmationRequest) -> dict[str, Any]:
        return run(service.confirm, inspection_id, request.actor, request.action, request.reason)

    return router
