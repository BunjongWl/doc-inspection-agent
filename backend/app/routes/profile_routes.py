from typing import Any

from fastapi import APIRouter, HTTPException

from backend.app.profiles.registry import ProfileNotFoundError, ProfileRegistry, ProfileValidationError


def create_profile_router(registry: ProfileRegistry) -> APIRouter:
    router = APIRouter(prefix="/api/profiles", tags=["profiles"])

    def run(operation, *args):
        try:
            return operation(*args).model_dump(mode="json")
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

    return router
