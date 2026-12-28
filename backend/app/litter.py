"""Tapis de pétales et de feuilles mortes au pied des plantes. Fonctions pures et déterministes.

Un tapis est fait de petits carrés posés sur le sol, hors de l'eau. Il ne bouge pas quand la plante
grandit : ses carrés apparaissent quand la couronne les atteint.
Changer une valeur impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from collections.abc import Callable, Sequence
from math import cos, hypot, pi, sin, sqrt
from random import Random
from typing import NamedTuple

import numpy as np
import shapely
from shapely.geometry.base import BaseGeometry

from app.assets import Material, Vertex
from app.flowers import Flowering
from app.foliage import FOLIAGE
from app.growth import Mesh, spots
from app.seasons import Blooming, Seasons, fallen_leaves, fallen_petals

# Côté d'un carré, et espacement en part de ce côté : ils se recouvrent un peu.
PATCH_M = 0.45
SPACING = 0.75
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


def _material(name: str, image: str, blooming: Blooming) -> Material:
    return Material(
        name=name,
        color_image=image,
        roughness=0.9,
        alpha_cutoff=0.4,
        double_sided=True,
        blooming=blooming,
    )


def _spread(
    material: Material,
    tint: Vertex,
    seed: str,
    crowns_m: Sequence[float],
    budget: int,
    site: Site,
) -> Carpet | None:
    """`crowns_m` : couronne de chaque année, ou la seule d'une scène fixe."""
    radius = REACH * crowns_m[-1] / 2
    patches = min(MAX_PATCHES, max(12, round(MAX_BUDGET_SHARE * budget / 2)))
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
        tile, light = rng.randrange(4), rng.uniform(0.8, 1)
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
    seasons: Seasons | None, seed: str, crowns_m: Sequence[float], budget: int, site: Site
) -> Carpet | None:
    """Feuilles mortes ; rien sous une plante qui garde les siennes."""
    if seasons is None or seasons.kept >= 1:
        return None
    material = _material(
        f"fallen-leaves-{seasons.color}", "fallen_leaves.png", fallen_leaves(seasons)
    )
    return _spread(material, (1, 1, 1), seed, crowns_m, budget, site)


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
    material = _material(
        f"fallen-{flowers.name}", "fallen_petals.png", fallen_petals(flowers.blooming)
    )
    # Image blanche, teintée à la couleur des fleurs, en valeurs linéaires.
    red, green, blue = ((c / 255) ** 2.2 for c in FOLIAGE[flowers.color_image].color)
    return _spread(material, (red, green, blue), seed, crowns_m, budget, site)
