"""Plantes détaillées, construites à leur taille réelle à partir d'une graine propre à chacune.

Une branche ou un pied tire son hasard de la graine et de sa place : la plante garde sa charpente
quand elle grandit. Changer un paramètre ou une forme impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from collections.abc import Callable
from functools import partial

from app.covers import build_bracken, build_bramble, build_rush
from app.growth import Mesh
from app.shrubs import BROOM, GREY_WILLOW, build_shrub
from app.trees import BIRCH, build_tree

# Graine, hauteur puis diamètre de couronne en mètres.
DETAILED: dict[str, Callable[[str, float, float], list[Mesh]]] = {
    "betula-pendula-01": partial(build_tree, BIRCH),
    "cytisus-scoparius-01": partial(build_shrub, BROOM),
    "salix-cinerea-01": partial(build_shrub, GREY_WILLOW),
    "juncus-effusus-01": build_rush,
    "pteridium-aquilinum-01": build_bracken,
    "rubus-fruticosus-01": build_bramble,
}

# Modèles au tronc vertical, même sur une pente. Les autres plantes épousent le sol.
TREES = frozenset({"betula-pendula-01", "tree-proxy-01", "conifer-proxy-01"})
