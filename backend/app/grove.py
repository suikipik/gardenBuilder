"""Bosquets décoratifs des zones boisées. Fonctions pures et déterministes.

Ces arbres ne sont pas dans l'inventaire : ils ne poussent pas et la simulation les ignore. Quelques
modèles par espèce sont répétés, tournés et mis à l'échelle : la scène reste légère.
Changer une valeur impose d'incrémenter `GENERATOR_VERSION`.
"""

from collections.abc import Callable, Sequence
from math import ceil, dist, floor, pi, sqrt
from random import Random
from typing import NamedTuple

import shapely
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from app.assets import Vertex
from app.growth import GOLDEN_RATIO, Mesh
from app.models import Parcel, RenderPlant
from app.plants import DETAILED, asset_key


class Kind(NamedTuple):
    species_id: str
    # Part des arbres du bosquet ; leur somme vaut 1.
    share: float
    # Hauteur et couronne de chaque modèle, en mètres.
    sizes: tuple[tuple[float, float], ...]


# Mélange d'un fond de vallée ; les peupliers dépassent tous les autres.
KINDS = (
    Kind("populus", 0.2, ((26, 10), (23, 9), (24.5, 8.5))),
    Kind("fraxinus-excelsior", 0.22, ((16, 8), (13, 6.5))),
    Kind("salix-alba", 0.14, ((13, 9), (10.5, 7.5))),
    Kind("betula-pendula", 0.16, ((15, 6), (12, 5))),
    Kind("corylus-avellana", 0.16, ((5, 5), (4, 4.5))),
    Kind("sambucus-nigra", 0.12, ((4.5, 4), (3.5, 3.5))),
)
SCALES = (0.88, 1.12)

# Au-delà de ce nombre d'arbres, toutes zones confondues, ils sont plus espacés.
MAX_TREES = 90
MIN_SPACING_M = 4.5
# Écart au hasard autour d'une place régulière, en part de l'espacement.
JITTER = 0.36
# Distance entre un tronc et le bord de la zone.
EDGE_M = 0.5
# Triangles visés pour tous les bosquets, copies comprises, puis limites pour un arbre.
BUDGET = 400_000
TREE_BUDGET = (4_000, 12_000)


class Stand(NamedTuple):
    """Une copie d'un modèle. `foot` : dans le repère de la scène."""

    foot: Vertex
    turn_rad: float
    scale: float


class Copies(NamedTuple):
    name: str
    meshes: list[Mesh]
    stands: list[Stand]


def _places(zone_id: str, land: BaseGeometry, spacing: float) -> list[tuple[float, float]]:
    """Places dans la zone, au hasard autour d'une grille. Il y en a toujours au moins une."""
    left, bottom, right, top = land.bounds
    shapely.prepare(land)
    places = []
    for i in range(floor(left / spacing), ceil(right / spacing)):
        for j in range(floor(bottom / spacing), ceil(top / spacing)):
            rng = Random(f"{zone_id}/{i}/{j}")
            x = (i + 0.5 + rng.uniform(-JITTER, JITTER)) * spacing
            y = (j + 0.5 + rng.uniform(-JITTER, JITTER)) * spacing
            if shapely.contains_xy(land, x, y):
                places.append((x, y))
    if not places:
        point = land.representative_point()
        places.append((point.x, point.y))
    return places


def _kind_at(rank: int) -> Kind:
    """Espèce du énième arbre : les parts sont à peu près respectées même dans un petit bosquet."""
    draw = rank * GOLDEN_RATIO % 1
    for kind in KINDS:
        draw -= kind.share
        if draw < 0:
            return kind
    return KINDS[-1]


def plant_groves(
    parcel: Parcel,
    plants: Sequence[RenderPlant],
    dry: BaseGeometry,
    height: Callable[[float, float], float],
) -> list[Copies]:
    """`dry` : sol affiché, hors de l'eau. `height` : hauteur du sol en un point du plan."""
    lands = {}
    for index, zone in enumerate(parcel.zones):
        if zone.type != "woodland":
            continue
        # Une zone dessinée ensuite passe par-dessus : un chemin traverse le bosquet.
        above = shapely.union_all([Polygon(other.polygon) for other in parcel.zones[index + 1 :]])
        land = Polygon(zone.polygon).intersection(dry).difference(above).buffer(-EDGE_M)
        if not land.is_empty:
            lands[zone.id] = land
    if not lands:
        return []
    area = sum(land.area for land in lands.values())
    spacing = max(MIN_SPACING_M, sqrt(area / MAX_TREES))

    stands: dict[tuple[Kind, int], list[Stand]] = {}
    for zone_id, land in lands.items():
        places = _places(zone_id, land, spacing)
        rng = Random(zone_id)
        rng.shuffle(places)
        for rank, (x, y) in enumerate(places):
            kind = _kind_at(rank)
            model = rng.randrange(len(kind.sizes))
            stand = Stand((x, height(x, y), -y), rng.uniform(0, 2 * pi), rng.uniform(*SCALES))
            # Les plantes de l'inventaire gardent leur place.
            if any(dist((x, y), p.position_m) < p.crown_diameter_m / 2 + 1 for p in plants):
                continue
            stands.setdefault((kind, model), []).append(stand)

    count = sum(len(copies) for copies in stands.values())
    low, high = TREE_BUDGET
    budget = min(high, max(low, BUDGET // max(1, count)))
    result = []
    for (kind, model), copies in sorted(stands.items()):
        key = asset_key(kind.species_id)
        meshes = DETAILED[key](f"grove/{key}/{model}", *kind.sizes[model], budget)
        result.append(Copies(f"grove-{kind.species_id}", meshes, copies))
    return result
