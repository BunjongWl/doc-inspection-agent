import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException

DEFAULT_FIXTURE_PATH = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "mock_po_etl.json"


def create_mock_etl_router(fixture_path: str | Path | None = None) -> APIRouter:
    router = APIRouter(prefix="/api/mock-etl", tags=["mock-etl"])
    path = Path(fixture_path) if fixture_path is not None else DEFAULT_FIXTURE_PATH

    def load_purchase_orders() -> list[dict[str, Any]]:
        return json.loads(path.read_text(encoding="utf-8"))["purchase_orders"]

    @router.get("/purchase-orders")
    def list_purchase_orders() -> dict[str, Any]:
        records = load_purchase_orders()
        return {"count": len(records), "purchase_orders": records}

    @router.get("/purchase-orders/{po_number}")
    def get_purchase_order(po_number: str) -> dict[str, Any]:
        record = next(
            (candidate for candidate in load_purchase_orders() if candidate["purchase_order_number"] == po_number),
            None,
        )
        if record is None:
            raise HTTPException(status_code=404, detail=f"purchase order not found: {po_number}")
        return record

    return router
