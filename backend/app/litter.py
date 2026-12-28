"""Pétales, feuilles mortes et fruits au pied des plantes. Fonctions pures et déterministes.

Un tapis est fait de petits carrés posés sur le sol, hors de l'eau. Il ne bouge pas quand la plante
grandit : ses carrés apparaissent quand la couronne les atteint. Sa matière dit aussi comment
tombe ce qui le forme ; le viewer joue cette chute.
Changer une valeur impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from collections.abc import Callable, Sequence
from math import cos, hypot, pi, sin, sqrt
from random import Random
from typing import NamedTuple

import numpy as np
import shapely
from shapely.geometry.base import BaseGeometry

from app.assets import Falling, Material, Vertex
from app.flowers import Flowering
from app.foliage import (
    ALONE_SIZE,
    FALLEN_FRUITS,
    FALLEN_LEAF_M,
    FOLIAGE,
    LITTER_TILE_M,
    SCATTERED_TILES,
)
from app.growth import Mesh, spots
from app.seasons import Blooming, fallen_fruits, fallen_leaves, fallen_petals

# Chutes propres à une espèce, par image de feuillage. La taille vient de `FALLEN_LEAF_M`.
LEAF_FALLS: dict[str, Falling] = {
    # Légères, elles tourbillonnent.
    "birch_leaves": Falling("leaves", 0, 0.5, 0.8, 0.3, 1, 1.4, 0.7, 0.8),
    # En masse, toutes en quelques jours.
    "ginkgo_leaves": Falling("leaves", 0, 1.2, 1.1, 0.2, 0.7, 0.5, 0.4, 0.5),
    # Lente, peu à la fois.
    "oak_leaves": Falling("leaves", 0, 0.18, 0.8, 0.4, 0.5, 0.25, 0, 0.6),
    # Grandes et lourdes, elles planent en se balançant.
    "chestnut_leaves": Falling("leaves", 0, 0.2, 1.4, 0.7, 0.4, 0.1, 0, 0.7),
    "fig_leaves": Falling("leaves", 0, 0.12, 1.7, 0.6, 0.35, 0.08, 0, 0.5),
    # Folioles séparées.
    "walnut_leaves": Falling("leaves", 0, 0.4, 1.2, 0.25, 0.7, 0.4, 0.3, 0.5),
    # Étroites, elles vrillent sur elles-mêmes.
    "osier_leaves": Falling("leaves", 0, 0.4, 1.1, 0.12, 0.8, 0.3, 1.8, 0.25),
    "white_willow_leaves": Falling("leaves", 0, 0.4, 1, 0.12, 0.8, 0.35, 1.7, 0.25),
    "grey_willow_leaves": Falling("leaves", 0, 0.4, 1, 0.15, 0.8, 0.4, 1.5, 0.3),
}
# Pluie de pétales, un peu agrandis pour rester visibles.
PETAL_FALL = Falling("flowers", 0.03, 1.4, 0.7, 0.3, 0.6, 0.6, 0.6, 0.8)

# Côté d'un carré, et espacement en part de ce côté : ils se recouvrent un peu.
PATCH_M = LITTER_TILE_M
SPACING = 0.75
# Les fruits sont épars.
FRUIT_SHARE = 0.35
# Les feuilles tombent un peu au-delà de la couronne.
REACH = 1.1
# Triangles d'un tapis, en part de ceux de la plante, auxquels ils s'ajoutent.
MAX_BUDGET_SHARE = 0.04
MAX_PATCHES = 800
# Hauteur au-dessus du sol, un peu différente d'un carré à l'autre.
LIFT_M = (0.02, 0.035)


class Carpet(NamedTuple):
    mesh: Mesh
    # Pour chaque sommet, moment de la croissance où la couronne l'atteint, en années.
    years: list[float]


class Site(NamedTuple):
    """Sol autour d'une plante."""

    position_m: tuple[float, float]
    # Surface du plan où un tapis peut se poser.
    dry: BaseGeometry
    # Hauteur du sol au-dessus du pied de la plante, en des points du plan.
    heights: Callable[[np.ndarray], np.ndarray]


def _fall_by_size(length_m: float) -> Falling:
    """Chute d'une espèce sans style propre : petite feuille vive, grande feuille qui plane."""
    if length_m < 0.06:
        return Falling("leaves", 0, 0.4, 0.9, 0.25, 0.9, 0.8, 0.4, 0.7)
    if length_m < 0.11:
        return Falling("leaves", 0, 0.3, 1.1, 0.35, 0.6, 0.35, 0.2, 0.6)
    return Falling("leaves", 0, 0.2, 1.4, 0.5, 0.45, 0.15, 0, 0.6)


def _material(image: str, blooming: Blooming, falling: Falling) -> Material:
    return Material(
        name=image.replace("_", "-"),
        color_image=f"{image}.png",
        roughness=0.9,
        alpha_cutoff=0.4,
        double_sided=True,
        blooming=blooming,
        falling=falling,
    )


