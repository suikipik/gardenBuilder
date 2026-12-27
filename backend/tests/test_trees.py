import os
import subprocess
import sys
from io import BytesIO
from math import atan2, dist, sqrt

import pytest
from PIL import Image

from app.catalog import SPECIES
from app.growth import Mesh
from app.models import RenderPlant
from app.scene import build_scene
from app.simulation import HORIZONS_YEARS, grow
from app.trees import BIRCH, _skeleton, build_tree
from tests.test_renders import SPEC, read_glb

HASH_SCENE = """
import hashlib
from app.scene import build_scene
from tests.test_trees import BIRCH_SPEC
print(hashlib.sha256(build_scene(BIRCH_SPEC)).hexdigest())
"""


def birch(plant_id: str, height_m: float = 8, crown_diameter_m: float = 4) -> RenderPlant:
    return RenderPlant(
        plant_id=plant_id,
        name="Bouleau",
        asset_key="betula-pendula-01",
        position_m=(7, 2),
        height_m=height_m,
        crown_diameter_m=crown_diameter_m,
    )


BIRCH_SPEC = SPEC.model_copy(update={"plants": (birch("plant-1"), birch("plant-2"))})


def grown(years: int) -> tuple[float, float]:
    """Hauteur et couronne simulées d'un bouleau de 8 m."""
    species = SPECIES["betula-pendula"]
    rate = species.growth_rate_per_year
    return (
        grow(8, species.mature_height_m, rate, years),
        grow(4, species.mature_crown_diameter_m, rate, years),
    )


def sprig_length(leaves: Mesh) -> float:
    """Longueur moyenne des rameaux feuillés, de l'attache (rang 0) au bout (rang 2)."""
    points = leaves.positions
    lengths = [dist(points[n + 1], points[n + 7]) for n in range(0, len(points), 9)]
    return sum(lengths) / len(lengths)


@pytest.mark.parametrize("years", HORIZONS_YEARS)
def test_tree_has_the_simulated_size(years: int) -> None:
    height, crown = grown(years)
    points = [p for mesh in build_tree(BIRCH, "plant-1", height, crown) for p in mesh.positions]
    xs, ys, zs = zip(*points, strict=True)
    width, depth = max(xs) - min(xs), max(zs) - min(zs)

    assert min(ys) == pytest.approx(0, abs=0.05)
    assert max(ys) == pytest.approx(height, rel=0.05)
    assert (width + depth) / 2 == pytest.approx(crown, rel=0.05)
    assert (width, depth) == (pytest.approx(crown, rel=0.12), pytest.approx(crown, rel=0.12))


def test_leaves_do_not_grow_with_the_tree() -> None:
    now, next_year, later = (build_tree(BIRCH, "plant-1", *grown(years))[1] for years in (0, 1, 10))

    assert sprig_length(next_year) == pytest.approx(sprig_length(now), rel=0.03)
    assert len(next_year.positions) > 1.05 * len(now.positions)
    # Le plafond de rameaux agrandit un peu les feuilles, bien moins que l'arbre (+60 %).
    assert sprig_length(later) < 1.3 * sprig_length(now)


def test_tree_keeps_its_main_branches_as_it_grows() -> None:
    def azimuths(years: int) -> list[float]:
        height, crown = grown(years)
        branches = _skeleton(BIRCH, "plant-1", height, crown, 1)
        lines = [b.points for b in branches if b.path[0] == "p" and "/" not in b.path]
        return [atan2(line[1][2] - line[0][2], line[1][0] - line[0][0]) for line in lines]

    assert azimuths(10) == pytest.approx(azimuths(0), abs=0.05)


@pytest.mark.parametrize("size", [(0.5, 0.3), (2, 1), (8, 4), (13, 5.6), (20, 8), (25, 18)])
def test_mesh_is_valid_and_bounded(size: tuple[float, float]) -> None:
    meshes = build_tree(BIRCH, "plant-1", *size)

    assert sum(len(mesh.indices) for mesh in meshes) / 3 <= 100_000
    for mesh in meshes:
        count = len(mesh.positions)
        assert len(mesh.normals) == len(mesh.uvs) == len(mesh.colors) == count
        assert (min(mesh.indices), max(mesh.indices)) == (0, count - 1)
        assert all(abs(sqrt(sum(c * c for c in n)) - 1) < 1e-6 for n in mesh.normals)
        assert all(0 <= c <= 1 for color in mesh.colors for c in color)
    # L'image des feuilles ne se répète pas.
    assert all(0 <= c <= 1 for uv in meshes[1].uvs for c in uv)


def test_faces_look_the_same_way_as_their_normals() -> None:
    wood, leaves = build_tree(BIRCH, "plant-1", 8, 4)
    for mesh, minimum in ((wood, 0.99), (leaves, 0.85)):
        agree = 0
        for n in range(0, len(mesh.indices), 3):
            i, j, k = mesh.indices[n : n + 3]
            a, b, c = (mesh.positions[v] for v in (i, j, k))
            u, v = ([q - p for p, q in zip(a, end, strict=True)] for end in (b, c))
            face = (
                u[1] * v[2] - u[2] * v[1],
                u[2] * v[0] - u[0] * v[2],
                u[0] * v[1] - u[1] * v[0],
            )
            agree += sum(f * m for f, m in zip(face, mesh.normals[i], strict=True)) > 0
        assert agree / (len(mesh.indices) / 3) >= minimum


def test_each_plant_has_its_own_shape() -> None:
    first, second = (build_tree(BIRCH, seed, 8, 4)[0].positions for seed in ("a", "b"))
    assert first != second


def test_textured_trees_in_the_scene() -> None:
    document, binary = read_glb(build_scene(BIRCH_SPEC))
    plants = [node for node in document["nodes"] if "plant_id" in node["extras"]]
    materials = {material["name"]: material for material in document["materials"]}

    # Construits à leur taille : aucune échelle.
    assert [("scale" in node, node["translation"]) for node in plants] == [(False, [7, 0, -2])] * 2
    for node in plants:
        for primitive in document["meshes"][node["mesh"]]["primitives"]:
            expected = {"POSITION", "NORMAL", "TEXCOORD_0", "COLOR_0"}
            assert primitive["attributes"].keys() == expected
    assert materials["birch-leaves"]["alphaMode"] == "MASK"
    assert "normalTexture" in materials["birch-bark"]
    # Les deux arbres partagent leurs images.
    assert len(document["images"]) == len(document["textures"]) == 4
    for image in document["images"]:
        view = document["bufferViews"][image["bufferView"]]
        content = binary[view["byteOffset"] : view["byteOffset"] + view["byteLength"]]
        with Image.open(BytesIO(content)) as picture:
            picture.load()
            assert Image.MIME[picture.format] == image["mimeType"]
    assert all(view["byteOffset"] % 4 == 0 for view in document["bufferViews"])


def test_same_file_in_two_processes() -> None:
    def digest(hash_seed: str) -> str:
        env = os.environ | {"PYTHONHASHSEED": hash_seed, "PYTHONPATH": "."}
        command = [sys.executable, "-c", HASH_SCENE]
        return subprocess.run(command, env=env, capture_output=True, text=True, check=True).stdout

    assert digest("1") == digest("2") != ""
