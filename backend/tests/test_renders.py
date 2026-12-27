import hashlib
import json
import struct
from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.assets import ASSETS, asset_key, revolve
from app.catalog import CATALOG
from app.main import create_app
from app.models import Parcel, RenderPlant, RenderSpec, SimulationParameters
from app.plants import DETAILED
from app.scene import UnknownAssetError, build_scene
from tests.test_scenarios import BIRCH, SCENARIO, save_plants

SPEC = RenderSpec(
    source_simulation_id="sim-1",
    scenario_id=None,
    scenario_name=None,
    engine_version="0.1.0",
    input_revision=3,
    horizon_years=5,
    sun=SimulationParameters(),
    parcel=Parcel(
        parcel_id="parcel-1",
        north_angle_deg=0,
        boundary=[(0, 0), (10, 0), (10, 8), (0, 8)],
        zones=[
            {"id": "lawn", "type": "lawn", "polygon": [(0, 0), (6, 0), (6, 4), (0, 4)]},
            {"id": "pond", "type": "pond", "polygon": [(1, 1), (3, 1), (3, 3), (1, 3)]},
        ],
        watercourses=[{"id": "stream", "path": [(0, 6), (10, 6)], "width_m": 1}],
    ),
    plants=[
        RenderPlant(
            plant_id="plant-1",
            name="Chêne",
            asset_key="tree-proxy-01",
            position_m=(7, 2),
            height_m=12,
            crown_diameter_m=6,
        )
    ],
)


def read_glb(content: bytes) -> tuple[dict, bytes]:
    magic, version, length = struct.unpack_from("<4sII", content)
    assert (magic, version, length) == (b"glTF", 2, len(content))
    json_length, json_type = struct.unpack_from("<I4s", content, 12)
    assert (json_type, json_length % 4) == (b"JSON", 0)
    document = json.loads(content[20 : 20 + json_length])
    binary_length, binary_type = struct.unpack_from("<I4s", content, 20 + json_length)
    binary = content[28 + json_length :]
    assert binary_type == b"BIN\0"
    assert binary_length == len(binary) == document["buffers"][0]["byteLength"]
    return document, binary


def triangles(document: dict, binary: bytes, mesh: int) -> list[list[tuple]]:
    """Triangles d'un maillage, relus depuis le fichier."""
    result = []
    for primitive in document["meshes"][mesh]["primitives"]:

        def values(accessor: int, code: str, size: int) -> list[tuple]:
            entry = document["accessors"][accessor]
            offset = document["bufferViews"][entry["bufferView"]]["byteOffset"]
            flat = struct.unpack_from(f"<{entry['count'] * size}{code}", binary, offset)
            return [flat[i : i + size] for i in range(0, len(flat), size)]

        points = values(primitive["attributes"]["POSITION"], "f", 3)
        short = document["accessors"][primitive["indices"]]["componentType"] == 5123
        indices = [index for (index,) in values(primitive["indices"], "H" if short else "I", 1)]
        result += [[points[i] for i in indices[n : n + 3]] for n in range(0, len(indices), 3)]
    return result


def upward_area(faces: list[list[tuple]]) -> float:
    """Aire au sol, négative si les faces regardent vers le bas."""
    return sum(
        ((c[0] - a[0]) * (b[2] - a[2]) - (b[0] - a[0]) * (c[2] - a[2])) / 2 for a, b, c in faces
    )


# Génération


def test_scene_places_plants_in_the_gltf_frame() -> None:
    document, _ = read_glb(build_scene(SPEC))
    [plant] = [n for n in document["nodes"] if "plant_id" in n["extras"]]

    assert plant["name"] == "Chêne"
    assert plant["extras"] == {"plant_id": "plant-1"}
    # y de la parcelle devient -z ; les modèles font 1 m, l'échelle donne la taille réelle.
    assert plant["translation"] == [7, 0, -2]
    assert plant["scale"] == [6, 12, 6]
    assert document["meshes"][plant["mesh"]]["name"] == "tree-proxy-01"


def test_ground_surfaces_do_not_overlap() -> None:
    document, binary = read_glb(build_scene(SPEC))
    areas = {
        node["name"]: upward_area(triangles(document, binary, node["mesh"]))
        for node in document["nodes"]
        if "kind" in node["extras"]
    }

    assert areas["pond"] == pytest.approx(4)
    assert areas["lawn"] == pytest.approx(24 - 4)  # la mare est découpée dans la pelouse
    assert areas["ground"] == pytest.approx(80 - 24 - 10)
    assert areas["stream"] >= 10  # les extrémités arrondies dépassent de la parcelle


