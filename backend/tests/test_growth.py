"""Croissance animée : du moteur au fichier GLB."""

import struct

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.assets import asset_key
from app.catalog import CATALOG
from app.models import Inventory, PlantGrowth, RenderPlant, Simulation, SimulationParameters
from app.plants import DETAILED
from app.scene import SECONDS_PER_YEAR, build_scene
from app.simulation import simulate
from app.sprouting import today, yearly_progress
from tests.test_ground import slope, with_terrain
from tests.test_renders import SPEC, read_glb
from tests.test_scenarios import BIRCH, SCENARIO, save_plants

DETAILED_SPECIES = [s for s in CATALOG if asset_key(s.id) in DETAILED]


def simulate_one(species_id: str, height: float, crown: float):
    plant = BIRCH | {
        "species_id": species_id,
        "position_m": (15, 10),
        "height_m": height,
        "crown_diameter_m": crown,
    }
    return simulate(SPEC.parcel, Inventory(plants=[plant]), SimulationParameters())


def animated_spec(species_id: str, height: float, crown: float, **changes):
    result = simulate_one(species_id, height, crown)
    [growth], last = result.growth, result.states[-1].plants[0]
    plant = RenderPlant(
        plant_id=growth.plant_id,
        name="Plante",
        asset_key=asset_key(species_id),
        position_m=(15, 10),
        height_m=last.height_m,
        crown_diameter_m=last.crown_diameter_m,
    )
    values = {"horizon_years": 10, "plants": (plant,), "growth": (growth,)}
    return SPEC.model_copy(update=values | changes)


def read(document: dict, binary: bytes, accessor: int) -> np.ndarray:
    entry = document["accessors"][accessor]
    size = {"SCALAR": 1, "VEC3": 3}[entry["type"]]
    offset = document["bufferViews"][entry["bufferView"]]["byteOffset"]
    values = struct.unpack_from(f"<{entry['count'] * size}f", binary, offset)
    return np.array(values).reshape(-1, size)


def shapes_by_year(content: bytes) -> list[np.ndarray]:
    """Sommets de la seule plante à chaque clé, dans la scène, comme un viewer les affiche."""
    document, binary = read_glb(content)
    [index] = [i for i, n in enumerate(document["nodes"]) if "plant_id" in n["extras"]]
    node = document["nodes"][index]
    primitives = document["meshes"][node["mesh"]]["primitives"]
    base = np.concatenate([read(document, binary, p["attributes"]["POSITION"]) for p in primitives])
    [animation] = document["animations"]
    [channel] = animation["channels"]
    sampler = animation["samplers"][channel["sampler"]]
    assert channel["target"]["node"] == index
    assert read(document, binary, sampler["input"]).ravel().tolist() == [
        year * SECONDS_PER_YEAR for year in range(11)
    ]
    keys = read(document, binary, sampler["output"])
    if channel["target"]["path"] == "scale":
        return [base * key + node["translation"] for key in keys]
    moves = np.concatenate(
        [read(document, binary, p["targets"][0]["POSITION"]) for p in primitives]
    )
    assert document["meshes"][node["mesh"]]["weights"] == [0]
    return [base + moves * weight + node["translation"] for (weight,) in keys]


def size(points: np.ndarray) -> tuple[float, float]:
    low, high = points.min(axis=0), points.max(axis=0)
    return high[1], (high[0] - low[0] + high[2] - low[2]) / 2


# Moteur


@pytest.mark.parametrize("species", CATALOG, ids=lambda s: s.id)
def test_yearly_sizes_agree_with_the_horizons(species) -> None:
    result = simulate_one(species.id, species.default_height_m, species.default_crown_diameter_m)
    [growth] = result.growth
    assert len(growth.height_m) == len(growth.crown_diameter_m) == 11
    for state in result.states:
        [plant] = state.plants
        assert growth.height_m[state.horizon_years] == plant.height_m
        assert growth.crown_diameter_m[state.horizon_years] == plant.crown_diameter_m

    # Un seul avancement redonne les deux dimensions, chaque année.
    progress = yearly_progress(growth)
    for sizes in (growth.height_m, growth.crown_diameter_m):
        expected = [sizes[0] + (sizes[-1] - sizes[0]) * share for share in progress]
        assert expected == pytest.approx(sizes, abs=2e-3)


def test_a_mature_plant_does_not_move() -> None:
    still = PlantGrowth(plant_id="p", height_m=(5,) * 11, crown_diameter_m=(4,) * 11)
    assert yearly_progress(still) is None
    document, _ = read_glb(build_scene(animated_spec("betula-pendula", 30, 12)))
    assert "animations" not in document


# Formes


@pytest.mark.parametrize("species", DETAILED_SPECIES, ids=lambda s: s.id)
def test_detailed_plant_has_the_simulated_size_every_year(species) -> None:
    for height, crown in (
        (species.default_height_m, species.default_crown_diameter_m),
        (0.5, 0.4),
    ):
        spec = animated_spec(species.id, height, crown)
        [growth] = spec.growth
        shapes = shapes_by_year(build_scene(spec))
        assert len(shapes) == 11
        for year, points in enumerate(shapes):
            tall, wide = size(points)
            assert tall == pytest.approx(growth.height_m[year], rel=0.05)
            assert wide == pytest.approx(growth.crown_diameter_m[year], rel=0.05)
            assert points[:, 1].min() >= -0.15 * tall


