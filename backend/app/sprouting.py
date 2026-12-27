"""Croissance animée : forme d'aujourd'hui d'une plante construite à sa taille finale.

Les deux formes ont les mêmes sommets : aucun rameau n'apparaît ni ne disparaît pendant la pousse.
Les branches s'allongent, les feuilles gardent leur taille ; une partie naît peu à peu,
sinon une jeune plante aurait autant de feuilles qu'une grande. Fonctions pures et déterministes.
"""

import numpy as np

from app.assets import Vertex
from app.growth import GOLDEN_RATIO, Mesh
from app.models import PlantGrowth

# Couverts dont l'image porte une tige ou une fronde entière : elle grandit avec la plante.
WHOLE_STEMS = {"juncus-effusus-01", "pteridium-aquilinum-01"}
# Écart admis avec les dimensions simulées.
TOLERANCE = 0.01
MIN_MOVE_M = 1e-3


def yearly_progress(growth: PlantGrowth) -> list[float] | None:
    """Avancement de 0 à 1, une valeur par an ; rien si la plante ne grandit plus.

    Hauteur et couronne comblent chaque année la même part de leur écart : un seul avancement
    donne donc les deux.
    """
    sizes = max(growth.height_m, growth.crown_diameter_m, key=lambda size: size[-1] - size[0])
    total = sizes[-1] - sizes[0]
    if total < MIN_MOVE_M:
        return None
    return [(size - sizes[0]) / total for size in sizes]


def _size(points: np.ndarray) -> tuple[float, float]:
    """Hauteur, et diamètre moyen selon les deux axes horizontaux."""
    low, high = points.min(axis=0), points.max(axis=0)
    return high[1], (high[0] - low[0] + high[2] - low[2]) / 2


def _present(anchors: np.ndarray, points: np.ndarray, share: float) -> np.ndarray:
    """Sommets des feuilles déjà sorties, réparties régulièrement dans la plante."""
    # Les sommets d'une feuille se suivent et ont la même attache.
    starts = np.any(np.diff(anchors, axis=0, prepend=np.nan) != 0, axis=1)
    leaf = np.cumsum(starts)
    # Celles du sommet et des bords donnent ses dimensions à la plante, toute sa croissance.
    edges = leaf[np.concatenate((points.argmax(axis=0), points[:, (0, 2)].argmin(axis=0)))]
    return (leaf * GOLDEN_RATIO % 1 < share) | np.isin(leaf, edges)


def today(key: str, meshes: list[Mesh], height_m: float, crown_m: float) -> list[list[Vertex]]:
    """Sommets de la plante ramenée à une taille plus petite, dans le même ordre."""
    anchors = np.concatenate([np.array(mesh.anchors, dtype=float) for mesh in meshes])
    offsets = np.concatenate([np.array(mesh.positions, dtype=float) for mesh in meshes]) - anchors
    # Un bois a des matières opaques, un feuillage des images découpées.
    foliage = np.concatenate(
        [np.full(len(m.positions), m.material.alpha_cutoff is not None) for m in meshes]
    )
    leafy = foliage & (key not in WHOLE_STEMS)
    height, crown = _size(anchors + offsets)

    # Comme dans une scène fixe, le feuillage est à peu près proportionnel à la charpente.
    height_share, crown_share = height_m / height, crown_m / crown
    share = crown_share**2 if key in WHOLE_STEMS else (height_share * crown_share) ** 0.5
    offsets[foliage] *= _present(anchors[foliage], (anchors + offsets)[foliage], share)[:, None]

    leaf = 1.0
    while True:
        up, across = height_m / height, crown_m / crown
        for _ in range(12):
            # Le bois s'affine avec la hauteur ; une tige entière raccourcit aussi.
            slim = min(1, up)
            wide = np.where(leafy, leaf, slim * leaf if key in WHOLE_STEMS else slim)
            tall = np.where(leafy, leaf, slim)
            around = np.stack((wide, tall, wide), axis=1)
            points = anchors * (across, up, across) + offsets * around
            top, width = _size(points)
            if abs(top / height_m - 1) < TOLERANCE and abs(width / crown_m - 1) < TOLERANCE:
                break
            up, across = up * height_m / top, across * crown_m / width
        else:
            # Des feuilles entières dépasseraient d'une si petite plante : elles rapetissent.
            leaf *= 0.8
            if leaf > 0.05:
                continue
        break
    ends = np.cumsum([len(mesh.positions) for mesh in meshes])[:-1]
    return [part.tolist() for part in np.split(points, ends)]
