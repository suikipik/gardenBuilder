"""Décor des zones : bosquets des boisements, touffes des broussailles. Fonctions pures.

Ces plantes ne sont pas dans l'inventaire : elles ne poussent pas et la simulation les ignore.
Quelques modèles par espèce sont répétés, tournés et mis à l'échelle : la scène reste légère.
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
from app.catalog import SPECIES
from app.growth import GOLDEN_RATIO, Mesh
from app.models import Parcel, RenderPlant, Zone
from app.plants import DETAILED, TREES, asset_key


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


class Patch(NamedTuple):
    """Touffe répétée dans une zone de broussailles."""

    # Largeur, en part de la hauteur.
    width_ratio: float
    # Écart entre deux touffes, en part de leur largeur : elles se recouvrent.
    spacing_ratio: float
    # Triangles visés. Les couverts n'ont de pieds que loin du bord : ils en comptent bien moins.
    budget: int


PATCHES: dict[str, Patch] = {
    "rubus-fruticosus": Patch(3, 0.4, 20_000),
    "juncus-effusus": Patch(3, 0.7, 4_500),
    "pteridium-aquilinum": Patch(3, 0.55, 5_000),
    "cytisus-scoparius": Patch(1.25, 0.65, 3_500),
    "ulex-europaeus": Patch(1.4, 0.65, 3_500),
}
PATCH_WIDTH_M = (0.6, 5)
# Largeur d'une touffe au plus, en part du rayon du plus grand cercle qui tient dans la zone.
PATCH_FIT = 2.6
# Distance entre le centre d'une touffe et le bord de la zone, en part de sa largeur.
PATCH_INSET = 0.3
# Au-delà, toutes zones confondues, les touffes sont plus larges et plus espacées.
MAX_PATCHES = 160
PATCH_MODELS = 2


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


def _visible(parcel: Parcel, index: int, dry: BaseGeometry) -> BaseGeometry:
    """Partie d'une zone hors de l'eau et des zones dessinées ensuite, qui passent par-dessus."""
    above = shapely.union_all([Polygon(other.polygon) for other in parcel.zones[index + 1 :]])
    return Polygon(parcel.zones[index].polygon).intersection(dry).difference(above)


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
        # Un chemin dessiné ensuite traverse le bosquet.
        land = _visible(parcel, index, dry).buffer(-EDGE_M)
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


def _patch_size(zone: Zone, land: BaseGeometry) -> tuple[float, float]:
    """Hauteur et largeur d'une touffe, plus étroite dans une bande étroite."""
    height = zone.height_m or SPECIES[zone.species_id].default_height_m
    room = PATCH_FIT * shapely.maximum_inscribed_circle(land).length
    low, high = PATCH_WIDTH_M
    width = min(high, room, PATCHES[zone.species_id].width_ratio * height)
    return height, max(low, width)


def plant_thickets(
    parcel: Parcel,
    plants: Sequence[RenderPlant],
    dry: BaseGeometry,
    height: Callable[[float, float], float],
) -> list[Copies]:
    """Touffes des broussailles dont l'espèce est connue. Mêmes paramètres que `plant_groves`."""
    lands = []
    wanted = 0.0
    for index, zone in enumerate(parcel.zones):
        if zone.type != "scrub" or not zone.species_id:
            continue
        # Sans épaisseur, la découpe peut laisser des lignes et des points : `buffer` les retire.
        land = _visible(parcel, index, dry).buffer(0)
        if land.area > 0.1:
            tall, width = _patch_size(zone, land)
            lands.append((zone, land, tall, width))
            wanted += land.area / (PATCHES[zone.species_id].spacing_ratio * width) ** 2
    spread = max(1, sqrt(wanted / MAX_PATCHES))

    # Les zones de même espèce et de mêmes dimensions partagent leurs modèles.
    stands: dict[tuple[str, float, float, int], list[Stand]] = {}
    for zone, land, tall, wanted_width in lands:
        width = wanted_width * spread
        # Les touffes s'arrêtent près du contour, sauf si la place manque.
        inner = land.buffer(-PATCH_INSET * width)
        spacing = PATCHES[zone.species_id].spacing_ratio * width
        places = _places(zone.id, land if inner.is_empty else inner, spacing)
        rng = Random(zone.id)
        for x, y in places:
            model = rng.randrange(PATCH_MODELS)
            stand = Stand((x, height(x, y), -y), rng.uniform(0, 2 * pi), rng.uniform(*SCALES))
            # Sous un arbre, seul le tronc est dégagé ; les autres plantes gardent leur place.
            if any(
                dist((x, y), p.position_m)
                < (0.3 * width if p.asset_key in TREES else p.crown_diameter_m / 2 + width / 4)
                for p in plants
            ):
                continue
            stands.setdefault((zone.species_id, tall, width, model), []).append(stand)

    result = []
    for (species_id, tall, width, model), copies in sorted(stands.items()):
        key = asset_key(species_id)
        budget = PATCHES[species_id].budget
        meshes = DETAILED[key](f"thicket/{key}/{model}", tall, width, budget)
        result.append(Copies(f"thicket-{species_id}", meshes, copies))
    return result
