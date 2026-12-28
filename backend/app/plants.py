"""Plantes détaillées, construites à leur taille réelle à partir d'une graine propre à chacune.

Une branche ou un pied tire son hasard de la graine et de sa place : la plante garde sa charpente
quand elle grandit. Changer un paramètre ou une forme impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from collections.abc import Callable, Sequence
from functools import partial
from math import sqrt

from app.bamboo import build_bamboo
from app.catalog import SPECIES
from app.conifers import build_conifer, grow_conifer
from app.covers import build_bracken, build_bramble, build_rush
from app.flowers import FLOWERING, Flowering
from app.growth import FULL_BUDGET, GrowingTree, Mesh, Youth
from app.models import RenderPlant
from app.shrubs import build_shrub
from app.species_models import CONIFER_MODELS, SHRUB_MODELS, TREE_MODELS
from app.trees import build_tree, grow_tree


def _key(species_id: str) -> str:
    return f"{species_id}-01"


_TREES = {id: model._replace(flowers=FLOWERING.get(id)) for id, model in TREE_MODELS.items()}
_SHRUBS = {id: model._replace(flowers=FLOWERING.get(id)) for id, model in SHRUB_MODELS.items()}

# Graine, hauteur et diamètre de couronne en mètres, puis nombre de triangles visé.
DETAILED: dict[str, Callable[[str, float, float, int], list[Mesh]]] = {
    **{_key(id): partial(build_tree, model) for id, model in _TREES.items()},
    **{_key(id): partial(build_conifer, model) for id, model in CONIFER_MODELS.items()},
    **{_key(id): partial(build_shrub, model) for id, model in _SHRUBS.items()},
    "phyllostachys-01": build_bamboo,
    "juncus-effusus-01": build_rush,
    "pteridium-aquilinum-01": build_bracken,
    "rubus-fruticosus-01": build_bramble,
}

# Arbres qui poussent par leurs extrémités dans une scène animée. Les autres plantes s'étirent.
GROWING: dict[str, Callable[[str, float, float, int, Youth], GrowingTree]] = {
    **{_key(id): partial(grow_tree, model) for id, model in _TREES.items()},
    **{_key(id): partial(grow_conifer, model) for id, model in CONIFER_MODELS.items()},
}

# Modèles au tronc vertical, même sur une pente. Les autres plantes épousent le sol.
TREES = frozenset(
    {
        *map(_key, TREE_MODELS),
        *map(_key, CONIFER_MODELS),
        "tree-proxy-01",
        "conifer-proxy-01",
    }
)

# Triangles visés pour toutes les plantes d'une scène, et pour la plus petite d'entre elles.
SCENE_BUDGET = 600_000
MIN_BUDGET = 6_000


def asset_key(species_id: str) -> str:
    """Modèle d'une espèce ; une forme simple si elle est inconnue ou sans modèle détaillé."""
    if _key(species_id) in DETAILED:
        return _key(species_id)
    if species_id == "conifer-unknown":
        return "conifer-proxy-01"
    return f"{SPECIES[species_id].kind}-proxy-01"


def flowering_of(key: str) -> Flowering | None:
    """Fleurs, chatons et fruits d'un modèle."""
    return FLOWERING.get(key.removesuffix("-01"))


def flowers_from_year(key: str, heights_m: Sequence[float]) -> int:
    """Première année où une plante animée est assez grande pour fleurir ; 0 si elle l'est déjà."""
    flowering = flowering_of(key)
    if flowering is None:
        return 0
    tall = (year for year, height in enumerate(heights_m) if height >= flowering.min_height_m)
    return next(tall, 0)


def budgets(plants: Sequence[RenderPlant]) -> list[int]:
    """Partage le détail de la scène : plus une plante est grande, plus elle en reçoit."""
    sizes = [
        sqrt(plant.height_m * plant.crown_diameter_m) if plant.asset_key in DETAILED else 0
        for plant in plants
    ]
    total = sum(sizes) or 1
    return [min(FULL_BUDGET, max(MIN_BUDGET, round(SCENE_BUDGET * size / total))) for size in sizes]
