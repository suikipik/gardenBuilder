import sqlite3
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.helpers import PLAN

BIRCH = {
    "id": "plant-1",
    "species_id": "betula-pendula",
    "name": "Bouleau",
    "position_m": [2, 3],
    "height_m": 4,
    "crown_diameter_m": 2,
    "confidence": 1,
    "source": "manual",
}
CANDIDATE = BIRCH | {"id": "candidate-1", "name": "Candidat", "position_m": [3.5, 3]}
SCENARIO = {
    "name": "Avec un bouleau de plus",
    "candidate": CANDIDATE,
    "parameters": {"sun_azimuth_deg": 180, "sun_elevation_deg": 43},
}


def save_plants(client: TestClient, project_id: str, plants: list[dict]) -> dict:
    body = {"schema_version": "1.0", "plants": plants}
    return client.put(f"/api/projects/{project_id}/inventory", json=body).json()


@pytest.fixture
def garden_id(client: TestClient, plan_project_id: str) -> str:
    save_plants(client, plan_project_id, [BIRCH])
    return plan_project_id


def create(client: TestClient, project_id: str, **changes):
    return client.post(f"/api/projects/{project_id}/scenarios", json=SCENARIO | changes)


def scenarios(client: TestClient, project_id: str) -> list[dict]:
    return client.get(f"/api/projects/{project_id}/scenarios").json()


def test_variant_leaves_the_reference_untouched(client: TestClient, garden_id: str) -> None:
    project = client.get(f"/api/projects/{garden_id}").json()
    url = f"/api/projects/{garden_id}/simulations"
    simulation = client.post(url, json={}).json()

    response = create(client, garden_id)
    scenario = response.json()

    assert response.status_code == 201
    assert client.get(f"/api/projects/{garden_id}").json() == project
    assert client.get(f"{url}/latest").json() == simulation
    assert scenario["reference"]["inventory"]["plants"] == [BIRCH]
    assert scenario["variant"]["inventory"]["plants"] == [BIRCH, CANDIDATE]
    assert scenario["reference"]["states"] == simulation["states"]


def test_scenario_identifiers_and_origin(client: TestClient, garden_id: str) -> None:
    project = client.get(f"/api/projects/{garden_id}").json()
    scenario = create(client, garden_id).json()
    reference, variant = scenario["reference"], scenario["variant"]

    ids = {scenario["scenario_id"], reference["simulation_id"], variant["simulation_id"]}
    assert len(ids) == 3
    assert scenario["project_id"] == garden_id
    assert reference["input_revision"] == variant["input_revision"] == project["revision"]
    assert reference["engine_version"] == variant["engine_version"]
    assert reference["parameters"] == variant["parameters"] == SCENARIO["parameters"]


def test_differences_between_reference_and_variant(client: TestClient, garden_id: str) -> None:
    scenario = create(client, garden_id).json()
    reference, variant = scenario["reference"]["states"][0], scenario["variant"]["states"][0]

    assert variant["metrics"]["covered_area_m2"] > reference["metrics"]["covered_area_m2"]
    assert variant["metrics"]["shaded_area_m2"] > reference["metrics"]["shaded_area_m2"]
    assert reference["metrics"]["conflict_count"] == 0
    assert variant["metrics"]["conflict_count"] == 1
    assert variant["alerts"][0]["plant_ids"] == ["plant-1", "candidate-1"]


def test_scenarios_are_independent_and_persisted(
    client: TestClient, garden_id: str, tmp_path: Path
) -> None:
    first = create(client, garden_id).json()
    second = create(client, garden_id, name="Autre").json()

    assert scenarios(TestClient(create_app(tmp_path)), garden_id) == [first, second]


def test_rerun_uses_the_current_garden(client: TestClient, garden_id: str) -> None:
    before = create(client, garden_id).json()
    other = create(client, garden_id, name="Autre").json()
    url = f"/api/projects/{garden_id}/scenarios/{before['scenario_id']}"

    same = client.put(url, json=SCENARIO).json()
    assert same["variant"]["states"] == before["variant"]["states"]
    assert same["variant"]["simulation_id"] != before["variant"]["simulation_id"]

    project = save_plants(client, garden_id, [BIRCH | {"height_m": 6}])
    moved = CANDIDATE | {"position_m": [6, 3]}
    after = client.put(url, json=SCENARIO | {"candidate": moved}).json()

    assert after["scenario_id"] == before["scenario_id"]
    assert after["created_at"] == before["created_at"]
    assert after["candidate"] == moved
    assert after["reference"]["input_revision"] == project["revision"]
    assert after["reference"]["inventory"]["plants"][0]["height_m"] == 6
    assert after["variant"]["states"][0]["metrics"]["conflict_count"] == 0
    assert scenarios(client, garden_id) == [after, other]


def test_recalibration_moves_the_candidate_but_not_the_results(
    client: TestClient, garden_id: str
) -> None:
    before = create(client, garden_id).json()
    plan = deepcopy(PLAN)
    plan["calibration"]["distance_m"] = 16
    client.put(f"/api/projects/{garden_id}/plan", json=plan)

    [after] = scenarios(client, garden_id)

    assert after["candidate"]["position_m"] == [7, 6]
    assert after["reference"] == before["reference"]
    assert after["variant"] == before["variant"]


def test_invalid_scenarios_are_rejected(client: TestClient, garden_id: str) -> None:
    assert create(client, garden_id, candidate=BIRCH).status_code == 409
    assert create(client, garden_id, candidate=CANDIDATE | {"height_m": 0}).status_code == 422
    assert create(client, garden_id, name=" ").status_code == 422
    assert create(client, "unknown").status_code == 404
    unknown = f"/api/projects/{garden_id}/scenarios/unknown"
    assert client.put(unknown, json=SCENARIO).status_code == 404
    assert scenarios(client, garden_id) == []


def test_scenario_requires_a_reference(client: TestClient, plan_project_id: str) -> None:
    assert create(client, plan_project_id).status_code == 409


def test_scenario_of_another_project_is_not_reachable(client: TestClient, garden_id: str) -> None:
    scenario = create(client, garden_id).json()
    other = client.post("/api/projects", json={"name": "Autre jardin"}).json()["id"]

    url = f"/api/projects/{other}/scenarios/{scenario['scenario_id']}"
    assert client.put(url, json=SCENARIO).status_code == 404


def test_database_from_before_scenarios_still_opens(
    client: TestClient, garden_id: str, tmp_path: Path
) -> None:
    with sqlite3.connect(tmp_path / "garden.sqlite3") as db:
        db.execute("DROP TABLE scenarios")
    db.close()

    reopened = TestClient(create_app(tmp_path))

    assert scenarios(reopened, garden_id) == []
    assert create(reopened, garden_id).status_code == 201
