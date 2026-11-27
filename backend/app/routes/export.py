from fastapi import APIRouter, Response

from backend.app.services.export import ExportService


def create_export_router(service: ExportService) -> APIRouter:
    router = APIRouter(prefix="/api/exports", tags=["exports"])

    @router.get("/confirmed.csv")
    def confirmed_csv() -> Response:
        return Response(content=service.confirmed_csv(), media_type="text/csv; charset=utf-8")

    return router
