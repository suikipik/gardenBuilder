"""Mini-catalogue du POC. Dimensions et croissances sont indicatives.

Modifier les valeurs de croissance change les résultats : incrémenter alors `ENGINE_VERSION`.
"""

from typing import Literal

from pydantic import BaseModel


class Species(BaseModel):
    id: str
    name: str
    latin_name: str | None = None
    kind: Literal["tree", "shrub", "groundcover"]
    default_height_m: float
    default_crown_diameter_m: float
    # Dimensions vers lesquelles la plante tend.
    mature_height_m: float
    mature_crown_diameter_m: float
    # Part de l'écart restant avec ces dimensions comblée chaque année, entre 0 et 1.
    growth_rate_per_year: float


def _species(
    id: str,
    name: str,
    latin: str | None,
    kind: str,
    default: tuple[float, float],
    mature: tuple[float, float],
    growth_rate: float,
) -> Species:
    """`default` et `mature` : hauteur puis diamètre de couronne, en mètres."""
    return Species(
        id=id,
        name=name,
        latin_name=latin,
        kind=kind,
        default_height_m=default[0],
        default_crown_diameter_m=default[1],
        mature_height_m=mature[0],
        mature_crown_diameter_m=mature[1],
        growth_rate_per_year=growth_rate,
    )


CATALOG = [
    _species("quercus-robur", "Chêne pédonculé", "Quercus robur", "tree", (10, 7), (25, 18), 0.02),
    _species("castanea-sativa", "Châtaignier", "Castanea sativa", "tree", (8, 5), (25, 15), 0.04),
    _species(
        "betula-pendula", "Bouleau verruqueux", "Betula pendula", "tree", (8, 4), (20, 8), 0.05
    ),
    _species(
        "alnus-glutinosa", "Aulne glutineux", "Alnus glutinosa", "tree", (8, 4), (20, 8), 0.05
    ),
    _species("salix-alba", "Saule blanc", "Salix alba", "tree", (9, 6), (20, 14), 0.06),
    _species("conifer-unknown", "Conifère à identifier", None, "tree", (15, 5), (25, 8), 0.04),
    _species("tree-unknown", "Arbre à identifier", None, "tree", (6, 4), (15, 8), 0.04),
    _species(
        "cytisus-scoparius",
        "Genêt à balais",
        "Cytisus scoparius",
        "shrub",
        (1.8, 1.5),
        (2.5, 2),
        0.2,
    ),
    _species("corylus-avellana", "Noisetier", "Corylus avellana", "shrub", (3, 3), (5, 5), 0.12),
    _species("salix-cinerea", "Saule cendré", "Salix cinerea", "shrub", (3, 3), (5, 5), 0.12),
    _species("shrub-unknown", "Arbuste à identifier", None, "shrub", (1.5, 1.5), (2.5, 2.5), 0.12),
    _species(
        "juncus-effusus", "Jonc diffus", "Juncus effusus", "groundcover", (0.8, 3), (1, 4), 0.1
    ),
    _species(
        "rubus-fruticosus", "Ronce", "Rubus fruticosus", "groundcover", (1.2, 4), (2, 8), 0.12
    ),
    _species(
        "pteridium-aquilinum",
        "Fougère aigle",
        "Pteridium aquilinum",
        "groundcover",
        (1.2, 4),
        (1.5, 8),
        0.1,
    ),
    _species(
        "groundcover-unknown", "Couvert à identifier", None, "groundcover", (0.4, 3), (0.5, 4), 0.1
    ),
]

SPECIES = {species.id: species for species in CATALOG}
