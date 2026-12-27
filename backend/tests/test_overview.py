from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.helpers import PLAN
from tests.test_renders import run_worker, submit
from tests.test_scenarios import BIRCH, SCENARIO, save_plants


@pytest.fixture
def garden(client: TestClient, plan_project_id: str) -> str:
    save_plants(client, plan_project_id, [BIRCH])
    return f"/api/projects/{plan_project_id}"


@pytest.fixture
def journey(client: TestClient, garden: str) -> str:
    """Parcours complet : simulation, scénario, et un rendu de chacun."""
    sun = {"sun_azimuth_deg": 180, "sun_elevation_deg": 20}
    simulation = client.post(f"{garden}/simulations", json={"parameters": sun}).json()
    scenario = client.post(f"{garden}/scenarios", json=SCENARIO).json()
    submit(client, garden, simulation, 5)
    submit(client, garden, scenario["variant"], 10)
    run_worker(client)
    return garden


def overview(client: TestClient, garden: str) -> dict:
    return client.get(f"{garden}/overview").json()


def read_all(client: TestClient, garden: str) -> dict:
    paths = ("", "/photo", "/simulations/latest", "/scenarios", "/renders", "/overview")
    content = {path: client.get(f"{garden}{path}").content for path in paths}
    for render in client.get(f"{garden}/renders").json():
        scene = client.get(f"{garden}/renders/{render['render_id']}/scene")
        assert scene.status_code == 200
        content[render["render_id"]] = scene.content
    return content


def test_new_project_has_an_empty_overview(client: TestClient, project_id: str) -> None:
    result = overview(client, f"/api/projects/{project_id}")

    assert result["simulations"] == result["scenarios"] == result["renders"] == []
    assert result["versions"].keys() == {"api", "engine", "generator", "asset_catalog"}
    assert client.get("/api/projects/unknown/overview").status_code == 404


def test_list_tells_whether_a_plan_exists(client: TestClient, photo_project_id: str) -> None:
    assert client.get("/api/projects").json()[0]["has_plan"] is False
    client.put(f"/api/projects/{photo_project_id}/plan", json=PLAN)
    assert client.get("/api/projects").json()[0]["has_plan"] is True


def test_everything_survives_a_restart(client: TestClient, journey: str, tmp_path: Path) -> None:
    before = read_all(client, journey)

    with TestClient(create_app(tmp_path)) as reopened:
        assert read_all(reopened, journey) == before


def test_renders_are_linked_to_their_source(client: TestClient, journey: str) -> None:
    result = overview(client, journey)
    [scenario], [simulation] = result["scenarios"], result["simulations"]
    of_scenario, of_garden = result["renders"]

    assert of_garden["source_simulation_id"] == simulation["simulation_id"]
    assert of_scenario["source_simulation_id"] == scenario["variant"]["simulation_id"]
    assert (of_scenario["scenario_name"], of_scenario["horizon_years"]) == (SCENARIO["name"], 10)
    for render in result["renders"]:
        assert (render["status"], render["source"], render["scene"]) == (
            "completed",
            "current",
            "ok",
        )
        assert render["changes"] == []


def test_source_is_kept_when_a_scenario_is_rerun(client: TestClient, journey: str) -> None:
    [scenario] = client.get(f"{journey}/scenarios").json()
    client.put(f"{journey}/scenarios/{scenario['scenario_id']}", json=SCENARIO | {"name": "Bis"})

    render = overview(client, journey)["renders"][0]
    assert (render["source"], render["changes"]) == ("superseded", [])
    # L'ancien résultat existe toujours vraiment : il peut encore être rendu.
    again = submit(client, journey, scenario["variant"], 10)
    assert again.status_code == 202
    assert again.json()["spec"] == client.get(f"{journey}/renders").json()[1]["spec"]


def test_lost_source_is_reported(client: TestClient, journey: str) -> None:
    with client.app.state.worker._store._transaction() as db:
        db.execute("DELETE FROM simulations")

    assert [each["source"] for each in overview(client, journey)["renders"]] == [
        "current",
        "missing",
    ]


def test_changes_are_reported(client: TestClient, journey: str, monkeypatch) -> None:
    save_plants(client, journey.removeprefix("/api/projects/"), [BIRCH | {"height_m": 6}])
    monkeypatch.setattr("app.overview.ENGINE_VERSION", "9")
    monkeypatch.setattr("app.overview.GENERATOR_VERSION", "9")
    monkeypatch.setattr("app.overview.ASSET_CATALOG_VERSION", "9")

    result = overview(client, journey)

    assert result["simulations"][0]["changes"] == ["GARDEN", "ENGINE"]
    assert result["scenarios"][0]["variant"]["changes"] == ["GARDEN", "ENGINE"]
    assert result["renders"][0]["changes"] == ["GARDEN", "ENGINE", "GENERATOR", "ASSETS"]


def test_scene_files_are_checked(client: TestClient, journey: str, tmp_path: Path) -> None:
    altered, missing = overview(client, journey)["renders"]
    (tmp_path / "renders" / altered["render_id"] / "scene.glb").write_bytes(b"glTF")
    (tmp_path / "renders" / missing["render_id"] / "scene.glb").unlink()

    assert [each["scene"] for each in overview(client, journey)["renders"]] == [
        "altered",
        "missing",
    ]


def test_replay_gives_the_same_results(client: TestClient, journey: str) -> None:
    def results() -> tuple:
        simulation = client.get(f"{journey}/simulations/latest").json()
        [scenario] = client.get(f"{journey}/scenarios").json()
        renders = client.get(f"{journey}/renders").json()[-2:]
        return (
            simulation["parameters"],
            simulation["states"],
            scenario["variant"]["states"],
            [each["manifest"]["artifacts"] for each in renders],
        )

    before, project = results(), client.get(journey).json()
    response = client.post(f"{journey}/replay")
    run_worker(client)

    assert response.status_code == 202
    assert [each["status"] for each in response.json()["renders"][:2]] == ["queued"] * 2
    assert results() == before  # empreinte SHA-256 des scènes comprise
    assert client.get(journey).json() == project
    after = overview(client, journey)
    assert (len(after["simulations"]), len(after["scenarios"])) == (2, 1)
    assert [each["source"] for each in after["renders"]] == ["current"] * 2 + ["superseded"] * 2

    # Une demande par futur et par horizon, même si l'historique en contient plusieurs.
    assert len(client.post(f"{journey}/replay").json()["renders"]) == 6


def test_replay_uses_the_current_garden(client: TestClient, journey: str) -> None:
    save_plants(client, journey.removeprefix("/api/projects/"), [BIRCH | {"height_m": 6}])
    client.post(f"{journey}/replay")
    run_worker(client)

    result = overview(client, journey)
    assert result["simulations"][0]["changes"] == result["scenarios"][0]["variant"]["changes"] == []
    assert [each["changes"] for each in result["renders"]] == [[], [], ["GARDEN"], ["GARDEN"]]


def test_replay_is_all_or_nothing(client: TestClient, journey: str) -> None:
    # La candidate rejoint l'inventaire : le scénario ne peut plus être calculé.
    plants = [BIRCH, SCENARIO["candidate"]]
    save_plants(client, journey.removeprefix("/api/projects/"), plants)
    before = overview(client, journey)

    assert client.post(f"{journey}/replay").status_code == 409
    assert overview(client, journey) == before


def test_replay_needs_a_result(client: TestClient, garden: str) -> None:
    response = client.post(f"{garden}/replay")
    assert response.status_code == 409
    assert "simulation" in response.json()["detail"]
