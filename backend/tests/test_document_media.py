import io

import pypdfium2
import pytest

from backend.app.services.document_media import (
    PDF_SIGNATURE,
    PNG_SIGNATURE,
    create_blank_pdf_bytes,
    normalize_document_bytes,
    render_pdf_first_page_to_png,
)
from backend.app.services.image_to_record import validate_png


def empty_pdf_bytes():
    document = pypdfium2.PdfDocument.new()
    try:
        buffer = io.BytesIO()
        document.save(buffer)
        return buffer.getvalue()
    finally:
        document.close()


def test_blank_pdf_fixture_starts_with_pdf_header():
    pdf_bytes = create_blank_pdf_bytes()

    assert pdf_bytes.startswith(PDF_SIGNATURE)
    assert len(pdf_bytes) > 0


def test_pdf_first_page_renders_to_valid_png():
    png_bytes = render_pdf_first_page_to_png(create_blank_pdf_bytes(120, 80), scale=2.0)

    validate_png(png_bytes)
    assert png_bytes.startswith(PNG_SIGNATURE)
    width, height = int.from_bytes(png_bytes[16:20], "big"), int.from_bytes(png_bytes[20:24], "big")
    assert (width, height) == (240, 160)


def test_normalize_converts_pdf_and_passes_png_bytes_through():
    pdf_bytes = create_blank_pdf_bytes()

    converted = normalize_document_bytes(pdf_bytes)
    passthrough = normalize_document_bytes(PNG_SIGNATURE + b"synthetic")

    validate_png(converted)
    assert passthrough == PNG_SIGNATURE + b"synthetic"


def test_strict_png_chunks_rejects_signature_only_input():
    with pytest.raises(ValueError, match="IHDR is missing"):
        normalize_document_bytes(PNG_SIGNATURE, strict_png_chunks=True)

    assert normalize_document_bytes(PNG_SIGNATURE) == PNG_SIGNATURE


@pytest.mark.parametrize(
    "bad_bytes",
    [b"", b"not-a-doc", b"%PDF-1.7\ncorrupt", b"%PDF-broken", PDF_SIGNATURE],
)
def test_normalize_rejects_empty_unreadable_and_corrupt_inputs(bad_bytes):
    with pytest.raises(ValueError):
        normalize_document_bytes(bad_bytes)


def test_zero_page_pdf_is_rejected_with_value_error():
    with pytest.raises(ValueError, match="could not be opened"):
        normalize_document_bytes(empty_pdf_bytes())


def test_normalize_writes_no_file_to_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    normalize_document_bytes(create_blank_pdf_bytes())

    assert list(tmp_path.iterdir()) == []
