from math import sqrt

import pytest

from app.assets import ASSETS, asset_key
from app.catalog import CATALOG, SPECIES
from app.models import RenderPlant
from app.plants import DETAILED
from app.scene import TEXTURES_DIR, build_scene
from app.simulation import grow
from tests.test_renders import SPEC, read_glb

DETAILED_SPECIES = [s for s in CATALOG if asset_key(s.id) in DETAILED]
# Dimensions relevées dans le premier jardin, bien plus larges que celles du catalogue.
WIDE = [
    ("cytisus-scoparius", 1.8, 8),
    ("cytisus-scoparius", 1.8, 20),
    ("rubus-fruticosus", 1.2, 10),
    ("pteridium-aquilinum", 1.2, 8),
]
SIZES = [
    *((s.id, s.default_height_m, s.default_crown_diameter_m) for s in DETAILED_SPECIES),
    *((s.id, s.mature_height_m, s.mature_crown_diameter_m) for s in DETAILED_SPECIES),
    *((s.id, 0.3, 0.3) for s in DETAILED_SPECIES),
    *WIDE,
]


def build(species_id: str, height: float, crown: float, seed: str = "plant-1"):
    return DETAILED[asset_key(species_id)](seed, height, crown)


def test_unidentified_plants_keep_a_neutral_shape() -> None:
    unknown = [species.id for species in CATALOG if species.id.endswith("-unknown")]
    assert len(unknown) == 4
    assert all(asset_key(species_id) in ASSETS for species_id in unknown)


@pytest.mark.parametrize(("species_id", "height", "crown"), SIZES)
def test_plant_is_valid_and_has_the_requested_size(
    species_id: str, height: float, crown: float
) -> None:
    meshes = build(species_id, height, crown)
    xs, ys, zs = zip(*(p for mesh in meshes for p in mesh.positions), strict=True)

    assert max(ys) == pytest.approx(height, rel=0.05)
    # Le pied peut s'enfoncer un peu, jamais flotter.
    assert -0.15 * height <= min(ys) <= 0.01
    assert (max(xs) - min(xs) + max(zs) - min(zs)) / 2 == pytest.approx(crown, rel=0.05)
    assert sum(len(mesh.indices) for mesh in meshes) / 3 <= 100_000
    for mesh in meshes:
        count = len(mesh.positions)
        assert len(mesh.normals) == len(mesh.uvs) == len(mesh.colors) == count
        assert (min(mesh.indices), max(mesh.indices)) == (0, count - 1)
        assert all(abs(sqrt(sum(c * c for c in n)) - 1) < 1e-6 for n in mesh.normals)
        assert all(0 <= c <= 1 for color in mesh.colors for c in color)
        images = (
            mesh.material.color_image,
            mesh.material.normal_image,
            mesh.material.roughness_image,
        )
        assert all((TEXTURES_DIR / image).is_file() for image in images if image)
        if mesh.material.alpha_cutoff:
            assert all(0 <= c <= 1 for uv in mesh.uvs for c in uv)


@pytest.mark.parametrize("species", DETAILED_SPECIES, ids=lambda s: s.id)
def test_shape_depends_only_on_the_plant(species) -> None:
    size = species.default_height_m, species.default_crown_diameter_m
    assert build(species.id, *size) == build(species.id, *size)
    assert build(species.id, *size) != build(species.id, *size, seed="other")


def test_a_wide_shrub_is_a_thicket() -> None:
    def feet(crown: float) -> int:
        wood = build("cytisus-scoparius", 1.8, crown)[0]
        return len({(round(x), round(z)) for x, y, z in wood.positions if y < 0.02})

    assert feet(1.5) == 1
    assert feet(8) > 8


def test_a_garden_of_every_species_shares_its_images() -> None:
    plants = tuple(
        RenderPlant(
            plant_id=f"{species.id}-{copy}",
            name=species.name,
            asset_key=asset_key(species.id),
            position_m=(index, copy),
            height_m=grow(species.default_height_m, SPECIES[species.id].mature_height_m, 0.1, copy),
            crown_diameter_m=species.default_crown_diameter_m,
        )
        for copy in range(2)
        for index, species in enumerate(CATALOG)
    )
    document, _ = read_glb(build_scene(SPEC.model_copy(update={"plants": plants})))

    names = [image["name"] for image in document["images"]]
    assert len(names) == len(set(names)) == 12
    assert len([n for n in document["nodes"] if "plant_id" in n["extras"]]) == len(plants)
    # Une matière sans image reste valide : sa teinte vient des sommets.
    [canes] = [m for m in document["materials"] if m["name"] == "bramble-canes"]
    assert "baseColorTexture" not in canes["pbrMetallicRoughness"]