@pytest.mark.parametrize("species_id", ["quercus-robur", "conifer-unknown", "shrub-unknown"])
def test_simple_shape_is_scaled_every_year(species_id: str) -> None:
    spec = animated_spec(species_id, 1, 0.5)
    [growth] = spec.growth
    for year, points in enumerate(shapes_by_year(build_scene(spec))):
        assert points[:, 1].max() == pytest.approx(growth.height_m[year], rel=1e-5)


def test_leaves_keep_their_size_while_branches_grow() -> None:
    key = asset_key("betula-pendula")
    meshes = DETAILED[key]("plant-1", 12, 6)
    wood, leaves = (np.array(points) for points in today(key, meshes, 8, 4))

    def spans(points: np.ndarray) -> np.ndarray:
        # Neuf sommets par rameau feuillé ; le premier et le septième en donnent la longueur.
        cards = points.reshape(-1, 9, 3)
        return np.linalg.norm(cards[:, 6] - cards[:, 0], axis=1)

    young, grown = spans(leaves), spans(np.array(meshes[1].positions))
    present = young > 0
    assert young[present] == pytest.approx(grown[present], rel=1e-6)
    # Les autres naissent peu à peu, depuis leur branche.
    assert 0.5 < present.mean() < 0.8
    assert wood[:, 1].max() < np.array(meshes[0].positions)[:, 1].max()


@pytest.mark.parametrize("species_id", ["betula-pendula", "rubus-fruticosus", "shrub-unknown"])
def test_growth_follows_the_slope(species_id: str) -> None:
    spec = animated_spec(species_id, 1.2, 4, parcel=with_terrain())
    [growth] = spec.growth
    document, _ = read_glb(build_scene(spec))
    [node] = [n for n in document["nodes"] if "plant_id" in n["extras"]]
    assert node["translation"][1] == pytest.approx(slope(15, 10), abs=1e-3)
    for year, points in enumerate(shapes_by_year(build_scene(spec))):
        if species_id == "betula-pendula":
            above = points[:, 1] - node["translation"][1]
        else:
            above = points[:, 1] - slope(points[:, 0], -points[:, 2])
        assert above.max() == pytest.approx(growth.height_m[year], rel=0.05)
        assert above.min() > -0.2


def test_animated_scene_is_deterministic_and_still_scene_has_no_animation() -> None:
    spec = animated_spec("cytisus-scoparius", 1, 1)
    assert build_scene(spec) == build_scene(spec.model_copy(deep=True))
    document, _ = read_glb(build_scene(spec.model_copy(update={"growth": None})))
    assert "animations" not in document
    assert all("targets" not in p for mesh in document["meshes"] for p in mesh["primitives"])


# API


@pytest.fixture
def garden(client: TestClient, plan_project_id: str) -> str:
    save_plants(client, plan_project_id, [BIRCH])
    return f"/api/projects/{plan_project_id}"


def submit(client: TestClient, garden: str, simulation: dict, horizon: int = 10, animated=True):
    body = {
        "source_simulation_id": simulation["simulation_id"],
        "horizon_years": horizon,
        "animated": animated,
    }
    return client.post(f"{garden}/renders", json=body)


def test_animated_render_copies_the_growth(client: TestClient, garden: str) -> None:
    scenario = client.post(f"{garden}/scenarios", json=SCENARIO).json()
    render = submit(client, garden, scenario["variant"]).json()
    assert render["spec"]["growth"] == scenario["variant"]["growth"]
    assert len(render["spec"]["growth"]) == 2

    client.app.state.worker.run_pending()
    scene = client.get(f"{garden}/renders/{render['render_id']}/scene").content
    [animation] = read_glb(scene)[0]["animations"]
    assert len(animation["channels"]) == 2

    simulation = client.post(f"{garden}/simulations", json={}).json()
    assert submit(client, garden, simulation, horizon=5).status_code == 409
    assert submit(client, garden, simulation, animated=False).json()["spec"]["growth"] is None


def test_old_simulation_stays_readable_but_cannot_be_animated(
    client: TestClient, garden: str
) -> None:
    store = client.app.state.worker._store
    recent = client.post(f"{garden}/simulations", json={}).json()
    old = {key: value for key, value in recent.items() if key != "growth"}
    old |= {"simulation_id": "old", "engine_version": "0.1.0"}
    with store._transaction() as db:
        store._insert_simulation(db, Simulation.model_validate(old))

    assert client.get(f"{garden}/simulations/latest").json()["growth"] is None
    refused = submit(client, garden, {"simulation_id": "old"})
    assert refused.status_code == 409
    assert "relancez-le" in refused.json()["detail"]
    assert submit(client, garden, {"simulation_id": "old"}, animated=False).status_code == 202


def test_replay_keeps_still_and_animated_renders_apart(client: TestClient, garden: str) -> None:
    simulation = client.post(f"{garden}/simulations", json={}).json()
    for animated in (True, False, True):
        submit(client, garden, simulation, animated=animated)
    overview = client.post(f"{garden}/replay").json()

    # Du plus récent au plus ancien : les deux rendus refaits, puis les trois demandes.
    assert [render["animated"] for render in overview["renders"]] == [
        False, True, True, False, True,
    ]  # fmt: skip
