import sqlite3
from math import pi
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.catalog import CATALOG
from app.main import create_app
from app.models import Inventory, ParcelInput, Plant, SimulationParameters
from app.simulation import ENGINE_VERSION, grow, shadow_offset, simulate
from tests.helpers import PLAN

PARCEL = ParcelInput(north_angle_deg=0, boundary=[(0, 0), (40, 0), (40, 40), (0, 40)])
NOON = SimulationParameters(sun_azimuth_deg=180, sun_elevation_deg=45)


def plant(id: str, x: float, y: float, height=4.0, crown=4.0, species="betula-pendula") -> Plant:
    return Plant(
        id=id,
        species_id=species,
        name=id,
        position_m=(x, y),
        height_m=height,
        crown_diameter_m=crown,
        confidence=1,
    )


def run(*plants: Plant, parcel=PARCEL, sun=NOON):
    return simulate(parcel, Inventory(plants=list(plants)), sun).states


def alerts(state) -> list[tuple]:
    return [(a.code, a.severity, a.plant_ids, a.distance_m) for a in state.alerts]


def test_growth_formula() -> None:
    assert grow(10, 20, 0.1, 0) == 10
    assert grow(10, 20, 0.1, 1) == 11
    assert grow(10, 20, 0.1, 2) == 11.9
    assert grow(10, 20, 0.1, 1000) == 20
    # Une plante mesurée au-delà de la taille du catalogue ne rétrécit pas.
    assert grow(22, 20, 0.1, 10) == 22


@pytest.mark.parametrize("species", CATALOG, ids=lambda species: species.id)
def test_catalog_growth_is_bounded(species) -> None:
    assert 0 < species.growth_rate_per_year < 1
    assert species.default_height_m <= species.mature_height_m <= 80
    assert species.default_crown_diameter_m <= species.mature_crown_diameter_m <= 60


@pytest.mark.parametrize(
    ("north", "azimuth", "expected"),
    [
        (0, 180, (0, 10)),  # soleil au sud : ombre vers le nord, en haut
        (0, 90, (-10, 0)),  # soleil à l'est : ombre vers l'ouest
        (90, 180, (10, 0)),  # nord vers la droite de la photo
    ],
)
def test_shadow_direction_and_length(north, azimuth, expected) -> None:
    sun = SimulationParameters(sun_azimuth_deg=azimuth, sun_elevation_deg=45)
    assert shadow_offset(10, north, sun) == expected


def test_shadow_gets_longer_when_the_sun_is_low() -> None:
    low = SimulationParameters(sun_azimuth_deg=180, sun_elevation_deg=30)
    zenith = SimulationParameters(sun_azimuth_deg=180, sun_elevation_deg=90)
    assert shadow_offset(10, 0, low)[1] == pytest.approx(17.3205)
    assert shadow_offset(10, 0, zenith) == (0, 0)


def test_areas_are_in_square_meters() -> None:
    today = run(plant("a", 20, 20))[0].metrics

    assert today.parcel_area_m2 == 1600
    # Les disques sont approchés par des polygones, d'où la tolérance de 1 %.
    assert today.covered_area_m2 == pytest.approx(4 * pi, rel=0.01)
    # Ombre : disque de 4 m de diamètre étiré sur 4 m.
    assert today.shaded_area_m2 == pytest.approx(4 * pi + 16, rel=0.01)


def test_overlapping_areas_count_once_and_only_inside_the_parcel() -> None:
    alone = run(plant("a", 20, 20))[0].metrics
    twice = run(plant("a", 20, 20), plant("b", 20, 20))[0].metrics
    on_edge = run(plant("a", 0, 20))[0].metrics

    assert twice.covered_area_m2 == alone.covered_area_m2
    assert on_edge.covered_area_m2 == pytest.approx(alone.covered_area_m2 / 2, abs=0.02)


def test_known_overlap() -> None:
    state = run(plant("a", 10, 20), plant("b", 13, 20), plant("c", 30, 20))[0]

    assert alerts(state) == [("CROWN_OVERLAP", "warning", ["a", "b"], 1)]
    assert state.metrics.conflict_count == 1


def test_close_crowns_end_up_overlapping() -> None:
    states = run(plant("a", 10, 20), plant("b", 14.3, 20))

    assert alerts(states[0]) == [("CROWNS_TOO_CLOSE", "info", ["a", "b"], 0.3)]
    assert states[0].metrics.conflict_count == 0
    assert [s.alerts[0].code for s in states[2:]] == ["CROWN_OVERLAP"] * 2


def test_touching_crowns_do_not_overlap() -> None:
    assert run(plant("a", 10, 20), plant("b", 14, 20))[0].metrics.conflict_count == 0


