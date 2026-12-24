import sqlite3
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.helpers import PLAN

OAK = {
    "id": "plant-1",
    "species_id": "quercus-robur",
    "name": "Grand chêne",
    "position_m": [2.4, 1.8],
    "height_m": 9.5,
    "crown_diameter_m": 6,
    "confidence": 0.75,
    "source": "manual",
}
BROOM = OAK | {"id": "plant-2", "species_id": "cytisus-scoparius", "name": "Genêt"}
RUSHES = OAK | {"id": "plant-3", "species_id": "juncus-effusus", "name": "Joncs"}


def save(client: TestClient, project_id: str, plants: list[dict]):
    body = {"schema_version": "1.0", "plants": plants}
    return client.put(f"/api/projects/{project_id}/inventory", json=body)


def test_catalog_covers_the_three_kinds(client: TestClient) -> None:
    kinds = {species["kind"] for species in client.get("/api/species").json()}

    assert kinds == {"tree", "shrub", "groundcover"}


def test_create_update_delete_and_reopen(
    client: TestClient, plan_project_id: str, tmp_path: Path
) -> None:
    created = save(client, plan_project_id, [OAK, BROOM, RUSHES]).json()
    assert created["inventory"]["plants"] == [OAK, BROOM, RUSHES]

    taller = OAK | {"height_m": 11}
    updated = save(client, plan_project_id, [taller, RUSHES]).json()
    assert updated["revision"] == created["revision"] + 1

    reopened = TestClient(create_app(tmp_path)).get(f"/api/projects/{plan_project_id}").json()
    assert reopened == updated
    assert reopened["inventory"]["plants"] == [taller, RUSHES]
    assert reopened["plan"]["parcel"]["boundary"] == PLAN["parcel"]["boundary"]


def test_inventory_requires_plan(client: TestClient, photo_project_id: str) -> None:
    assert save(client, photo_project_id, [OAK]).status_code == 409


@pytest.mark.parametrize(
    "change",
    [
        {"height_m": 0},
        {"height_m": 81},
        {"crown_diameter_m": -1},
        {"confidence": 1.1},
        {"species_id": "unknown"},
        {"name": " "},
    ],
)
def test_invalid_plant_is_rejected(client: TestClient, plan_project_id: str, change: dict) -> None:
    assert save(client, plan_project_id, [OAK | change]).status_code == 422
    assert client.get(f"/api/projects/{plan_project_id}").json()["inventory"]["plants"] == []


def test_duplicate_ids_are_rejected(client: TestClient, plan_project_id: str) -> None:
    assert save(client, plan_project_id, [OAK, OAK]).status_code == 422


def test_recalibration_keeps_plants_on_the_same_pixel(
    client: TestClient, plan_project_id: str
) -> None:
    save(client, plan_project_id, [OAK])
    plan = deepcopy(PLAN)
    plan["calibration"]["distance_m"] = 16

    project = client.put(f"/api/projects/{plan_project_id}/plan", json=plan).json()
    plant = project["inventory"]["plants"][0]

    assert plant["position_m"] == [4.8, 3.6]
    assert (plant["height_m"], plant["crown_diameter_m"]) == (9.5, 6)


def test_plan_edit_without_recalibration_leaves_plants_alone(
    client: TestClient, plan_project_id: str
) -> None:
    save(client, plan_project_id, [OAK])
    plan = deepcopy(PLAN)
    plan["parcel"]["boundary"] = [[-1, -1], [8, 0], [8, 6]]

    project = client.put(f"/api/projects/{plan_project_id}/plan", json=plan).json()

    assert project["inventory"]["plants"] == [OAK]


def test_project_from_before_the_inventory_still_opens(
    client: TestClient, plan_project_id: str, tmp_path: Path
) -> None:
    before = client.get(f"/api/projects/{plan_project_id}").json()
    with sqlite3.connect(tmp_path / "garden.sqlite3") as db:
        db.execute("ALTER TABLE projects DROP COLUMN inventory")
        # Le plan du jalon 1 n'avait pas de ruisseaux.
        db.execute("UPDATE projects SET plan = json_remove(plan, '$.parcel.watercourses')")
    db.close()

    after = TestClient(create_app(tmp_path)).get(f"/api/projects/{plan_project_id}").json()

    assert after["plan"]["parcel"].pop("watercourses") == []
    before["plan"]["parcel"].pop("watercourses")
    assert after == before
