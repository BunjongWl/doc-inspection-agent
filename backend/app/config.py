import os
from dataclasses import dataclass, field


def _env_int(name: str, fallback: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return fallback
    try:
        return int(raw)
    except ValueError as error:
        raise ValueError(f"{name} must be a whole number, got {raw!r}") from error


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