def test_same_spec_gives_the_same_file() -> None:
    assert build_scene(SPEC) == build_scene(SPEC.model_copy(deep=True))


@pytest.mark.parametrize("key", ASSETS)
def test_proxies_fill_a_unit_volume(key: str) -> None:
    vertices, volume = [], 0
    for part in ASSETS[key]:
        points, indices = revolve(part.profile)
        vertices += points
        for n in range(0, len(indices), 3):
            a, b, c = (points[i] for i in indices[n : n + 3])
            volume += (
                a[0] * (b[1] * c[2] - b[2] * c[1])
                + a[1] * (b[2] * c[0] - b[0] * c[2])
                + a[2] * (b[0] * c[1] - b[1] * c[0])
            ) / 6
    xs, ys, _ = zip(*vertices, strict=True)

    assert (min(ys), max(ys)) == (0, pytest.approx(1))
    assert (min(xs), max(xs)) == (pytest.approx(-0.5), pytest.approx(0.5))
    assert volume > 0  # faces tournées vers l'extérieur


def test_every_species_has_a_model() -> None:
    assert {asset_key(species.id) for species in CATALOG} == ASSETS.keys() | DETAILED.keys()


def test_unknown_model_is_reported() -> None:
    plant = SPEC.plants[0].model_copy(update={"asset_key": "palm"})
    with pytest.raises(UnknownAssetError, match="palm"):
        build_scene(SPEC.model_copy(update={"plants": (plant,)}))


@pytest.mark.parametrize(
    "change", [{"output_format": "obj"}, {"coordinate_system": "pixels"}, {"plants": [{}]}]
)
def test_invalid_spec_is_rejected(change: dict) -> None:
    with pytest.raises(ValidationError):
        RenderSpec.model_validate(SPEC.model_dump() | change)


def test_spec_cannot_be_modified() -> None:
    with pytest.raises(ValidationError):
        SPEC.horizon_years = 10


# API et worker. Sans `with`, TestClient ne démarre pas le fil : le test avance lui-même la file.


@pytest.fixture
def garden(client: TestClient, plan_project_id: str) -> str:
    save_plants(client, plan_project_id, [BIRCH])
    return f"/api/projects/{plan_project_id}"


@pytest.fixture
def simulation(client: TestClient, garden: str) -> dict:
    return client.post(f"{garden}/simulations", json={}).json()


def submit(client: TestClient, garden: str, simulation: dict, horizon: int = 5):
    body = {"source_simulation_id": simulation["simulation_id"], "horizon_years": horizon}
    return client.post(f"{garden}/renders", json=body)


def run_worker(client: TestClient) -> None:
    client.app.state.worker.run_pending()


def test_render_goes_from_queued_to_completed(
    client: TestClient, garden: str, simulation: dict, tmp_path: Path
) -> None:
    response = submit(client, garden, simulation)
    queued = response.json()
    url = f"{garden}/renders/{queued['render_id']}"
    assert response.status_code == 202
    assert (queued["status"], queued["manifest"]) == ("queued", None)
    assert client.get(f"{url}/scene").status_code == 404

    run_worker(client)
    render = client.get(url).json()
    scene = client.get(f"{url}/scene")

    assert render["status"] == "completed"
    assert render["created_at"] <= render["started_at"] <= render["finished_at"]
    assert render["spec"] == queued["spec"]
    manifest = render["manifest"]
    assert manifest["render_id"] == render["render_id"]
    assert manifest["source_simulation_id"] == simulation["simulation_id"]
    assert (manifest["generator_version"], manifest["asset_catalog_version"]) == ("0.4.0", "0.3.0")
    [artifact] = manifest["artifacts"]
    assert artifact["sha256"] == hashlib.sha256(scene.content).hexdigest()
    assert artifact["size_bytes"] == len(scene.content)
    assert scene.headers["content-type"] == "model/gltf-binary"
    read_glb(scene.content)
    on_disk = tmp_path / "renders" / render["render_id"] / "manifest.json"
    assert json.loads(on_disk.read_text(encoding="utf-8")) == manifest
    assert client.get(f"{garden}/renders").json() == [render]


def test_claimed_render_is_running(client: TestClient, garden: str, simulation: dict) -> None:
    render_id = submit(client, garden, simulation).json()["render_id"]
    store = client.app.state.worker._store

    assert store.claim_render().status == "running"
    assert client.get(f"{garden}/renders/{render_id}").json()["status"] == "running"
    assert store.claim_render() is None

    # Après un arrêt brutal, le démarrage suivant reprend le rendu.
    store.requeue_interrupted_renders()
    run_worker(client)
    assert client.get(f"{garden}/renders/{render_id}").json()["status"] == "completed"


