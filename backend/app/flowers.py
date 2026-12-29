"""Fleurs, chatons et fruits des plantes détaillées : espèces, taille minimale et place.

Ils forment des maillages à part : ils se voient aussi sur le bois nu.
Changer une valeur impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from typing import NamedTuple

from app.assets import Material
from app.growth import GOLDEN_RATIO, CardShape, Mesh, Sprig, add, cards, perpendicular, unit
from app.seasons import BLOOMING

CARD = CardShape(image_half_width=0.48, half_width=0.48, segments=1, curl=0)
CARD_TRIANGLES = 4
# Triangles des fleurs, puis des fruits, en part de ceux de la plante, auxquels ils s'ajoutent.
MAX_BUDGET_SHARE = 0.15
MAX_FRUIT_SHARE = 0.08


class Bouquet(NamedTuple):
    """Fleurs, chatons ou fruits portés par une partie des rameaux."""

    material: Material
    # Part des rameaux feuillés qui portent un bouquet.
    share: float
    # Longueur d'un bouquet, en part de celle du rameau.
    size: float
    # Tendance des bouquets à se dresser ; négative, ils pendent.
    rise: float = 0.2
    # Les pétales tombés se voient au sol.
    petals: bool = False


class Flowering(NamedTuple):
    # Plus petite, la plante est trop jeune pour fleurir et porter des fruits.
    min_height_m: float
    bouquets: tuple[Bouquet, ...]


def _bouquet(
    image: str, share: float, size: float, rise: float = 0.2, *, petals: bool = False
) -> Bouquet:
    """Image de `app.foliage`."""
    blooming = BLOOMING[image]
    material = Material(
        name=image.replace("_", "-"),
        color_image=f"{image}.png",
        roughness=0.5 if blooming.kind == "fruits" else 0.8,
        alpha_cutoff=0.4,
        double_sided=True,
        blooming=blooming,
    )
    return Bouquet(material, share, size, rise, petals)


def _flowering(min_height_m: float, *bouquets: Bouquet) -> Flowering:
    return Flowering(min_height_m, bouquets)


# Par espèce du catalogue.
FLOWERING: dict[str, Flowering] = {
    "prunus-persica": _flowering(
        1.5,
        _bouquet("peach_flowers", 0.7, 0.55, petals=True),
        _bouquet("peach_fruits", 0.12, 0.45, -2),
    ),
    "prunus-domestica": _flowering(
        2,
        _bouquet("plum_flowers", 0.7, 0.6, petals=True),
        _bouquet("plum_fruits", 0.18, 0.5, -2),
    ),
    "prunus-domestica-syriaca": _flowering(
        2,
        _bouquet("mirabelle_flowers", 0.7, 0.65, petals=True),
        _bouquet("mirabelle_fruits", 0.22, 0.5, -2),
    ),
    "pyrus-communis": _flowering(
        2.5,
        _bouquet("pear_flowers", 0.6, 0.6, petals=True),
        _bouquet("pear_fruits", 0.1, 0.55, -2.5),
    ),
    "prunus-avium": _flowering(
        2.5,
        _bouquet("cherry_flowers", 0.6, 0.5, -0.2, petals=True),
        _bouquet("cherry_fruits", 0.2, 0.35, -2.5),
    ),
    "amelanchier": _flowering(
        1.2,
        _bouquet("amelanchier_flowers", 0.6, 0.7, 0.4, petals=True),
        _bouquet("amelanchier_fruits", 0.2, 0.5, -0.8),
    ),
    "viburnum": _flowering(1.2, _bouquet("viburnum_flowers", 0.45, 0.4)),
    "syringa-vulgaris": _flowering(1.5, _bouquet("lilac_flowers", 0.3, 0.75, 0.9)),
    "rhododendron": _flowering(0.4, _bouquet("azalea_flowers", 0.6, 0.8, 0.5)),
    "cytisus-scoparius": _flowering(0.8, _bouquet("broom_flowers", 0.6, 0.6, 0.6)),
    "ulex-europaeus": _flowering(0.6, _bouquet("gorse_flowers", 0.6, 0.6, 0.6)),
    "sambucus-nigra": _flowering(
        1.5,
        _bouquet("elder_flowers", 0.3, 0.5, 0.5),
        _bouquet("elder_fruits", 0.2, 0.45, -1.2),
    ),
    "cornus-sanguinea": _flowering(
        1.2,
        _bouquet("dogwood_flowers", 0.35, 0.45, 0.5),
        _bouquet("dogwood_fruits", 0.2, 0.4, 0.3),
    ),
    "rubus-fruticosus": _flowering(
        0.5,
        _bouquet("bramble_flowers", 0.2, 0.35, 0.3),
        _bouquet("bramble_fruits", 0.15, 0.32, 0.1),
    ),
    "arbutus-unedo": _flowering(
        1.5,
        _bouquet("arbutus_flowers", 0.3, 0.5, -0.7),
        _bouquet("arbutus_fruits", 0.12, 0.45, -1.5),
    ),
    "corylus-avellana": _flowering(
        1.5,
        _bouquet("hazel_catkins", 0.3, 0.35, -3),
        _bouquet("hazel_fruits", 0.1, 0.32, -1),
    ),
    # Chatons dressés le long des rameaux.
    "salix-cinerea": _flowering(1.5, _bouquet("willow_catkins", 0.4, 0.6, 0.4)),
    "salix-viminalis": _flowering(1.5, _bouquet("willow_catkins", 0.4, 0.5, 0.9)),
    "betula-pendula": _flowering(3, _bouquet("birch_catkins", 0.25, 0.35, -3)),
    "castanea-sativa": _flowering(
        4,
        _bouquet("chestnut_catkins", 0.3, 0.45, 0.3),
        _bouquet("chestnut_fruits", 0.12, 0.35, -1),
    ),
    "quercus-robur": _flowering(5, _bouquet("oak_fruits", 0.15, 0.25, -1.5)),
    "juglans-regia": _flowering(4, _bouquet("walnut_fruits", 0.12, 0.25, -1.5)),
    "ficus-carica": _flowering(1.5, _bouquet("fig_fruits", 0.2, 0.3, 0)),
}


def blossoms(
    flowering: Flowering | None, height_m: float, sprigs: list[Sprig], budget: int
) -> list[Mesh]:
    """Bouquets posés sur une partie des rameaux ; rien si la plante est trop petite."""
    if flowering is None or height_m < flowering.min_height_m:
        return []
    meshes = []
    for rank, bouquet in enumerate(flowering.bouquets):
        fruits = bouquet.material.blooming.kind == "fruits"
        most = (MAX_FRUIT_SHARE if fruits else MAX_BUDGET_SHARE) * budget / CARD_TRIANGLES
        share = min(bouquet.share, most / len(sprigs))
        placed: list[Sprig] = []
        for index, sprig in enumerate(sprigs):
            # Décalés d'un maillage à l'autre : l'arbousier a ses fleurs et ses fruits ensemble.
            if placed and ((index + 1) * GOLDEN_RATIO + 0.5 * rank) % 1 >= share:
                continue
            # Au-dessus des feuilles du rameau, sinon elles cacheraient les fleurs.
            lifted = add(sprig.direction, sprig.normal, 0.6)
            direction = unit(add(lifted, (0, bouquet.rise, 0)))
            placed.append(
                sprig._replace(
                    direction=direction,
                    normal=perpendicular(direction, sprig.normal),
                    length=sprig.length * bouquet.size,
                    tile=len(placed) % 4,
                    light=0.3 + 0.7 * sprig.light,
                )
            )
        meshes.append(cards(bouquet.material, placed, CARD))
    return meshes
