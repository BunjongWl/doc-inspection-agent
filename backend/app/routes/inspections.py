import base64
import binascii
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.app.services.image_vs_image import ImageVsImageService
from backend.app.services.image_vs_api import ImageVsAPIService


class ImageVsImageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_image_base64: str = Field(min_length=1)
    purchase_order_image_base64: str | None = Field(default=None, min_length=1)
    billing_note_image_base64: str | None = Field(default=None, min_length=1)
    purchase_order_number: str | None = None
    fixture_id: str = Field(default="matching", min_length=1)
    locale: Literal["th", "en"] = "en"


class ImageVsAPIRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_base64: str = Field(min_length=1)
    contract_no: str | None = None
    fixture_id: str = Field(default="matching", min_length=1)
    locale: Literal["th", "en"] = "en"


def create_inspection_router(service: ImageVsImageService) -> APIRouter:
    router = APIRouter(prefix="/api/inspections", tags=["inspections"])

    @router.post("/image-vs-image")
    async def image_vs_image(request: Request) -> dict[str, Any]:
        try:
            payload = ImageVsImageRequest.model_validate(await request.json())
            invoice_image = base64.b64decode(payload.invoice_image_base64, validate=True)
            purchase_order_image = base64.b64decode(payload.purchase_order_image_base64, validate=True) if payload.purchase_order_image_base64 is not None else None
            billing_note_image = base64.b64decode(payload.billing_note_image_base64, validate=True) if payload.billing_note_image_base64 is not None else None
            return service.inspect(invoice_image, purchase_order_image, payload.fixture_id, billing_note_image, payload.purchase_order_number, payload.locale)
        except (binascii.Error, ValueError, ValidationError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    return router


def create_image_vs_api_router(service: ImageVsAPIService) -> APIRouter:
    router = APIRouter(prefix="/api/inspections", tags=["inspections"])

    @router.post("/image-vs-api")
    async def image_vs_api(request: Request) -> dict[str, Any]:
        try:
            payload = ImageVsAPIRequest.model_validate(await request.json())
            image_bytes = base64.b64decode(payload.image_base64, validate=True)
            return service.inspect(image_bytes, payload.contract_no, payload.fixture_id, payload.locale)
        except (binascii.Error, ValueError, ValidationError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    return router
