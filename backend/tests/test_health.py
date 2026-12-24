from fastapi.testclient import TestClient

from app.main import API_VERSION


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": API_VERSION}
