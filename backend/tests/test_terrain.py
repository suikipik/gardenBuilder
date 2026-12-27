"""Import du relief. Tous les lieux et toutes les altitudes sont fictifs."""

import json
from copy import deepcopy
from math import cos, radians, sin

import pytest
from fastapi.testclient import TestClient

from app.models import ControlPoint, Terrain
from app.terrain import TerrainError, build_terrain, fit_points, read_asc, to_lambert93
from tests.helpers import PLAN, asc_file
from tests.test_scenarios import BIRCH, save_plants

CENTER = 46.5, 3
BOUNDARY = [(0, 0), (8, 0), (8, 6), (0, 6)]
# Mètres par degré autour du centre, mesurés dans la projection.
EAST = (to_lambert93(46.5, 3.001)[0] - 700_000) * 1000
NORTH = (to_lambert93(46.501, 3)[1] - 6_600_000) * 1000


def gps(east_m: float, north_m: float, position_m: tuple[float, float]) -> ControlPoint:
    """Repère placé à une distance du centre fictif, et sa position sur le plan."""
    return ControlPoint(
        latitude_deg=CENTER[0] + north_m / NORTH,
        longitude_deg=CENTER[1] + east_m / EAST,
        position_m=position_m,
    )


ALIGNED = [gps(*corner, corner) for corner in BOUNDARY]


def slope(x: float, y: float) -> float:
    """Le sol monte de 20 cm par mètre vers l'est et de 10 cm vers le nord."""
    return 150 + 0.2 * (x - 700_000) + 0.1 * (y - 6_600_000)


SLOPE = asc_file(slope)


@pytest.mark.parametrize(
    ("latitude", "longitude", "expected"),
    [
        (46.5, 3, (700_000, 6_600_000)),
        (48.85, 2.35, (652_301.565, 6_861_302.726)),
        (43.3, -1.5, (334_836.342, 6_254_945.127)),
        (42.0, 9.0, (1_197_656.702, 6_118_854.942)),
    ],
)
def test_lambert93_reference_points(latitude: float, longitude: float, expected) -> None:
    assert to_lambert93(latitude, longitude) == pytest.approx(expected, abs=0.002)


def node(terrain: Terrain, x: float, y: float) -> float:
    """Hauteur au nœud le plus proche."""
    column = round((x - terrain.origin_m[0]) / terrain.spacing_m)
    row = round((y - terrain.origin_m[1]) / terrain.spacing_m)
    return terrain.heights_m[row][column]


@pytest.mark.parametrize("corner", ["corner", "center"])
def test_import_keeps_a_slope(corner: str) -> None:
    terrain = build_terrain([asc_file(slope, corner=corner)], ALIGNED, BOUNDARY, "Test")

    assert terrain.origin_m == (-20, -20)
    assert (len(terrain.heights_m[0]), len(terrain.heights_m)) == (25, 24)
    assert min(min(row) for row in terrain.heights_m) == 0
    assert node(terrain, 10, 0) - node(terrain, 0, 0) == pytest.approx(2, abs=0.02)
    assert node(terrain, 0, 10) - node(terrain, 0, 0) == pytest.approx(1, abs=0.02)
    assert terrain.fit_error_m < 0.05


def test_import_turns_with_the_plan() -> None:
    # Le haut du plan regarde vers l'est.
    turned = [gps(y, -x, (x, y)) for x, y in BOUNDARY]
    terrain = build_terrain([SLOPE], turned, BOUNDARY, "Test")

    assert node(terrain, 0, 10) - node(terrain, 0, 0) == pytest.approx(2, abs=0.02)
    assert node(terrain, 10, 0) - node(terrain, 0, 0) == pytest.approx(-1, abs=0.02)


def test_fit_reports_the_remaining_error() -> None:
    angle = radians(25)
    points = [
        gps(x * cos(angle) - y * sin(angle), x * sin(angle) + y * cos(angle), (x, y))
        for x, y in BOUNDARY
    ]
    fit = fit_points(points)
    assert (fit.angle, fit.error_m) == (pytest.approx(angle, abs=1e-3), pytest.approx(0, abs=0.01))

    # Un plan trop petit de 2 m sur 10 : l'échelle est conservée, l'écart se partage.
    stretched = fit_points([gps(0, 0, (0, 0)), gps(10, 0, (8, 0))])
    assert stretched.error_m == pytest.approx(1, abs=0.01)


def test_rounded_altitudes_do_not_make_steps() -> None:
    steps = asc_file(lambda x, y: round(150 + 0.02 * (x - 700_000), 1))
    terrain = build_terrain([steps], ALIGNED, BOUNDARY, "Test")
    [row] = {tuple(row) for row in terrain.heights_m}
    rises = [b - a for a, b in zip(row, row[1:], strict=False)]

    # 4 cm tous les 2 m, au lieu de paliers de 10 cm.
    assert max(rises) < 0.07


def test_neighbouring_tiles_are_joined() -> None:
    west = asc_file(slope, west=699_904, size=100)
    east = asc_file(slope, west=700_004, size=100)
    joined = build_terrain([east, west], ALIGNED, BOUNDARY, "Test")

    assert joined.heights_m == build_terrain([SLOPE], ALIGNED, BOUNDARY, "Test").heights_m
    with pytest.raises(TerrainError, match="ne couvre pas"):
        build_terrain([west], ALIGNED, BOUNDARY, "Test")
    with pytest.raises(TerrainError, match="même grille"):
        build_terrain([west, asc_file(slope, cell_m=2)], ALIGNED, BOUNDARY, "Test")


