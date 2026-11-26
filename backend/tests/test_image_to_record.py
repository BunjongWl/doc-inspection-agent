import asyncio
import struct
import zlib

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.interfaces import OCRResult
from backend.app.providers.mock import MockOCRProvider, MockReasoningProvider
from backend.app.repositories import SQLiteRepository
from backend.app.services.image_to_record import ImageToRecordService


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_chunk(chunk_type, data):
    payload = chunk_type + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)


def png_header():
    return png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))


def valid_png():
    scanline = b"\x00\x00\x00\x00"
    return PNG_SIGNATURE + png_header() + png_chunk(b"IDAT", zlib.compress(scanline)) + png_chunk(b"IEND", b"")


def png_with_idat(data):
    return PNG_SIGNATURE + png_header() + png_chunk(b"IDAT", data) + png_chunk(b"IEND", b"")


def corrupt_checksum():
    image = bytearray(valid_png())
    image[len(PNG_SIGNATURE) + 8 + 13] ^= 0xFF
    return bytes(image)


def make_request(content_type, body):
    messages = [{"type": "http.request", "body": body, "more_body": False}]

    async def receive():
        return messages.pop(0)

    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/inspections/image-to-record",
            "headers": [(b"content-type", content_type.encode())],
            "query_string": b"",
            "server": ("testserver", 80),
            "client": ("testclient", 123),
            "scheme": "http",
        },
        receive,
    )


def endpoint_for(app):
    return next(route.endpoint for route in app.routes if getattr(route, "path", None) == "/api/inspections/image-to-record")


def test_image_to_record_returns_reviewable_staged_record(tmp_path):
    app = create_app(Settings(database_path=str(tmp_path / "inspection.sqlite3")))
    result = asyncio.run(endpoint_for(app)(make_request("image/png", valid_png())))
    staged = SQLiteRepository(str(tmp_path / "inspection.sqlite3")).get_inspection(result["inspection_id"])

    assert result["extracted_data"]["date"] == "2026-11-26"
    assert result["extracted_data"]["requester"] == "Sample Requester"
    assert result["extracted_data"]["items"] == ["Sample Cable"]
    assert result["extracted_data"]["quantity"] == [2]
    assert result["extracted_data"]["unit"] == ["pieces"]
    assert result["checklist"]
    assert result["processing_source"] == "mock-ocr"
    assert result["overall_status"] == "READY_TO_APPROVE"
    assert staged["status"] == "READY_TO_APPROVE"
    assert "image_bytes" not in staged["result"]


def test_missing_required_fields_are_staged_for_review(tmp_path):
    profile_registry = ProfileRegistry()
    profile = profile_registry.load("IMAGE_TO_RECORD")

    class PartialOCR:
        def extract(self, image_bytes, selected_profile, fixture_id=None):
            return OCRResult(
                profile_id=selected_profile.profile_id,
                raw_text="Synthetic partial request",
                extracted_data={"requester": "Sample Requester"},
                provider="mock-ocr-partial",
            )

    service = ImageToRecordService(
        SQLiteRepository(str(tmp_path / "inspection.sqlite3")),
        profile_registry,
        PartialOCR(),
        MockReasoningProvider(),
    )
    result = service.inspect(valid_png())

    assert result["overall_status"] == "NEEDS_REVIEW"
    assert any(item["reason"] == "Required value is missing" for item in result["checklist"])
    assert SQLiteRepository(str(tmp_path / "inspection.sqlite3")).get_inspection(result["inspection_id"])["status"] == "NEEDS_REVIEW"


@pytest.mark.parametrize(
    ("content_type", "body", "status_code"),
    [
        ("image/png", b"", 400),
        ("image/jpeg", valid_png(), 415),
        ("image/png", b"not-a-png", 400),
        ("image/png", PNG_SIGNATURE, 400),
        ("image/png", valid_png()[:-1], 400),
        ("image/png", valid_png()[:-12], 400),
        ("image/png", corrupt_checksum(), 400),
        ("image/png", png_with_idat(b"not-zlib-data"), 400),
        ("image/png", png_with_idat(zlib.compress(b"\x00\x00")), 400),
    ],
)
def test_invalid_upload_is_rejected_without_creating_database(tmp_path, content_type, body, status_code):
    app = create_app(Settings(database_path=str(tmp_path / "inspection.sqlite3")))

    with pytest.raises(HTTPException) as error:
        asyncio.run(endpoint_for(app)(make_request(content_type, body)))

    assert error.value.status_code == status_code
    assert not (tmp_path / "inspection.sqlite3").exists()
