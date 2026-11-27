import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()

PROVIDER_MODES = ("mock", "live")
OCR_API_STYLES = ("auto", "openai", "openai_markdown", "ollama_markdown")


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
    ai_api_base: str = field(default_factory=lambda: _env_text("AI_API_BASE"))
    ai_api_key: str = field(default_factory=lambda: _env_text("AI_API_KEY"))
    ai_model: str = field(default_factory=lambda: _env_text("AI_MODEL"))
    llm_api_base: str = field(default_factory=lambda: _env_text("LLM_API_BASE"))
    llm_api_key: str = field(default_factory=lambda: _env_text("LLM_API_KEY"))
    llm_model: str = field(default_factory=lambda: _env_text("LLM_MODEL"))
    provider_timeout_sec: float = field(
        default_factory=lambda: _env_positive_float("PROVIDER_TIMEOUT_SEC", 30.0)
    )

    @property
    def effective_ocr_api_base(self) -> str:
        return self.ocr_api_base or self.ai_api_base

    @property
    def effective_ocr_api_key(self) -> str:
        return self.ocr_api_key or self.ai_api_key

    @property
    def effective_ocr_model(self) -> str:
        return self.ocr_model or self.ai_model

    @property
    def resolved_ocr_api_style(self) -> str:
        if self.provider_mode == "mock":
            return "mock"
        if self.ocr_api_style != "auto":
            return self.ocr_api_style
        base = self.effective_ocr_api_base.lower()
        model = self.effective_ocr_model.lower()
        key = self.effective_ocr_api_key.strip().lower()
        if "opentyphoon.ai" in base or "ocr-markdown" in model:
            return "openai_markdown"
        if "typhoon-ocr" in model:
            if "scb10x/" in model or "11434" in base or key in {"", "ollama"}:
                return "ollama_markdown"
            if key:
                return "openai_markdown"
        return "openai"

    def _single_model_llm(self) -> tuple[str, str, str]:
        if (
            self.resolved_ocr_api_style == "openai"
            and self.effective_ocr_api_base
            and self.effective_ocr_model
            and not self.llm_api_base
            and not self.llm_model
        ):
            return self.effective_ocr_api_base, self.effective_ocr_api_key, self.effective_ocr_model
        return "", "", ""

    @property
    def effective_llm_api_base(self) -> str:
        return self.llm_api_base or self.ai_api_base or self._single_model_llm()[0]

    @property
    def effective_llm_api_key(self) -> str:
        return self.llm_api_key or self.ai_api_key or self._single_model_llm()[1]

    @property
    def effective_llm_model(self) -> str:
        return self.llm_model or self.ai_model or self._single_model_llm()[2]

    @property
    def topology(self) -> str:
        if self.provider_mode == "mock":
            return "mock"
        ocr_ready = bool(self.effective_ocr_api_base and self.effective_ocr_model)
        llm_ready = bool(self.effective_llm_api_base and self.effective_llm_model)
        if not ocr_ready and not llm_ready:
            return "unconfigured"
        if ocr_ready and not llm_ready:
            return "ocr_only"
        if llm_ready and not ocr_ready:
            return "llm_only"
        if (
            self.effective_ocr_api_base.strip() == self.effective_llm_api_base.strip()
            and self.effective_ocr_model.strip() == self.effective_llm_model.strip()
        ):
            return "single_model"
        return "split_ocr_llm"