def test_missing_altitudes_are_not_invented() -> None:
    hole = asc_file(lambda x, y: -99999 if abs(x - 700_004) < 2 else slope(x, y))
    with pytest.raises(TerrainError, match="ne couvre pas"):
        build_terrain([hole], ALIGNED, BOUNDARY, "Test")


@pytest.mark.parametrize(
    "content",
    [b"", b"bonjour", b"\xff\xd8photo", SLOPE[:-40], SLOPE.replace(b"ncols 100", b"ncols x")],
)
def test_unreadable_file_is_rejected(content: bytes) -> None:
    with pytest.raises(TerrainError, match="illisible"):
        read_asc(content)


@pytest.mark.parametrize("points", [ALIGNED[:1], [ALIGNED[0]] * 2])
def test_two_distinct_points_are_needed(points: list[ControlPoint]) -> None:
    with pytest.raises(TerrainError):
        fit_points(points)


def test_a_large_parcel_keeps_a_light_grid() -> None:
    boundary = [(0, 0), (600, 0), (600, 500), (0, 500)]
    points = [gps(*corner, corner) for corner in boundary]
    tile = asc_file(slope, west=699_000, south=6_599_000, cell_m=25)
    terrain = build_terrain([tile], points, boundary, "Test")

    assert terrain.spacing_m > 2
    assert len(terrain.heights_m) * len(terrain.heights_m[0]) <= 40_000


# API


def import_terrain(client: TestClient, project_id: str, content: bytes = SLOPE, points=ALIGNED):
    return client.put(
        f"/api/projects/{project_id}/terrain",
        files=[("files", ("dalle.asc", content))],
        data={
            "control_points": json.dumps([point.model_dump() for point in points]),
            "source": "Relief fictif",
        },
    )


def test_terrain_is_saved_without_any_location(client: TestClient, plan_project_id: str) -> None:
    before = client.get(f"/api/projects/{plan_project_id}").json()
    response = import_terrain(client, plan_project_id)

    assert response.status_code == 200
    after = response.json()
    assert after["revision"] == before["revision"] + 1
    terrain = after["plan"]["parcel"]["terrain"]
    assert terrain["source"] == "Relief fictif"
    assert terrain.keys() == Terrain.model_fields.keys()
    # Ni altitude réelle, ni coordonnée, ni nom de fichier.
    assert max(max(row) for row in terrain["heights_m"]) < 20
    assert "dalle" not in response.text
    assert client.get(f"/api/projects/{plan_project_id}").json() == after


def test_saving_the_plan_keeps_the_terrain(client: TestClient, plan_project_id: str) -> None:
    terrain = import_terrain(client, plan_project_id).json()["plan"]["parcel"]["terrain"]
    url = f"/api/projects/{plan_project_id}"

    saved = client.put(f"{url}/plan", json=PLAN).json()
    assert saved["plan"]["parcel"]["terrain"] == terrain

    # Échelle doublée : le relief reste sur les mêmes pixels de la photo.
    plan = deepcopy(PLAN)
    plan["calibration"]["distance_m"] = 16
    moved = client.put(f"{url}/plan", json=plan).json()["plan"]["parcel"]["terrain"]
    assert (moved["origin_m"], moved["spacing_m"]) == ([-40, -40], 4)
    assert moved["heights_m"] == terrain["heights_m"]

    removed = client.delete(f"{url}/terrain").json()
    assert removed["plan"]["parcel"]["terrain"] is None


def test_terrain_changes_neither_plants_nor_metrics(
    client: TestClient, plan_project_id: str
) -> None:
    save_plants(client, plan_project_id, [BIRCH])
    url = f"/api/projects/{plan_project_id}/simulations"
    flat = client.post(url, json={}).json()
    import_terrain(client, plan_project_id)
    hilly = client.post(url, json={}).json()

    assert hilly["states"] == flat["states"]
    assert hilly["engine_version"] == flat["engine_version"]
    # L'ancien résultat reste sans relief, le nouveau en garde une copie.
    assert flat["parcel"]["terrain"] is None
    assert hilly["parcel"]["terrain"]["spacing_m"] == 2


def test_invalid_import_changes_nothing(
    client: TestClient, photo_project_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"/api/projects/{photo_project_id}"
    assert import_terrain(client, photo_project_id).status_code == 409
    saved = client.put(f"{url}/plan", json=PLAN).json()

    assert import_terrain(client, photo_project_id, b"texte").status_code == 422
    far = [gps(x + 5000, y, (x, y)) for x, y in BOUNDARY]
    assert "ne couvre pas" in import_terrain(client, photo_project_id, points=far).json()["detail"]
    abroad = client.put(
        f"{url}/terrain",
        files=[("files", ("a.asc", SLOPE))],
        data={"control_points": '[{"latitude_deg": 10, "longitude_deg": 3, "position_m": [0,0]}]'},
    )
    assert abroad.status_code == 422
    monkeypatch.setattr("app.terrain.MAX_TERRAIN_BYTES", 10)
    assert "30 Mo" in import_terrain(client, photo_project_id).json()["detail"]
    assert client.get(url).json() == saved
    assert client.delete("/api/projects/nope/terrain").status_code == 404
