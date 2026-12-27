"""Sol en relief : bords communs, eau creusée, plantes posées. Relief fictif."""

from collections import Counter
from datetime import date

import numpy as np
import pytest
from shapely.geometry import LineString, Polygon

from app.assets import asset_key
from app.ground import MAX_TRIANGLES, STEP_M, Ground
from app.models import Parcel, RenderPlant, Terrain
from app.scene import build_scene
from tests.test_renders import SPEC, read_glb, triangles, upward_area


def terrain(height, columns: int = 26, rows: int = 25, spacing: float = 2) -> Terrain:
    origin = (-20, -20)
    return Terrain(
        origin_m=origin,
        spacing_m=spacing,
        heights_m=[
            [height(origin[0] + i * spacing, origin[1] + j * spacing) for i in range(columns)]
            for j in range(rows)
        ],
        source="Relief fictif",
        imported_on=date(2026, 1, 1),
        fit_error_m=0,
    )


def slope(x: float, y: float) -> float:
    return 0.05 * (x + 20) + 0.2 * (y + 20)


def bumps(x: float, y: float) -> float:
    return 3 + np.sin(x / 3) + np.cos(y / 4)


def with_terrain(height=slope, **change) -> Parcel:
    return SPEC.parcel.model_copy(update={"terrain": terrain(height), **change})


def scene(parcel: Parcel, plants=SPEC.plants) -> tuple[dict, bytes]:
    return read_glb(build_scene(SPEC.model_copy(update={"parcel": parcel, "plants": plants})))


def surfaces(parcel: Parcel) -> dict[str, list[list[tuple]]]:
    document, binary = scene(parcel)
    return {
        node["extras"]["kind"]: triangles(document, binary, node["mesh"])
        for node in document["nodes"]
        if "kind" in node["extras"]
    }


def test_surfaces_cover_the_ground_once() -> None:
    areas = {kind: upward_area(faces) for kind, faces in surfaces(with_terrain()).items()}

    assert areas["pond"] == pytest.approx(4, abs=1e-3)
    assert areas["lawn"] == pytest.approx(24 - 4, abs=1e-3)
    assert areas["ground"] == pytest.approx(80 - 24 - 10, abs=1e-3)
    assert sum(areas.values()) == pytest.approx(50 * 48, abs=1e-2)


def test_neighbouring_surfaces_share_their_edges() -> None:
    faces = [face for part in surfaces(with_terrain(bumps)).values() for face in part]
    # Au dixième de millimètre près, chaque sommet au sol a une seule hauteur.
    heights: dict[tuple, set[float]] = {}
    for x, y, z in (point for face in faces for point in face):
        heights.setdefault((round(x, 3), round(z, 3)), set()).add(y)
    assert max(max(found) - min(found) for found in heights.values()) < 2e-3

    # Une arête sans voisine n'existe qu'au bord du relief, ou coupée en deux sur la même droite.
    edges = Counter()
    for face in faces:
        corners = [(round(x, 3), round(z, 3)) for x, _, z in face]
        for a, b in zip(corners, corners[1:] + corners[:1], strict=True):
            edges[a, b] += 1
            edges[b, a] -= 1
    # Bilan nul sur chaque axe à l'intérieur : aucun trou.
    length = sum(np.hypot(b[0] - a[0], b[1] - a[1]) for (a, b), count in edges.items() if count > 0)
    interior = [
        (a, b)
        for (a, b), count in edges.items()
        if count > 0 and not (abs(a[0] - 5) == 25 or abs(-a[1] - 4) == 24)
    ]
    assert length >= 2 * (50 + 48)
    assert all(_is_split(a, b, edges) for a, b in interior)


def _is_split(a: tuple, b: tuple, edges: Counter) -> bool:
    """L'arête d'en face passe par un point intermédiaire de la même droite."""
    ax, az = a
    bx, bz = b
    around = {p for (p, _), count in edges.items() if count}
    size = np.hypot(bx - ax, bz - az)
    return size < 0.01 or any(
        p not in (a, b)
        and abs((bx - ax) * (p[1] - az) - (bz - az) * (p[0] - ax)) <= 0.004 * size + 1e-6
        for p in around
        if np.hypot(p[0] - (ax + bx) / 2, p[1] - (az + bz) / 2) <= 1.5 * STEP_M
    )


def test_pond_is_flat_and_below_its_shore() -> None:
    faces = surfaces(with_terrain(bumps))["pond"]
    level = {round(y, 5) for face in faces for _, y, _ in face}
    natural = Ground(with_terrain(bumps, zones=[], watercourses=[]), terrain(bumps))
    shore = np.array(Polygon([(1, 1), (3, 1), (3, 3), (1, 3)]).segmentize(0.1).exterior.coords)

    assert len(level) == 1
    assert level.pop() == pytest.approx(natural.heights(shore).min() - 0.5, abs=0.03)


def pond(x: float, y: float, drop: float | None = None, size: float = 3) -> dict:
    corners = [(x, y), (x + size, y), (x + size, y + size), (x, y + size)]
    return {"id": f"pond-{x}-{y}", "type": "pond", "polygon": corners, "water_drop_m": drop}