def _spread(
    material: Material,
    tint: Vertex,
    seed: str,
    crowns_m: Sequence[float],
    budget: int,
    site: Site,
    share: float = 1,
) -> Carpet | None:
    """`crowns_m` : couronne de chaque année, ou la seule d'une scène fixe.

    `share` : part des carrés gardés, pour un tapis clairsemé.
    """
    radius = REACH * crowns_m[-1] / 2
    patches = min(MAX_PATCHES, max(12, round(MAX_BUDGET_SHARE * budget / 2))) / share
    # Au-delà du nombre voulu, les carrés sont plus grands.
    side = max(min(PATCH_M, 0.5 * crowns_m[-1]), radius * sqrt(pi / patches) / SPACING)
    corner = side / sqrt(2)
    land = site.dry.buffer(-corner)
    shapely.prepare(land)
    rng = Random(f"{seed}/{material.name}")
    mesh = Mesh(material, [], [], [], [], [], [], [])
    years: list[float] = []
    x, y = site.position_m
    for east, south in spots(radius, SPACING * side, rng):
        turn, lift = rng.uniform(0, 2 * pi), rng.uniform(*LIFT_M)
        tile, light = rng.randrange(SCATTERED_TILES), rng.uniform(0.8, 1)
        if rng.random() >= share:
            continue
        # L'axe `z` de la scène descend vers le bas du plan.
        if not shapely.contains_xy(land, x + east, y - south):
            continue
        distance = hypot(east, south) - 1e-6
        year = next((n for n, crown in enumerate(crowns_m) if REACH * crown / 2 >= distance), 0)
        first = len(mesh.positions)
        for index, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            angle = turn + index * pi / 2
            mesh.positions.append(
                (east + corner * cos(angle), lift, south + corner * sin(angle)),
            )
            mesh.anchors.append((east, 0, south))
            mesh.places.append(("", 0))
            mesh.normals.append((0, 1, 0))
            mesh.uvs.append(((tile % 2 + u) / 2, (tile // 2 + v) / 2))
            mesh.colors.append((light * tint[0], light * tint[1], light * tint[2]))
            # La couronne de l'année suivante est atteinte pendant l'été.
            years.append(max(0, year - 0.5))
        # Faces vers le haut.
        mesh.indices.extend((first, first + 2, first + 1, first, first + 3, first + 2))
    if not years:
        return None
    points = np.array(mesh.positions, dtype=float)
    points[:, 1] += site.heights(np.column_stack((x + points[:, 0], y - points[:, 2])))
    return Carpet(mesh._replace(positions=[tuple(point) for point in points.tolist()]), years)


def leaf_carpet(
    leaves: Material | None, seed: str, crowns_m: Sequence[float], budget: int, site: Site
) -> Carpet | None:
    """Feuilles mortes, de matière vivante `leaves` ; rien sous une plante qui garde les siennes."""
    if leaves is None or leaves.seasons.kept >= 1:
        return None
    image = leaves.color_image.removesuffix(".png")
    length_m = FALLEN_LEAF_M[image]
    style = LEAF_FALLS.get(image) or _fall_by_size(length_m)
    falling = style._replace(size_m=length_m / ALONE_SIZE)
    material = _material(f"fallen_{image}", fallen_leaves(leaves.seasons), falling)
    return _spread(material, (1, 1, 1), seed, crowns_m, budget, site)


def fruit_carpet(
    flowering: Flowering | None,
    height_m: float,
    seed: str,
    crowns_m: Sequence[float],
    budget: int,
    site: Site,
) -> Carpet | None:
    """Fruits tombés, épars ; rien si l'espèce n'en laisse pas ou si la plante est trop petite."""
    if flowering is None or height_m < flowering.min_height_m:
        return None
    for bouquet in flowering.bouquets:
        image = bouquet.material.color_image.removesuffix(".png")
        if image in FALLEN_FRUITS:
            size_m = FALLEN_FRUITS[image][1] / ALONE_SIZE
            falling = Falling("fruits", size_m, 0.012)
            blooming = fallen_fruits(bouquet.material.blooming)
            material = _material(f"fallen_{image}", blooming, falling)
            return _spread(material, (1, 1, 1), seed, crowns_m, budget, site, FRUIT_SHARE)
    return None


def petal_carpet(
    flowering: Flowering | None,
    height_m: float,
    seed: str,
    crowns_m: Sequence[float],
    budget: int,
    site: Site,
) -> Carpet | None:
    """Pétales tombés ; rien si la plante est trop petite pour fleurir."""
    if flowering is None or height_m < flowering.min_height_m:
        return None
    flowers = next((b.material for b in flowering.bouquets if b.petals), None)
    if flowers is None:
        return None
    material = _material("fallen_petals", fallen_petals(flowers.blooming), PETAL_FALL)
    material = material._replace(name=f"fallen-{flowers.name}")
    # Image blanche, teintée à la couleur des fleurs, en valeurs linéaires.
    red, green, blue = ((c / 255) ** 2.2 for c in FOLIAGE[flowers.color_image].color)
    return _spread(material, (red, green, blue), seed, crowns_m, budget, site)
