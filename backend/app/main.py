from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import Settings
from backend.app.routes.export import create_export_router
from backend.app.routes.inspections import create_image_vs_api_router, create_inspection_router
from backend.app.routes.profile_routes import create_profile_router
from backend.app.profiles.registry import ProfileRegistry
from backend.app.providers.mock import MockOCRProvider, MockReasoningProvider
from backend.app.repositories import SQLiteRepository
from backend.app.routes.review import create_review_router
from backend.app.services.image_to_record import ImageToRecordService
from backend.app.services.image_vs_image import ImageVsImageService
from backend.app.services.image_vs_api import ImageVsAPIService
from backend.app.services.export import ExportService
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
    app.state.image_to_record_service = image_to_record_service or ImageToRecordService(
        repository=SQLiteRepository(app.state.settings.database_path),
        profile_registry=profile_registry,
        ocr_provider=MockOCRProvider(),
        reasoning_provider=MockReasoningProvider(),
    )
    app.state.review_service = review_service or ReviewService(
        repository=SQLiteRepository(app.state.settings.database_path),
        profile_registry=profile_registry,
    )
    app.include_router(create_review_router(app.state.review_service))
    app.state.export_service = ExportService(SQLiteRepository(app.state.settings.database_path))
    app.include_router(create_export_router(app.state.export_service))
    app.state.image_vs_image_service = ImageVsImageService(
        repository=SQLiteRepository(app.state.settings.database_path),
        profile_registry=profile_registry,
    )
    app.include_router(create_inspection_router(app.state.image_vs_image_service))
    app.state.image_vs_api_service = ImageVsAPIService(
        repository=SQLiteRepository(app.state.settings.database_path),
        profile_registry=profile_registry,
    )
    app.include_router(create_image_vs_api_router(app.state.image_vs_api_service))
    app.include_router(create_profile_router(profile_registry))

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/inspections/image-to-record")
    async def image_to_record(request: Request) -> dict[str, object]:
        media_type = request.headers.get("content-type", "").split(";", maxsplit=1)[0].strip().lower()
        if media_type not in {"image/png", "application/pdf"}:
            raise HTTPException(status_code=415, detail="Only image/png and application/pdf uploads are accepted")
        image_bytes = await request.body()
        try:
            return app.state.image_to_record_service.inspect(image_bytes)
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    return app


app = create_app()