def test_groundcover_under_a_tree_is_only_informative() -> None:
    tree, rushes = plant("a", 10, 20), plant("b", 10, 20, species="juncus-effusus")
    beside = plant("b", 14.2, 20, species="juncus-effusus")

    assert alerts(run(tree, rushes)[0]) == [("CROWN_OVERLAP", "info", ["a", "b"], 4)]
    assert alerts(run(tree, beside)[0]) == []


def test_crown_leaving_the_parcel() -> None:
    state = run(plant("a", 1, 20), plant("outside", -5, 5, crown=12))[0]

    assert alerts(state) == [("OUT_OF_PARCEL", "info", ["a"], 1)]


def test_reference_result_of_this_engine_version() -> None:
    """Si ce test change, incrémenter `ENGINE_VERSION`."""
    result = simulate(PARCEL, Inventory(plants=[plant("a", 20, 20)]), NOON)

    assert result.engine_version == ENGINE_VERSION == "0.1.0"
    assert [
        (s.horizon_years, s.plants[0].height_m, s.plants[0].crown_diameter_m) for s in result.states
    ] == [(0, 4, 4), (1, 4.8, 4.2), (5, 7.6195, 4.9049), (10, 10.4202, 5.6051)]
    assert simulate(PARCEL, Inventory(plants=[plant("a", 20, 20)]), NOON) == result


@pytest.mark.parametrize("sun", [{"sun_elevation_deg": 5}, {"sun_azimuth_deg": 360}])
def test_invalid_sun_is_rejected(sun: dict) -> None:
    with pytest.raises(ValidationError):
        SimulationParameters(**sun)


# API


@pytest.fixture
def planted_project_id(client: TestClient, plan_project_id: str) -> str:
    save(client, plan_project_id, [plant("a", 2, 2), plant("b", 4, 2)])
    return plan_project_id


def save(client: TestClient, project_id: str, plants: list[Plant]) -> dict:
    body = Inventory(plants=plants).model_dump(mode="json")
    response = client.put(f"/api/projects/{project_id}/inventory", json=body)
    assert response.status_code == 200
    return response.json()


def post(client: TestClient, project_id: str, parameters: dict | None = None):
    return client.post(
        f"/api/projects/{project_id}/simulations", json={"parameters": parameters or {}}
    )


def latest(client: TestClient, project_id: str) -> dict:
    return client.get(f"/api/projects/{project_id}/simulations/latest").json()


def test_simulation_is_stored_with_its_origin(
    client: TestClient, planted_project_id: str, tmp_path: Path
) -> None:
    project = client.get(f"/api/projects/{planted_project_id}").json()
    assert latest(client, planted_project_id) is None

    response = post(client, planted_project_id, {"sun_azimuth_deg": 90})
    simulation = response.json()

    assert response.status_code == 201
    assert simulation["schema_version"] == "1.0"
    assert simulation["engine_version"] == ENGINE_VERSION
    assert simulation["input_revision"] == project["revision"]
    assert simulation["parameters"] == {"sun_azimuth_deg": 90, "sun_elevation_deg": 43}
    assert [state["horizon_years"] for state in simulation["states"]] == [0, 1, 5, 10]
    assert latest(TestClient(create_app(tmp_path)), planted_project_id) == simulation
    # Simuler ne modifie pas le projet.
    assert client.get(f"/api/projects/{planted_project_id}").json() == project


def test_same_inputs_give_the_same_states(client: TestClient, planted_project_id: str) -> None:
    first, second = (post(client, planted_project_id).json() for _ in range(2))

    assert first["simulation_id"] != second["simulation_id"]
    assert first["states"] == second["states"]


def test_simulation_keeps_its_inputs_when_the_garden_changes(
    client: TestClient, planted_project_id: str
) -> None:
    simulation = post(client, planted_project_id).json()
    project = save(client, planted_project_id, [plant("a", 5, 5)])

    assert latest(client, planted_project_id) == simulation
    assert len(simulation["inventory"]["plants"]) == 2
    assert simulation["parcel"]["boundary"] == PLAN["parcel"]["boundary"]
    assert simulation["input_revision"] < project["revision"]


def test_simulation_requires_plants(client: TestClient, plan_project_id: str) -> None:
    assert post(client, plan_project_id).status_code == 409
    assert post(client, "unknown").status_code == 404


def test_database_from_before_simulations_still_opens(
    client: TestClient, planted_project_id: str, tmp_path: Path
) -> None:
    with sqlite3.connect(tmp_path / "garden.sqlite3") as db:
        db.execute("DROP TABLE simulations")
    db.close()

    reopened = TestClient(create_app(tmp_path))

    assert latest(reopened, planted_project_id) is None
    assert post(reopened, planted_project_id).status_code == 201
