"""Calendrier des plantes : feuillages caducs, fleurs, fruits, tapis au sol et pousse.

Dates et couleurs indicatives, pour un climat tempéré. Un feuillage absent reste vert toute l'année.
Changer une valeur impose d'incrémenter `ASSET_CATALOG_VERSION`, et `GENERATOR_VERSION` pour la
pousse.
"""

from typing import Literal, NamedTuple

# Début et fin, en mois écoulés depuis le 1er janvier : 3,5 est la mi-avril.
Months = tuple[float, float]


class Seasons(NamedTuple):
    # Périodes dans l'ordre de l'année ; la chute commence après le changement de couleur.
    out: Months
    turn: Months
    fall: Months
    color: str
    # Part des feuilles qui restent, sèches, jusqu'aux nouvelles.
    kept: float = 0


# Par image de feuillage, sans son extension.
SEASONS: dict[str, Seasons] = {
    "birch_leaves": Seasons((3.0, 4.0), (9.0, 10.2), (9.7, 11.1), "#e0b030"),
    # Marcescent : une partie des feuilles sèches passe l'hiver.
    "oak_leaves": Seasons((3.4, 4.6), (9.3, 10.8), (10.3, 11.9), "#8a5a2c", 0.25),
    "chestnut_leaves": Seasons((3.5, 4.6), (9.0, 10.3), (9.8, 11.2), "#b8862c"),
    "walnut_leaves": Seasons((3.9, 5.0), (8.8, 9.9), (9.3, 10.6), "#b59a35"),
    "cherry_leaves": Seasons((3.0, 4.0), (9.0, 10.2), (9.7, 11.0), "#c9602a"),
    "plum_leaves": Seasons((2.9, 3.9), (9.0, 10.2), (9.7, 11.0), "#c29a34"),
    "mirabelle_leaves": Seasons((2.9, 3.9), (9.0, 10.2), (9.7, 11.0), "#cfa436"),
    "peach_leaves": Seasons((2.9, 4.0), (9.1, 10.3), (9.8, 11.1), "#cc8c34"),
    "pear_leaves": Seasons((3.0, 4.0), (9.3, 10.5), (10.0, 11.3), "#b5562e"),
    "fig_leaves": Seasons((3.6, 4.8), (9.3, 10.4), (10.0, 11.1), "#c9b040"),
    # Presque toutes ses feuilles tombent en quelques jours.
    "ginkgo_leaves": Seasons((3.4, 4.5), (9.4, 10.3), (10.4, 10.7), "#e3b62c"),
    "katsura_leaves": Seasons((3.0, 4.1), (8.8, 9.9), (9.5, 10.7), "#dd9a48"),
    "hazel_leaves": Seasons((2.7, 3.9), (9.2, 10.4), (10.0, 11.3), "#c4a53a"),
    "elder_leaves": Seasons((2.2, 3.5), (9.1, 10.2), (9.7, 11.0), "#b3a850"),
    "lilac_leaves": Seasons((2.8, 3.8), (9.4, 10.4), (10.0, 11.2), "#a8a048"),
    "dogwood_leaves": Seasons((3.1, 4.2), (8.8, 10.0), (9.8, 11.1), "#a02c2c"),
    "osier_leaves": Seasons((2.9, 4.0), (9.4, 10.5), (10.0, 11.3), "#cdb448"),
    "white_willow_leaves": Seasons((2.8, 3.9), (9.5, 10.6), (10.1, 11.5), "#c4b870"),
    "poplar_leaves": Seasons((3.2, 4.3), (8.8, 10.0), (9.4, 10.9), "#d9b22e"),
    # Tardif au printemps, il perd ses feuilles tôt, à peine jaunies.
    "ash_leaves": Seasons((3.9, 5.0), (9.0, 9.9), (9.3, 10.5), "#b9ad4c"),
    "grey_willow_leaves": Seasons((2.8, 3.9), (9.4, 10.5), (10.0, 11.3), "#b8a446"),
    "amelanchier_leaves": Seasons((3.0, 4.0), (8.9, 9.9), (9.7, 10.9), "#d0552a"),
    "viburnum_leaves": Seasons((3.1, 4.2), (9.0, 10.2), (9.9, 11.2), "#9c3a34"),
    # Les frondes roussies restent debout jusqu'aux nouvelles.
    "bracken_fronds": Seasons((3.8, 5.2), (8.8, 10.2), (10.2, 11.0), "#9a5a2a", 1),
    # Semi-persistante.
    "bramble_leaves": Seasons((2.8, 4.2), (9.5, 11.0), (10.2, 12.0), "#7d4a32", 0.5),
}


class Ripening(NamedTuple):
    """Changement de couleur, de `color` à celle de l'image, et grossissement s'il y en a un."""

    turn: Months
    color: str
    swell: Months | None = None


class Blooming(NamedTuple):
    """Apparition puis chute. Au-delà de 12, les mois sont ceux de l'année suivante."""

    open: Months
    fade: Months
    # Chatons compris dans les fleurs ; `litter` : pétales, feuilles ou fruits au sol.
    kind: Literal["flowers", "fruits", "litter"] = "flowers"
    ripening: Ripening | None = None


