from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    environment: str = "development"
    database_path: str = "backend/data/inspection.sqlite3"
    profile_directory: str | None = None
    allowed_origins: tuple[str, ...] = ("http://localhost:3000", "http://127.0.0.1:3000")
