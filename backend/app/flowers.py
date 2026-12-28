"""Fleurs des plantes détaillées : espèces, taille minimale et place des bouquets.

Les fleurs forment un maillage à part : elles s'ouvrent aussi sur le bois nu.
Changer une valeur impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from typing import NamedTuple

from app.assets import Material
from app.growth import GOLDEN_RATIO, CardShape, Mesh, Sprig, add, cards, perpendicular, unit
from app.seasons import BLOOMING

CARD = CardShape(image_half_width=0.48, half_width=0.48, segments=1, curl=0)
CARD_TRIANGLES = 4
# Triangles des fleurs, en part de ceux de la plante, auxquels ils s'ajoutent.
MAX_BUDGET_SHARE = 0.15


class Flowering(NamedTuple):
    material: Material
    # Plus petite, la plante est trop jeune pour fleurir.
    min_height_m: float
    # Part des rameaux feuillés qui portent un bouquet.
    share: float
    # Longueur d'un bouquet, en part de celle du rameau.
    size: float
    # Tendance des bouquets à se dresser ; négative, ils pendent.
    rise: float = 0.2


def _flowering(image: str, *values: float) -> Flowering:
    """Image de `app.foliage`."""
    material = Material(
        name=image.replace("_", "-"),
        color_image=f"{image}.png",
        roughness=0.8,
        alpha_cutoff=0.4,
        double_sided=True,
        blooming=BLOOMING[image],
    )
    return Flowering(material, *values)


# Par espèce du catalogue.
FLOWERING: dict[str, Flowering] = {
    "prunus-persica": _flowering("peach_flowers", 1.5, 0.7, 0.55),
    "prunus-domestica": _flowering("plum_flowers", 2, 0.7, 0.6),
    "prunus-domestica-syriaca": _flowering("mirabelle_flowers", 2, 0.7, 0.65),
    "pyrus-communis": _flowering("pear_flowers", 2.5, 0.6, 0.6),
    "prunus-avium": _flowering("cherry_flowers", 2.5, 0.6, 0.5, -0.2),
    "amelanchier": _flowering("amelanchier_flowers", 1.2, 0.6, 0.7, 0.4),
    "viburnum": _flowering("viburnum_flowers", 1.2, 0.45, 0.4),
    "syringa-vulgaris": _flowering("lilac_flowers", 1.5, 0.3, 0.75, 0.9),
    "rhododendron": _flowering("azalea_flowers", 0.4, 0.6, 0.8, 0.5),
    "cytisus-scoparius": _flowering("broom_flowers", 0.8, 0.6, 0.6, 0.6),
    "sambucus-nigra": _flowering("elder_flowers", 1.5, 0.3, 0.5, 0.5),
    "cornus-sanguinea": _flowering("dogwood_flowers", 1.2, 0.35, 0.45, 0.5),
    "rubus-fruticosus": _flowering("bramble_flowers", 0.5, 0.2, 0.35, 0.3),
    "arbutus-unedo": _flowering("arbutus_flowers", 1.5, 0.3, 0.5, -0.7),
}


def blossoms(
    flowering: Flowering | None, height_m: float, sprigs: list[Sprig], budget: int
) -> list[Mesh]:
    """Bouquets posés sur une partie des rameaux ; rien si la plante est trop petite."""
    if flowering is None or height_m < flowering.min_height_m:
        return []
    most = MAX_BUDGET_SHARE * budget / CARD_TRIANGLES
    share = min(flowering.share, most / len(sprigs))
    bouquets: list[Sprig] = []
    for index, sprig in enumerate(sprigs):
        if bouquets and (index + 1) * GOLDEN_RATIO % 1 >= share:
            continue
        # Au-dessus des feuilles du rameau, sinon elles cacheraient les fleurs.
        lifted = add(sprig.direction, sprig.normal, 0.6)
        direction = unit(add(lifted, (0, flowering.rise, 0)))
        bouquets.append(
            sprig._replace(
                direction=direction,
                normal=perpendicular(direction, sprig.normal),
                length=sprig.length * flowering.size,
                tile=len(bouquets) % 4,
                light=0.3 + 0.7 * sprig.light,
            )
        )
    return [cards(flowering.material, bouquets, CARD)]
