import io
import struct
import zlib

import pypdfium2

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PDF_SIGNATURE = b"%PDF-"


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    payload = chunk_type + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)


def _encode_rgb_png(width: int, height: int, stride: int, pixels: bytes) -> bytes:
    rows = []
    for row in range(height):
        start = row * stride
        bgr = pixels[start:start + width * 3]
        rgb = bytearray(bgr)
        rgb[0::3] = bgr[2::3]
        rgb[2::3] = bgr[0::3]
        rows.append(b"\x00" + bytes(rgb))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        PNG_SIGNATURE
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(b"".join(rows)))
        + _png_chunk(b"IEND", b"")
    )


def create_blank_pdf_bytes(width: int = 200, height: int = 200) -> bytes:
    if width <= 0 or height <= 0:
        raise ValueError("The PDF page size must be positive")
    document = pypdfium2.PdfDocument.new()
    try:
        document.new_page(width, height)
        buffer = io.BytesIO()
        document.save(buffer)
        return buffer.getvalue()
    finally:
        document.close()


def render_pdf_first_page_to_png(pdf_bytes: bytes, scale: float = 2.0) -> bytes:
    if not pdf_bytes:
        raise ValueError("An empty PDF document cannot be converted to an image")
    if not pdf_bytes.startswith(PDF_SIGNATURE):
        raise ValueError("The document does not start with a PDF header")
    if scale <= 0:
        raise ValueError("The PDF render scale must be positive")
    try:
        document = pypdfium2.PdfDocument(pdf_bytes)
    except Exception as error:
        raise ValueError(f"The PDF document could not be opened: {error}") from error
    try:
        if len(document) == 0:
            raise ValueError("The PDF document has no pages")
        bitmap = document[0].render(scale=scale)
        return _encode_rgb_png(bitmap.width, bitmap.height, bitmap.stride, bytes(bitmap.buffer))
    except ValueError:
        raise
    except Exception as error:
        raise ValueError(f"The first PDF page could not be rendered: {error}") from error
    finally:
        document.close()


def normalize_document_bytes(
    file_bytes: bytes,
    label: str = "document",
    *,
    strict_png_chunks: bool = False,
) -> bytes:
    if not file_bytes:
        raise ValueError(f"A non-empty PNG or PDF {label} is required")
    if file_bytes.startswith(PNG_SIGNATURE):
        if strict_png_chunks:
            from backend.app.services.image_to_record import validate_png

            validate_png(file_bytes)
        return file_bytes
    if file_bytes.startswith(PDF_SIGNATURE):
        return render_pdf_first_page_to_png(file_bytes)
    raise ValueError(
        f"A non-empty PNG or PDF {label} is required; the bytes match neither a PNG nor a PDF signature"
    )
