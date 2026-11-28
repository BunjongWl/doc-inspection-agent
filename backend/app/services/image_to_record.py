import struct
import time
import zlib
from datetime import datetime, timezone
from uuid import uuid4

from backend.app.contracts import CheckStatus, ChecklistItem, InspectionResult, OverallStatus
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.interfaces import OCRProvider, ReasoningProvider
from backend.app.repositories import SQLiteRepository
from backend.app.services.agent_engine import InspectionAgentEngine, localize_checklist
from backend.app.services.document_media import normalize_document_bytes

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
PNG_DEPTHS = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8}, 4: {8, 16}, 6: {8, 16}}
PNG_CRITICAL_CHUNKS = {b"IHDR", b"PLTE", b"IDAT", b"IEND"}
PNG_PASSES = (
    (0, 0, 8, 8),
    (4, 0, 8, 8),
    (0, 4, 4, 8),
    (2, 0, 4, 4),
    (0, 2, 2, 4),
    (1, 0, 2, 2),
    (0, 1, 1, 2),
)


def _invalid_png(reason: str) -> ValueError:
    return ValueError(f"Invalid PNG image: {reason}")


def _scanline_rows(width: int, height: int, channels: int, bit_depth: int, interlace: int) -> list[tuple[int, int]]:
    if interlace == 0:
        return [(height, (width * channels * bit_depth + 7) // 8)]
    rows = []
    for start_x, start_y, step_x, step_y in PNG_PASSES:
        pass_width = (width - start_x + step_x - 1) // step_x if width > start_x else 0
        pass_height = (height - start_y + step_y - 1) // step_y if height > start_y else 0
        if pass_width and pass_height:
            rows.append((pass_height, (pass_width * channels * bit_depth + 7) // 8))
    return rows


def validate_png(image_bytes: bytes) -> None:
    if not image_bytes or not image_bytes.startswith(PNG_SIGNATURE):
        raise _invalid_png("the PNG signature is missing")
    position = len(PNG_SIGNATURE)
    header = None
    has_palette = False
    idat_parts = []
    idat_run_ended = False
    ends_with_iend = False
    while position < len(image_bytes):
        if position + 8 > len(image_bytes):
            raise _invalid_png("a chunk header is truncated")
        length, chunk_type = struct.unpack(">I4s", image_bytes[position:position + 8])
        if not all(65 <= byte <= 90 or 97 <= byte <= 122 for byte in chunk_type):
            raise _invalid_png("a chunk type is invalid")
        data_start = position + 8
        data_end = data_start + length
        crc_end = data_end + 4
        if crc_end > len(image_bytes):
            raise _invalid_png("a chunk is truncated")
        data = image_bytes[data_start:data_end]
        expected_crc = struct.unpack(">I", image_bytes[data_end:crc_end])[0]
        if zlib.crc32(chunk_type + data) & 0xFFFFFFFF != expected_crc:
            raise _invalid_png("a chunk checksum does not match")
        if chunk_type != b"IDAT" and idat_parts:
            idat_run_ended = True
        if header is None and chunk_type != b"IHDR":
            raise _invalid_png("IHDR is not the first chunk")
        if chunk_type == b"IHDR":
            if header is not None:
                raise _invalid_png("IHDR appears more than once")
            if length != 13:
                raise _invalid_png("IHDR has the wrong length")
            header = struct.unpack(">IIBBBBB", data)
        elif chunk_type == b"PLTE":
            if idat_parts:
                raise _invalid_png("PLTE appears after IDAT")
            if length == 0 or length % 3 or length > 768:
                raise _invalid_png("PLTE has the wrong length")
            has_palette = True
        elif chunk_type == b"IDAT":
            if idat_run_ended:
                raise _invalid_png("IDAT chunks are not consecutive")
            idat_parts.append(data)
        elif chunk_type == b"IEND":
            if length != 0:
                raise _invalid_png("IEND carries data")
            ends_with_iend = True
            position = crc_end
            break
        elif chunk_type not in PNG_CRITICAL_CHUNKS and not chunk_type[0] & 0x20:
            raise _invalid_png(f"an unknown critical chunk {chunk_type!r} is present")
        position = crc_end
    if header is None:
        raise _invalid_png("IHDR is missing")
    if not idat_parts:
        raise _invalid_png("IDAT is missing")
    if not ends_with_iend:
        raise _invalid_png("IEND is missing")
    if position != len(image_bytes):
        raise _invalid_png("data follows IEND")
    width, height, bit_depth, colour_type, compression, filter_method, interlace = header
    if width == 0 or height == 0:
        raise _invalid_png("the image has no pixels")
    if width * height > 100_000_000:
        raise _invalid_png("the image is too large")
    if colour_type not in PNG_CHANNELS or bit_depth not in PNG_DEPTHS[colour_type]:
        raise _invalid_png("the colour type or bit depth is unsupported")
    if compression != 0 or filter_method != 0 or interlace not in (0, 1):
        raise _invalid_png("an IHDR method value is invalid")
    if colour_type == 3 and not has_palette:
        raise _invalid_png("a palette image has no PLTE chunk")
    rows = _scanline_rows(width, height, PNG_CHANNELS[colour_type], bit_depth, interlace)
    expected_size = sum(count * (1 + row_bytes) for count, row_bytes in rows)
    decompressor = zlib.decompressobj()
    try:
        raw = decompressor.decompress(b"".join(idat_parts), expected_size + 1)
    except zlib.error as error:
        raise _invalid_png("the compressed image data is corrupt") from error
    if len(raw) != expected_size or not decompressor.eof or decompressor.unused_data:
        raise _invalid_png("the image data has the wrong size")
    offset = 0
    for count, row_bytes in rows:
        for _ in range(count):
            if raw[offset] > 4:
                raise _invalid_png("a scanline filter type is invalid")
            offset += 1 + row_bytes


class ImageToRecordService:
    def __init__(
        self,
        repository: SQLiteRepository,
        profile_registry: ProfileRegistry,
        ocr_provider: OCRProvider,
        reasoning_provider: ReasoningProvider,
        provider_mode: str = "mock",
        agent_engine: InspectionAgentEngine | None = None,
    ):
        self.repository = repository
        self.profile_registry = profile_registry
        self.ocr_provider = ocr_provider
        self.reasoning_provider = reasoning_provider
        self.provider_mode = provider_mode
        self.agent_engine = agent_engine or InspectionAgentEngine(
            repository=repository,
            reasoning_provider=reasoning_provider,
            provider_mode=provider_mode,
        )

    def inspect(self, image_bytes: bytes, locale: str = "en") -> dict[str, object]:
        started = time.perf_counter()
        image_bytes = normalize_document_bytes(image_bytes, "document image", strict_png_chunks=True)
        profile = self.profile_registry.load("IMAGE_TO_RECORD")
        ocr_result = self.ocr_provider.extract(image_bytes, profile)
        result = self.reasoning_provider.evaluate(profile, ocr_result)
        elapsed = round(time.perf_counter() - started, 4)
        provider_error = ocr_result.extracted_data.get("_provider_error")
        checklist = list(result.checklist)
        if provider_error:
            checklist.insert(
                0,
                ChecklistItem(
                    rule_name="ocr_provider_status",
                    doc_1_value=None,
                    reference_value=None,
                    status=CheckStatus.WARNING,
                    reason=f"Live OCR is unavailable; human review is required: {provider_error}",
                ),
            )
        processing_node = result.processing_node
        if self.provider_mode == "live":
            processing_node = (
                "live-ocr+live-reasoning"
                if result.processing_node.startswith("live-ocr")
                else "live-ocr+deterministic-checks"
            )
        analysis = self.agent_engine.analyze(profile, result.extracted_data, checklist, locale=locale)
        checklist = localize_checklist(checklist, locale) + analysis.policy_items
        overall_status = OverallStatus.NEEDS_REVIEW if provider_error else result.overall_status
        if any(item.status != CheckStatus.PASS for item in analysis.policy_items):
            overall_status = OverallStatus.NEEDS_REVIEW
        result = InspectionResult(
            profile_id=result.profile_id,
            mode=result.mode,
            overall_status=overall_status,
            extracted_data=result.extracted_data,
            checklist=checklist,
            processing_node=processing_node,
            latency_sec=elapsed,
            field_evidence=result.field_evidence,
            agent_steps=analysis.steps,
            anomalies=analysis.anomalies,
            executive_summary=analysis.executive_summary,
            recommended_action=analysis.recommended_action,
            draft_vendor_memo=analysis.draft_vendor_memo,
            risk_level=analysis.risk_level,
            executive_brief_lines=analysis.executive_brief_lines,
        )
        processing_source = ocr_result.provider
        if processing_source.startswith("live-ocr"):
            processing_source = "live-ocr"
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        inspection_id = str(uuid4())
        serialized_result = result.model_dump(mode="json")
        serialized_result["locale"] = locale
        record = {
            "inspection_id": inspection_id,
            "profile_id": profile.profile_id.value,
            "mode": profile.mode.value,
            "status": result.overall_status.value,
            "result": serialized_result,
            "created_at": now,
            "updated_at": now,
        }
        self.repository.initialize()
        self.repository.create_inspection(record)
        return {
            **serialized_result,
            "inspection_id": inspection_id,
            "processing_source": processing_source,
        }