def _fruits(start: float, end: float, unripe: str = "#8fa648") -> Blooming:
    """Fruits visibles de `start` à `end`, d'abord petits et de la couleur `unripe`."""
    length = end - start
    ripening = Ripening(
        (start + 0.25 * length, start + 0.65 * length), unripe, (start, start + 0.5 * length)
    )
    return Blooming((start, start + 0.3), (end - 0.5, end), "fruits", ripening)


# Par image de fleurs, de chatons ou de fruits, sans son extension.
BLOOMING: dict[str, Blooming] = {
    "peach_flowers": Blooming((2.0, 2.4), (2.7, 3.1)),
    "plum_flowers": Blooming((2.6, 3.0), (3.2, 3.6)),
    "mirabelle_flowers": Blooming((2.7, 3.1), (3.3, 3.7)),
    "pear_flowers": Blooming((3.0, 3.4), (3.6, 4.0)),
    "cherry_flowers": Blooming((3.1, 3.5), (3.7, 4.1)),
    "amelanchier_flowers": Blooming((3.0, 3.4), (3.6, 4.0)),
    "lilac_flowers": Blooming((3.6, 4.1), (4.6, 5.0)),
    "azalea_flowers": Blooming((3.2, 3.9), (4.5, 5.0)),
    "broom_flowers": Blooming((4.0, 4.6), (5.4, 6.0)),
    # Quelques fleurs toute l'année ; seul le plus fort de la floraison est représenté.
    "gorse_flowers": Blooming((1.5, 2.8), (4.4, 5.4)),
    "elder_flowers": Blooming((4.6, 5.0), (5.6, 6.0)),
    "dogwood_flowers": Blooming((4.6, 5.0), (5.6, 6.0)),
    "bramble_flowers": Blooming((5.0, 5.6), (6.5, 7.0)),
    "arbutus_flowers": Blooming((9.0, 10.0), (11.2, 12.0)),
    # Viburnum farreri fleurit de novembre à mars.
    "viburnum_flowers": Blooming((10.0, 11.5), (14.0, 15.0)),
    "hazel_catkins": Blooming((0.0, 0.8), (1.7, 2.3)),
    # Argentés, puis jaunes de pollen.
    "willow_catkins": Blooming(
        (2.0, 2.5), (3.4, 4.0), ripening=Ripening((2.6, 3.2), "#c6cac6", (2.0, 2.8))
    ),
    "birch_catkins": Blooming((3.0, 3.3), (3.6, 4.0)),
    "chestnut_catkins": Blooming((5.0, 5.6), (6.4, 7.0)),
    "cherry_fruits": _fruits(5, 7),
    "amelanchier_fruits": _fruits(5, 7, "#b8404a"),
    "peach_fruits": _fruits(6, 9),
    "plum_fruits": _fruits(7, 9),
    "mirabelle_fruits": _fruits(7, 9),
    "bramble_fruits": _fruits(7, 9, "#b03038"),
    "elder_fruits": _fruits(7, 9),
    "hazel_fruits": _fruits(7, 9),
    "pear_fruits": _fruits(7, 10),
    "fig_fruits": _fruits(7, 10),
    "walnut_fruits": _fruits(8, 10),
    "chestnut_fruits": _fruits(8, 10),
    "oak_fruits": _fruits(8, 10),
    "dogwood_fruits": _fruits(8, 10),
    "arbutus_fruits": _fruits(9, 12, "#d8b03c"),
}


def fallen_petals(flowers: Blooming) -> Blooming:
    """Pétales au sol : chacun s'efface deux semaines après sa chute."""
    start, end = flowers.fade
    return Blooming(flowers.fade, (start + 0.5, end + 0.5), "litter")


def fallen_fruits(fruits: Blooming) -> Blooming:
    """Fruits au sol : ils disparaissent entre deux semaines et un mois et demi après."""
    end = fruits.fade[1]
    return Blooming(fruits.fade, (end + 0.5, end + 1.5), "litter")


def fallen_leaves(seasons: Seasons) -> Blooming:
    """Feuilles au sol : à leur couleur d'automne, puis brunes en hiver, disparues fin avril."""
    return Blooming(seasons.fall, (14.0, 16.0), "litter", Ripening((11.0, 13.5), seasons.color))


# Fin de la pousse des plantes caduques, avant les couleurs d'automne.
GROWTH_END = 8.0
# Conifères et autres plantes toujours vertes, ou sans calendrier.
EVERGREEN_GROWTH: Months = (4.0, 7.5)
# Part de la pousse de l'année accomplie à intervalles égaux de sa période : départ lent, plus fort
# de la pousse en mai et juin, puis ralentissement.
GROWTH_CURVE = (0, 0.08, 0.38, 0.7, 0.9, 1)


def growing_months(seasons: Seasons | None) -> Months:
    """Période de pousse : elle commence avec la sortie des feuilles."""
    return (seasons.out[0], GROWTH_END) if seasons else EVERGREEN_GROWTH
