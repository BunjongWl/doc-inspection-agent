from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import Settings
from backend.app.routes.agent import create_agent_router
from backend.app.routes.export import create_export_router
from backend.app.routes.inspections import create_image_vs_api_router, create_inspection_router
from backend.app.routes.mock_etl import create_mock_etl_router
from backend.app.routes.profile_routes import create_profile_router
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.live_openai import LiveOpenAIOCRProvider, LiveOpenAIReasoningProvider
from backend.app.providers.mock import MockOCRProvider, MockReasoningProvider
from backend.app.repositories import SQLiteRepository
from backend.app.routes.review import create_review_router
from backend.app.services.agent_engine import InspectionAgentEngine
from backend.app.services.agent_triage import AgentTriageService
from backend.app.services.image_to_record import ImageToRecordService
from backend.app.services.image_vs_image import ImageVsImageService
from backend.app.services.image_vs_api import ImageVsAPIService
from backend.app.services.export import ExportService
from backend.app.services.profile_assistant import ProfileAssistantService
from backend.app.services.review import ReviewService


def create_app(
    settings: Settings | None = None,
    image_to_record_service: ImageToRecordService | None = None,
    review_service: ReviewService | None = None,
) -> FastAPI:
    app = FastAPI(title="Configurable Document Inspection Agent")
    app.state.settings = settings or Settings()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(app.state.settings.allowed_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    profile_registry = ProfileRegistry(app.state.settings.profile_directory)
    app.state.profile_registry = profile_registry
    live = app.state.settings.provider_mode == "live"
    if live:
        live_settings = app.state.settings
        shared_ocr_provider = LiveOpenAIOCRProvider(
            live_settings.effective_ocr_api_base,
            live_settings.effective_ocr_api_key,
            live_settings.effective_ocr_model,
            live_settings.provider_timeout_sec,
            llm_api_base=live_settings.effective_llm_api_base,
            llm_api_key=live_settings.effective_llm_api_key,
            llm_model=live_settings.effective_llm_model,
            ocr_api_style=live_settings.resolved_ocr_api_style,
        )
        reasoning_provider = LiveOpenAIReasoningProvider(
            live_settings.effective_llm_api_base,
            live_settings.effective_llm_api_key,
            live_settings.effective_llm_model,
            live_settings.provider_timeout_sec,
        )
    else:
        shared_ocr_provider = MockOCRProvider()
        reasoning_provider = MockReasoningProvider()
    agent_engine = InspectionAgentEngine(
        repository=SQLiteRepository(app.state.settings.database_path),
        reasoning_provider=reasoning_provider,
        provider_mode=app.state.settings.provider_mode,
    )
    app.state.image_to_record_service = image_to_record_service or ImageToRecordService(
        repository=SQLiteRepository(app.state.settings.database_path),
        profile_registry=profile_registry,
        ocr_provider=shared_ocr_provider,
        reasoning_provider=reasoning_provider,
        provider_mode=app.state.settings.provider_mode,
        agent_engine=agent_engine,
    )
    app.state.image_vs_image_service = ImageVsImageService(
        repository=SQLiteRepository(app.state.settings.database_path),
        profile_registry=profile_registry,
        ocr_provider=shared_ocr_provider if live else None,
        provider_mode=app.state.settings.provider_mode,
        reasoning_provider=reasoning_provider if live else None,
        agent_engine=agent_engine,
    )
    app.include_router(create_inspection_router(app.state.image_vs_image_service))
    app.state.image_vs_api_service = ImageVsAPIService(
        repository=SQLiteRepository(app.state.settings.database_path),
        profile_registry=profile_registry,
        ocr_provider=shared_ocr_provider if live else None,
        provider_mode=app.state.settings.provider_mode,
        reasoning_provider=reasoning_provider if live else None,
        agent_engine=agent_engine,
    )
    app.include_router(create_image_vs_api_router(app.state.image_vs_api_service))
    app.state.review_service = review_service or ReviewService(
        repository=SQLiteRepository(app.state.settings.database_path),
        profile_registry=profile_registry,
        reasoning_provider=reasoning_provider,
        image_vs_image_service=app.state.image_vs_image_service,
        image_vs_api_service=app.state.image_vs_api_service,
        agent_engine=agent_engine,
    )
    app.include_router(create_review_router(app.state.review_service))
    app.state.agent_triage_service = AgentTriageService(
        repository=SQLiteRepository(app.state.settings.database_path),
        profile_registry=profile_registry,
        image_vs_image_service=app.state.image_vs_image_service,
        image_vs_api_service=app.state.image_vs_api_service,
        image_to_record_service=app.state.image_to_record_service,
        ocr_provider=shared_ocr_provider,
        reasoning_provider=reasoning_provider,
        provider_mode=app.state.settings.provider_mode,
    )
    app.include_router(create_agent_router(app.state.agent_triage_service, app.state.review_service))
    app.state.export_service = ExportService(SQLiteRepository(app.state.settings.database_path))
    app.include_router(create_export_router(app.state.export_service))
    app.include_router(create_mock_etl_router())
    app.state.profile_assistant_service = ProfileAssistantService(
        profile_registry=profile_registry,
        repository=SQLiteRepository(app.state.settings.database_path),
        reasoning_provider=reasoning_provider,
        provider_mode=app.state.settings.provider_mode,
    )
    app.include_router(create_profile_router(profile_registry, app.state.profile_assistant_service))

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/runtime")
    def runtime() -> dict[str, object]:
        runtime_settings = app.state.settings
        return {
            "provider_mode": runtime_settings.provider_mode,
            "topology": runtime_settings.topology,
            "ocr_api_style": runtime_settings.resolved_ocr_api_style,
            "ocr_configured": bool(
                runtime_settings.effective_ocr_api_base and runtime_settings.effective_ocr_model
            ),
            "llm_configured": bool(
                runtime_settings.effective_llm_api_base and runtime_settings.effective_llm_model
            ),
            "ocr_auth_configured": bool(runtime_settings.effective_ocr_api_key),
            "llm_auth_configured": bool(runtime_settings.effective_llm_api_key),
        }

    @app.post("/api/inspections/image-to-record")
    async def image_to_record(request: Request, locale: Literal["th", "en"] = "en") -> dict[str, object]:
        media_type = request.headers.get("content-type", "").split(";", maxsplit=1)[0].strip().lower()
        if media_type not in {"image/png", "application/pdf"}:
            raise HTTPException(status_code=415, detail="Only image/png and application/pdf uploads are accepted")
        image_bytes = await request.body()
        try:
            return app.state.image_to_record_service.inspect(image_bytes, locale)
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    return app


app = create_app()
