from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.helpers import PLAN, image_bytes, upload


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(tmp_path))


@pytest.fixture
def project_id(client: TestClient) -> str:
    return client.post("/api/projects", json={"name": "Mon jardin"}).json()["id"]


@pytest.fixture
def photo_project_id(client: TestClient, project_id: str) -> str:
    assert upload(client, project_id, image_bytes()).status_code == 200
    return project_id


@pytest.fixture
def plan_project_id(client: TestClient, photo_project_id: str) -> str:
    response = client.put(f"/api/projects/{photo_project_id}/plan", json=PLAN)
    assert response.status_code == 200
    return photo_project_id
