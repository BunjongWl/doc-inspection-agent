from typing import Any

from fastapi import APIRouter, HTTPException

from backend.app.config import Settings
from backend.app.profiles.registry import ProfileNotFoundError, ProfileRegistry, ProfileValidationError
from backend.app.repositories import SQLiteRepository
from backend.app.services.profile_assistant import ProfileAssistantService


def _default_assistant(registry: ProfileRegistry) -> ProfileAssistantService:
    try:
        repository = SQLiteRepository(Settings().database_path)
    except Exception:
        repository = None
    return ProfileAssistantService(registry, repository=repository)


def create_profile_router(
    registry: ProfileRegistry,
    assistant_service: ProfileAssistantService | None = None,
) -> APIRouter:
    assistant = assistant_service or _default_assistant(registry)
    router = APIRouter(prefix="/api/profiles", tags=["profiles"])

    def run(operation, *args):
        try:
            return operation(*args).model_dump(mode="json")
        except ProfileNotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ProfileValidationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    def assistant_run(operation, *args) -> dict[str, Any]:
        try:
            return operation(*args)
        except ProfileNotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ProfileValidationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    @router.get("")
    def list_profiles() -> list[dict[str, Any]]:
        return [profile.model_dump(mode="json") for profile in registry.list_profiles()]

    @router.get("/{profile_id}")
    def get_profile(profile_id: str) -> dict[str, Any]:
        return run(registry.load, profile_id)

    @router.put("/{profile_id}")
    def update_profile(profile_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return run(registry.save, profile_id, payload)

    @router.post("/{profile_id}/synthesize")
    def synthesize_profile(profile_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return assistant_run(
            assistant.synthesize_profile,
            profile_id,
            payload.get("prompt"),
            payload.get("locale", "th"),
        )

    @router.get("/{profile_id}/learn-corrections")
    def learn_profile_corrections(profile_id: str, locale: str = "th") -> dict[str, Any]:
        return assistant_run(assistant.learn_from_corrections, profile_id, locale)

    return router
