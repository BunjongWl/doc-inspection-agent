from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app


def test_health_route_returns_stable_status(tmp_path):
    client = TestClient(create_app(settings=Settings(database_path=str(tmp_path / "inspection.sqlite3"))))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
