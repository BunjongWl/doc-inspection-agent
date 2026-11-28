import json
import struct
import zlib
from pathlib import Path

from backend.app.services.document_media import PNG_SIGNATURE


SET_IDS = (
    "synthetic_set_1",
    "synthetic_set_2",
    "synthetic_set_3",
    "freight_note_mismatch",
    "backdated_invoice",
)
DOCUMENTS = ("billing_note", "invoice", "purchase_order")
DEFAULT_FIXTURE_PATH = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "image_vs_image.json"
HEADER_COLOURS = {
    "synthetic_set_1": (37, 99, 235),
    "synthetic_set_2": (5, 150, 105),
    "synthetic_set_3": (217, 119, 6),
    "freight_note_mismatch": (124, 58, 237),
    "backdated_invoice": (185, 28, 28),
}


def generate_synthetic_billing_set(set_id: str, media_format: str = "pdf") -> dict[str, bytes]:
    if set_id not in SET_IDS:
        raise ValueError(f"Unknown synthetic billing set: {set_id}")
    if media_format not in {"pdf", "png"}:
        raise ValueError(f"Unsupported synthetic media format: {media_format}")
    data = json.loads(DEFAULT_FIXTURE_PATH.read_text(encoding="utf-8"))
    samples = data.get("samples", {})
    output: dict[str, bytes] = {}
    for document in DOCUMENTS:
        sample = samples.get(f"{set_id}_{document}")
        if sample is None:
            raise ValueError(f"Missing fixture for {set_id}_{document}")
        title = f"Synthetic {document.replace('_', ' ').title()} - {set_id}"
        lines = [title, ""] + _wrap(str(sample.get("raw_text", "")), 78)
        if media_format == "pdf":
            output[document] = _build_pdf(lines)
        else:
            output[document] = _build_png(set_id, lines)
    return output


def _wrap(text: str, width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _pdf_text(value: str) -> str:
    cleaned = "".join(character if 32 <= ord(character) < 127 else "?" for character in value)
    return cleaned.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_pdf(lines: list[str]) -> bytes:
    content = ["BT", "/F1 12 Tf", "72 780 Td"]
    for index, line in enumerate(lines):
        if index:
            content.append("0 -18 Td")
        content.append(f"({_pdf_text(line)}) Tj")
    content.append("ET")
    stream = "\n".join(content).encode("latin-1")
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream.decode('latin-1')}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    document = "%PDF-1.4\n"
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(document))
        document += f"{number} 0 obj\n{body}\nendobj\n"
    xref_offset = len(document)
    document += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    for offset in offsets:
        document += f"{offset:010d} 00000 n \n"
    document += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n"
    return document.encode("latin-1")


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    payload = chunk_type + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)


def _build_png(set_id: str, lines: list[str]) -> bytes:
    width = 640
    height = 840
    colour = HEADER_COLOURS[set_id]
    line_height = 26
    text_top = 128
    text_bottom = text_top + line_height * len(lines)
    rows: list[bytes] = []
    for y in range(height):
        if y < 96:
            row = bytes(colour) * width
        elif text_top <= y < text_bottom and (y - text_top) % line_height < 10:
            row = bytes((226, 232, 240)) * width
        else:
            row = bytes((255, 255, 255)) * width
        rows.append(b"\x00" + row)
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        PNG_SIGNATURE
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
        + _png_chunk(b"IEND", b"")
    )