def test_render_matches_the_requested_horizon(
    client: TestClient, garden: str, simulation: dict
) -> None:
    spec = submit(client, garden, simulation, horizon=10).json()["spec"]
    grown = simulation["states"][3]["plants"][0]

    assert spec["horizon_years"] == simulation["states"][3]["horizon_years"] == 10
    assert spec["plants"][0]["height_m"] == grown["height_m"]
    assert spec["plants"][0]["crown_diameter_m"] == grown["crown_diameter_m"]
    assert (spec["scenario_id"], spec["input_revision"]) == (None, simulation["input_revision"])
    assert submit(client, garden, simulation, horizon=7).status_code == 409


def test_render_matches_the_requested_variant(client: TestClient, garden: str) -> None:
    scenario = client.post(f"{garden}/scenarios", json=SCENARIO).json()

    variant = submit(client, garden, scenario["variant"]).json()["spec"]
    reference = submit(client, garden, scenario["reference"]).json()["spec"]

    assert variant["scenario_id"] == scenario["scenario_id"]
    assert variant["scenario_name"] == SCENARIO["name"]
    assert [p["plant_id"] for p in variant["plants"]] == ["plant-1", "candidate-1"]
    assert [p["plant_id"] for p in reference["plants"]] == ["plant-1"]
    assert reference["scenario_id"] is None


def test_worker_ignores_later_changes(client: TestClient, garden: str, simulation: dict) -> None:
    queued = submit(client, garden, simulation).json()
    save_plants(client, garden.removeprefix("/api/projects/"), [])

    run_worker(client)
    scene = client.get(f"{garden}/renders/{queued['render_id']}/scene").content

    document, _ = read_glb(scene)
    assert [n["name"] for n in document["nodes"] if "plant_id" in n["extras"]] == ["Bouleau"]


@pytest.mark.parametrize(
    ("cause", "code"),
    [
        (UnknownAssetError("Modèle absent"), "UNKNOWN_ASSET"),
        (OSError("disque plein"), "STORAGE_FAILED"),
        (ZeroDivisionError("oups"), "GENERATION_FAILED"),
    ],
)
def test_failure_is_visible_and_can_be_retried(
    client: TestClient, garden: str, simulation: dict, monkeypatch, cause: Exception, code: str
) -> None:
    def fail(_: RenderSpec) -> bytes:
        raise cause

    url = f"{garden}/renders/{submit(client, garden, simulation).json()['render_id']}"
    with monkeypatch.context() as patch:
        patch.setattr("app.worker.build_scene", fail)
        run_worker(client)

    failed = client.get(url).json()
    assert failed["status"] == failed["manifest"]["status"] == "failed"
    assert failed["manifest"]["error"]["code"] == code
    assert str(cause) in failed["manifest"]["error"]["message"]
    assert failed["manifest"]["artifacts"] == []

    retried = client.post(f"{url}/retry").json()
    run_worker(client)
    assert retried["render_id"] != failed["render_id"]
    assert retried["spec"] == failed["spec"]
    after = client.get(f"{garden}/renders").json()
    assert [render["status"] for render in after] == ["failed", "completed"]
    assert client.post(f"{garden}/renders/{retried['render_id']}/retry").status_code == 409


def test_unknown_references_are_rejected(client: TestClient, garden: str, simulation: dict) -> None:
    other = client.post("/api/projects", json={"name": "Autre"}).json()["id"]
    render_id = submit(client, garden, simulation).json()["render_id"]

    assert submit(client, garden, {"simulation_id": "unknown"}).status_code == 404
    assert submit(client, f"/api/projects/{other}", simulation).status_code == 404
    assert client.get(f"/api/projects/{other}/renders/{render_id}").status_code == 404
    assert client.get(f"{garden}/renders/unknown").status_code == 404


def test_background_worker_processes_the_queue(
    client: TestClient, garden: str, simulation: dict, tmp_path: Path
) -> None:
    before_start = submit(client, garden, simulation).json()["render_id"]
    with TestClient(create_app(tmp_path)) as running:
        after_start = submit(running, garden, simulation).json()["render_id"]
        deadline = monotonic() + 5
        statuses = {}
        while set(statuses.values()) != {"completed"} and monotonic() < deadline:
            sleep(0.01)
            renders = running.get(f"{garden}/renders").json()
            statuses = {render["render_id"]: render["status"] for render in renders}

    assert statuses == {before_start: "completed", after_start: "completed"}