def dug(zones: list[dict], streams: list[dict], height=slope) -> Ground:
    parcel = Parcel(
        parcel_id="p",
        north_angle_deg=0,
        boundary=SPEC.parcel.boundary,
        zones=zones,
        watercourses=streams,
        terrain=terrain(height),
    )
    return Ground(parcel, parcel.terrain)


def test_water_drop_and_banks() -> None:
    flat = dug([pond(0, 0, drop=1)], [], height=lambda x, y: 2)

    assert flat.height(1.5, 1.5) == 1
    # La berge remonte d'un mètre tous les deux mètres, puis le sol est intact.
    profile = flat.heights(np.array([[3 + d, 1.5] for d in np.arange(0, 6, 0.1)]))
    assert np.diff(profile).max() <= 0.05 + 1e-9
    assert (np.diff(profile) >= -1e-9).all()
    assert profile[-1] == 2


def along(ground: Ground, path: list[tuple]) -> np.ndarray:
    line = LineString(path)
    points = [line.interpolate(d).coords[0] for d in np.arange(0, line.length, 0.1)]
    return ground.heights(np.array(points))


def test_stream_never_climbs_downstream() -> None:
    path = [(-15, 4), (0, 6), (8, 2), (25, 5)]
    stream = {"id": "s", "path": path, "width_m": 1}
    for direction in (path, path[::-1]):
        levels = along(dug([], [stream | {"path": direction}], bumps), direction)
        assert np.diff(levels).max() <= 1e-9
        assert levels[0] > levels[-1]


def test_a_pond_on_a_stream_shares_its_level() -> None:
    path = [(25, 1.5), (-15, 1.5)]
    stream = {"id": "s", "path": path, "width_m": 1}
    ground = dug([pond(0, 0), pond(8, 0)], [stream], bumps)

    for x in (0, 8):
        inside = np.array([[x + a, b] for a in np.arange(0, 3.1, 0.25) for b in (0, 1.5, 3)])
        assert np.ptp(ground.heights(inside)) == 0
    assert np.diff(along(ground, path)).max() <= 1e-9
    assert ground.height(9, 1.5) >= ground.height(1, 1.5)


def test_water_outside_the_terrain_is_ignored() -> None:
    far = {"id": "s", "path": [(200, 0), (300, 0)], "width_m": 2}
    assert dug([pond(150, 0)], [far]).height(5, 5) == pytest.approx(slope(5, 5))
    kinds = surfaces(with_terrain(zones=[*SPEC.parcel.zones, _zone(pond(150, 0))]))
    assert upward_area(kinds["pond"]) == pytest.approx(4, abs=1e-3)


def _zone(data: dict):
    return type(SPEC.parcel.zones[0]).model_validate(data)


def plant(species_id: str, height: float, crown: float) -> RenderPlant:
    return RenderPlant(
        plant_id=species_id,
        name=species_id,
        asset_key=asset_key(species_id),
        position_m=(8, 1),
        height_m=height,
        crown_diameter_m=crown,
    )


@pytest.mark.parametrize(
    ("species_id", "height", "crown", "upright"),
    [
        ("quercus-robur", 12, 6, True),
        ("betula-pendula", 8, 4, True),
        ("shrub-unknown", 2, 8, False),
        ("rubus-fruticosus", 1.2, 8, False),
        ("juncus-effusus", 0.8, 6, False),
        ("cytisus-scoparius", 1.8, 6, False),
    ],
)
def test_plants_stand_on_the_slope(species_id, height, crown, upright) -> None:
    parcel = with_terrain(zones=[], watercourses=[])
    document, binary = scene(parcel, (plant(species_id, height, crown),))
    [node] = [n for n in document["nodes"] if "plant_id" in n["extras"]]
    x, foot, z = node["translation"]
    scale = node.get("scale", [1, 1, 1])
    points = [
        [a * s for a, s in zip(point, scale, strict=True)]
        for face in triangles(document, binary, node["mesh"])
        for point in face
    ]

    assert foot == pytest.approx(slope(8, 1), abs=1e-6)
    assert (x, z) == (8, -1)
    if upright:
        # Le tronc reste vertical, son pied au sol.
        assert min(p[1] for p in points) == pytest.approx(0, abs=0.1)
        return
    # Hauteur de chaque sommet au-dessus du sol qui se trouve sous lui.
    above = [foot + b - slope(x + a, 1 - c) for a, b, c in points]
    assert max(above) == pytest.approx(height, rel=0.06)
    # Un pied tous les mètres environ, à 10 cm près du sol.
    low = [(a, c) for (a, _, c), up in zip(points, above, strict=True) if abs(up) < 0.1]
    assert max(a for a, _ in low) - min(a for a, _ in low) > 0.5 * crown
    assert min(above) > -0.15 * height


def test_same_file_and_bounded_size() -> None:
    spec = SPEC.model_copy(update={"parcel": with_terrain(bumps)})
    assert build_scene(spec) == build_scene(spec.model_copy(deep=True))

    large = terrain(lambda x, y: 0, columns=200, rows=200, spacing=5)
    ground = Ground(SPEC.parcel, large)
    assert len(ground.surface(ground.extent).indices) / 3 <= MAX_TRIANGLES


def test_drop_is_only_for_water() -> None:
    with pytest.raises(ValueError, match="mare"):
        _zone(pond(0, 0, drop=1) | {"type": "lawn"})
