import struct
import zlib

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.interfaces import OCRResult
from backend.app.providers.mock import MockOCRProvider, MockReasoningProvider
from backend.app.repositories import SQLiteRepository
from backend.app.services.document_media import create_blank_pdf_bytes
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


def split_idat_png():
    compressed = zlib.compress(b"\x00\x00\x00\x00")
    return (
        PNG_SIGNATURE
        + png_header()
        + png_chunk(b"IDAT", compressed[:3])
        + png_chunk(b"IDAT", compressed[3:])
        + png_chunk(b"IEND", b"")
    )


def png_with_ancillary_between_idat():
    compressed = zlib.compress(b"\x00\x00\x00\x00")
    return (
        PNG_SIGNATURE
        + png_header()
        + png_chunk(b"IDAT", compressed[:3])
        + png_chunk(b"tEXt", b"Comment\x00Synthetic")
        + png_chunk(b"IDAT", compressed[3:])
        + png_chunk(b"IEND", b"")
    )


def corrupt_checksum():
    image = bytearray(valid_png())
    image[len(PNG_SIGNATURE) + 8 + 13] ^= 0xFF
    return bytes(image)


def post_upload(client, content_type, body):
    return client.post(
        "/api/inspections/image-to-record",
        content=body,
        headers={"content-type": content_type},
    )


def test_image_to_record_returns_reviewable_staged_record(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))
    response = post_upload(client, "image/png", valid_png())
    result = response.json()
    staged = SQLiteRepository(settings.database_path).get_inspection(result["inspection_id"])

    assert response.status_code == 200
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


def test_valid_png_with_adjacent_split_idat_chunks_succeeds(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))
    response = post_upload(client, "image/png", split_idat_png())
    result = response.json()
    staged = SQLiteRepository(settings.database_path).get_inspection(result["inspection_id"])

    assert response.status_code == 200
    assert result["overall_status"] == "READY_TO_APPROVE"
    assert staged["status"] == "READY_TO_APPROVE"


def test_ancillary_chunk_between_idat_chunks_is_rejected_before_providers(tmp_path):
    class UnusedOCR:
        def extract(self, image_bytes, selected_profile, fixture_id=None):
            raise AssertionError("the OCR provider must not run for an invalid PNG")

    class UnusedReasoning:
        def evaluate(self, selected_profile, ocr_result):
            raise AssertionError("the reasoning provider must not run for an invalid PNG")

    service = ImageToRecordService(
        SQLiteRepository(str(tmp_path / "inspection.sqlite3")),
        ProfileRegistry(),
        UnusedOCR(),
        UnusedReasoning(),
    )

    with pytest.raises(ValueError, match="IDAT chunks are not consecutive"):
        service.inspect(png_with_ancillary_between_idat())

    assert not (tmp_path / "inspection.sqlite3").exists()


def test_pdf_upload_returns_reviewable_staged_record(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))
    response = post_upload(client, "application/pdf", create_blank_pdf_bytes())
    result = response.json()
    staged = SQLiteRepository(settings.database_path).get_inspection(result["inspection_id"])

    assert response.status_code == 200
    assert result["extracted_data"]["requester"] == "Sample Requester"
    assert result["overall_status"] == "READY_TO_APPROVE"
    assert staged["status"] == "READY_TO_APPROVE"


def test_pdf_content_type_with_parameters_is_accepted(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))

    response = post_upload(client, "application/pdf; charset=binary", create_blank_pdf_bytes())

    assert response.status_code == 200


def test_pdf_content_type_with_junk_body_is_rejected(tmp_path):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))

    junk = post_upload(client, "application/pdf", b"not-pdf")

    assert junk.status_code == 400
    assert not (tmp_path / "inspection.sqlite3").exists()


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
        ("image/png", png_with_ancillary_between_idat(), 400),
        ("application/pdf", b"", 400),
        ("application/pdf", b"not-pdf", 400),
        ("application/pdf", b"%PDF-1.7\ncorrupt", 400),
    ],
)
def test_invalid_upload_is_rejected_without_creating_database(tmp_path, content_type, body, status_code):
    settings = Settings(database_path=str(tmp_path / "inspection.sqlite3"))
    client = TestClient(create_app(settings=settings))

    response = post_upload(client, content_type, body)

    assert response.status_code == status_code
    assert not (tmp_path / "inspection.sqlite3").exists()
