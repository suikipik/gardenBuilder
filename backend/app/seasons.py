"""Calendrier des feuillages caducs : sortie des feuilles, couleur d'automne et chute.

Dates et couleurs indicatives, pour un climat tempéré. Un feuillage absent reste vert toute l'année.
Changer une valeur impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from typing import NamedTuple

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
    "oak_leaves": Seasons((3.4, 4.6), (9.3, 10.8), (10.2, 11.6), "#8a5a2c", 0.25),
    "chestnut_leaves": Seasons((3.5, 4.6), (9.0, 10.3), (9.8, 11.2), "#b8862c"),
    "walnut_leaves": Seasons((3.9, 5.0), (8.8, 9.9), (9.3, 10.6), "#b59a35"),
    "cherry_leaves": Seasons((3.0, 4.0), (9.0, 10.2), (9.7, 11.0), "#c9602a"),
    "plum_leaves": Seasons((2.9, 3.9), (9.0, 10.2), (9.7, 11.0), "#c29a34"),
    "mirabelle_leaves": Seasons((2.9, 3.9), (9.0, 10.2), (9.7, 11.0), "#cfa436"),
    "peach_leaves": Seasons((2.9, 4.0), (9.1, 10.3), (9.8, 11.1), "#cc8c34"),
    "pear_leaves": Seasons((3.0, 4.0), (9.3, 10.5), (10.0, 11.3), "#b5562e"),
    "fig_leaves": Seasons((3.6, 4.8), (9.3, 10.4), (10.0, 11.1), "#c9b040"),
    "ginkgo_leaves": Seasons((3.4, 4.5), (9.4, 10.3), (10.3, 11.2), "#e3b62c"),
    "katsura_leaves": Seasons((3.0, 4.1), (8.8, 9.9), (9.5, 10.7), "#dd9a48"),
    "hazel_leaves": Seasons((2.7, 3.9), (9.2, 10.4), (10.0, 11.3), "#c4a53a"),
    "elder_leaves": Seasons((2.2, 3.5), (9.1, 10.2), (9.7, 11.0), "#b3a850"),
    "lilac_leaves": Seasons((2.8, 3.8), (9.4, 10.4), (10.0, 11.2), "#a8a048"),
    "dogwood_leaves": Seasons((3.1, 4.2), (8.8, 10.0), (9.8, 11.1), "#a02c2c"),
    "osier_leaves": Seasons((2.9, 4.0), (9.4, 10.5), (10.0, 11.3), "#cdb448"),
    "grey_willow_leaves": Seasons((2.8, 3.9), (9.4, 10.5), (10.0, 11.3), "#b8a446"),
    "amelanchier_leaves": Seasons((3.0, 4.0), (8.9, 9.9), (9.7, 10.9), "#d0552a"),
    "viburnum_leaves": Seasons((3.1, 4.2), (9.0, 10.2), (9.9, 11.2), "#9c3a34"),
    # Les frondes roussies restent debout jusqu'aux nouvelles.
    "bracken_fronds": Seasons((3.8, 5.2), (8.8, 10.2), (10.2, 11.0), "#9a5a2a", 1),
    # Semi-persistante.
    "bramble_leaves": Seasons((2.8, 4.2), (9.5, 11.0), (10.2, 12.0), "#7d4a32", 0.5),
}
