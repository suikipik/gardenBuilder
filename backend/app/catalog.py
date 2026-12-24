"""Mini-catalogue du POC. Les dimensions sont des valeurs de départ indicatives."""

from typing import Literal

from pydantic import BaseModel


class Species(BaseModel):
    id: str
    name: str
    latin_name: str | None = None
    kind: Literal["tree", "shrub", "groundcover"]
    default_height_m: float
    default_crown_diameter_m: float


def _species(id: str, name: str, latin: str | None, kind: str, height: float, crown: float):
    return Species(
        id=id,
        name=name,
        latin_name=latin,
        kind=kind,
        default_height_m=height,
        default_crown_diameter_m=crown,
    )


CATALOG = [
    _species("quercus-robur", "Chêne pédonculé", "Quercus robur", "tree", 10, 7),
    _species("betula-pendula", "Bouleau verruqueux", "Betula pendula", "tree", 8, 4),
    _species("alnus-glutinosa", "Aulne glutineux", "Alnus glutinosa", "tree", 8, 4),
    _species("salix-alba", "Saule blanc", "Salix alba", "tree", 9, 6),
    _species("conifer-unknown", "Conifère à identifier", None, "tree", 15, 5),
    _species("tree-unknown", "Arbre à identifier", None, "tree", 6, 4),
    _species("cytisus-scoparius", "Genêt à balais", "Cytisus scoparius", "shrub", 1.8, 1.5),
    _species("corylus-avellana", "Noisetier", "Corylus avellana", "shrub", 3, 3),
    _species("salix-cinerea", "Saule cendré", "Salix cinerea", "shrub", 3, 3),
    _species("shrub-unknown", "Arbuste à identifier", None, "shrub", 1.5, 1.5),
    _species("juncus-effusus", "Jonc diffus", "Juncus effusus", "groundcover", 0.8, 3),
    _species("rubus-fruticosus", "Ronce", "Rubus fruticosus", "groundcover", 1.2, 4),
    _species("pteridium-aquilinum", "Fougère aigle", "Pteridium aquilinum", "groundcover", 1.2, 4),
    _species("groundcover-unknown", "Couvert à identifier", None, "groundcover", 0.4, 3),
]

SPECIES = {species.id: species for species in CATALOG}
