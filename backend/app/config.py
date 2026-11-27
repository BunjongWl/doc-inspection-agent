import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()

PROVIDER_MODES = ("mock", "live")
OCR_API_STYLES = ("auto", "openai", "ollama_markdown")


def _env_int(name: str, fallback: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return fallback
    try:
        return int(raw)
    except ValueError as error:
        raise ValueError(f"{name} must be a whole number, got {raw!r}") from error


def _env_text(name: str, fallback: str = "") -> str:
    raw = os.getenv(name)
    if raw is None:
        return fallback
    return raw.strip()


def _env_provider_mode() -> str:
    mode = _env_text("INSPECTION_PROVIDER_MODE", "mock").lower() or "mock"
    if mode not in PROVIDER_MODES:
        raise ValueError(f"INSPECTION_PROVIDER_MODE must be one of {PROVIDER_MODES}, got {mode!r}")
    return mode


def _env_ocr_api_style() -> str:
    style = _env_text("OCR_API_STYLE", "auto").lower() or "auto"
    if style not in OCR_API_STYLES:
        raise ValueError(f"OCR_API_STYLE must be one of {OCR_API_STYLES}, got {style!r}")
    return style


def _env_positive_float(name: str, fallback: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return fallback
    try:
        value = float(raw)
    except ValueError as error:
        raise ValueError(f"{name} must be a positive number, got {raw!r}") from error
    if value <= 0:
        raise ValueError(f"{name} must be a positive number, got {raw!r}")
    return value


def _env_origins(frontend_port: int) -> tuple[str, ...]:
    raw = os.getenv("ALLOWED_ORIGINS")
    if raw is None or raw.strip() == "":
        return (f"http://localhost:{frontend_port}", f"http://127.0.0.1:{frontend_port}")
    origins = tuple(part.strip() for part in raw.split(",") if part.strip())
    if not origins:
        raise ValueError("ALLOWED_ORIGINS must hold at least one origin")
    return origins


@dataclass(frozen=True)
class Settings:
    environment: str = "development"
    database_path: str = field(
        default_factory=lambda: os.getenv("DATABASE_PATH") or "backend/data/inspection.sqlite3"
    )
    profile_directory: str | None = None
    backend_host: str = field(default_factory=lambda: os.getenv("BACKEND_HOST") or "127.0.0.1")
    backend_port: int = field(default_factory=lambda: _env_int("BACKEND_PORT", 8098))
    frontend_port: int = field(default_factory=lambda: _env_int("FRONTEND_PORT", 3098))
    allowed_origins: tuple[str, ...] = field(
        default_factory=lambda: _env_origins(_env_int("FRONTEND_PORT", 3098))
    )
    provider_mode: str = field(default_factory=_env_provider_mode)
    ocr_api_base: str = field(default_factory=lambda: _env_text("OCR_API_BASE"))
    ocr_api_key: str = field(default_factory=lambda: _env_text("OCR_API_KEY"))
    ocr_model: str = field(default_factory=lambda: _env_text("OCR_MODEL"))
    ocr_api_style: str = field(default_factory=_env_ocr_api_style)
    llm_api_base: str = field(default_factory=lambda: _env_text("LLM_API_BASE"))
    llm_api_key: str = field(default_factory=lambda: _env_text("LLM_API_KEY"))
    llm_model: str = field(default_factory=lambda: _env_text("LLM_MODEL"))
    provider_timeout_sec: float = field(
        default_factory=lambda: _env_positive_float("PROVIDER_TIMEOUT_SEC", 30.0)
    )
