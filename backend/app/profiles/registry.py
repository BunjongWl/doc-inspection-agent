import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from backend.app.contracts import ProfileDefinition, ProfileId


class ProfileNotFoundError(ValueError):
    pass


class ProfileValidationError(ValueError):
    pass


def _replace_with_retry(source: str, target: Path, attempts: int = 5, delay_sec: float = 0.02) -> None:
    for attempt in range(attempts):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay_sec)


class ProfileRegistry:
    def __init__(self, profile_directory: str | Path | None = None):
        default_directory = Path(__file__).resolve().parents[2] / "data" / "profiles"
        self.profile_directory = Path(profile_directory) if profile_directory is not None else default_directory

    def list_profiles(self) -> list[ProfileDefinition]:
        return [self.load(selected_profile.value) for selected_profile in ProfileId]

    def load(self, profile_id: str) -> ProfileDefinition:
        selected_profile = self._selected_profile(profile_id)
        profile_path = self._profile_path(selected_profile)
        if not profile_path.is_file():
            raise ProfileNotFoundError(f"profile definition is missing: {selected_profile.value}")
        try:
            data = json.loads(profile_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ProfileValidationError(
                f"profile definition is invalid JSON: {selected_profile.value}"
            ) from error
        return self._validated(selected_profile, data, "profile definition is invalid")

    def save(self, profile_id: str, payload: dict[str, Any]) -> ProfileDefinition:
        selected_profile = self._selected_profile(profile_id)
        body_profile_id = payload.get("profile_id")
        if body_profile_id != selected_profile.value:
            raise ProfileValidationError(
                f"profile_id in the request body must match the path profile_id: {selected_profile.value}"
            )
        profile = self._validated(selected_profile, payload, "profile definition is invalid")
        self._write_profile(self._profile_path(selected_profile), profile)
        return profile

    def _selected_profile(self, profile_id: str) -> ProfileId:
        try:
            return ProfileId(profile_id)
        except ValueError as error:
            raise ProfileNotFoundError(f"unknown profile_id: {profile_id}") from error

    def _profile_path(self, selected_profile: ProfileId) -> Path:
        return self.profile_directory / f"{selected_profile.value.lower()}.json"

    def _validated(self, selected_profile: ProfileId, data: Any, prefix: str) -> ProfileDefinition:
        try:
            return ProfileDefinition.model_validate(data)
        except ValidationError as error:
            detail = "; ".join(self._error_text(entry) for entry in error.errors())
            raise ProfileValidationError(f"{prefix}: {selected_profile.value}: {detail}") from error

    @staticmethod
    def _error_text(entry: dict[str, Any]) -> str:
        location = ".".join(str(part) for part in entry["loc"])
        return f"{location}: {entry['msg']}" if location else entry["msg"]

    def _write_profile(self, profile_path: Path, profile: ProfileDefinition) -> None:
        profile_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            dir=profile_path.parent, prefix=f"{profile_path.stem}-", suffix=".tmp"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as temporary_file:
                json.dump(profile.model_dump(mode="json"), temporary_file, indent=2, ensure_ascii=False)
                temporary_file.write("\n")
            _replace_with_retry(temporary_name, profile_path)
        except BaseException:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)
            raise
