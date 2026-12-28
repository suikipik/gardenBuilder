"""Catalogue des modèles 3D : modèle de chaque espèce, matériaux et formes simples.

Une forme simple est une surface de révolution dans un volume unité : 1 m de haut, 1 m de
diamètre, posée en y = 0. Les plantes détaillées sont dans `app.plants`.
Changer une forme ou une couleur impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from math import cos, pi, sin
from typing import NamedTuple

from app.catalog import SPECIES

ASSET_CATALOG_VERSION = "0.3.0"
SEGMENTS = 10

Vertex = tuple[float, float, float]


class Material(NamedTuple):
    """Matière d'une plante détaillée. Les images sont dans `app/textures/`."""

    name: str
    # Sans image, la teinte des sommets suffit.
    color_image: str | None = None
    normal_image: str | None = None
    roughness_image: str | None = None
    roughness: float = 1
    # Sous cette opacité, un point de l'image est découpé.
    alpha_cutoff: float | None = None
    double_sided: bool = False


class Part(NamedTuple):
    color: str
    # Rayon et hauteur, de bas en haut.
    profile: tuple[tuple[float, float], ...]


def _ellipsoid(bottom: float, top: float, start_deg: int = -90) -> tuple[tuple[float, float], ...]:
    """Ellipsoïde de rayon 0,5 ; `start_deg` à 0 n'en garde que la moitié haute."""
    center = bottom if start_deg == 0 else (bottom + top) / 2
    steps = range(start_deg, 91, 30)
    return tuple(
        (
            0 if abs(degrees) == 90 else 0.5 * cos(degrees * pi / 180),
            center + (top - center) * sin(degrees * pi / 180),
        )
        for degrees in steps
    )


ASSETS: dict[str, tuple[Part, ...]] = {
    "tree-proxy-01": (
        Part("#7a5a3c", ((0.05, 0), (0.035, 0.5))),
        Part("#3f8a4a", _ellipsoid(0.25, 1)),
    ),
    "conifer-proxy-01": (
        Part("#6b4c33", ((0.05, 0), (0.05, 0.15))),
        Part("#1f5a3a", ((0, 0.1), (0.5, 0.1), (0, 1))),
    ),
    "shrub-proxy-01": (Part("#8c9a3a", _ellipsoid(0, 1, start_deg=0)),),
    "groundcover-proxy-01": (Part("#b3a032", ((0.5, 0), (0.47, 0.7), (0.3, 1), (0, 0.9))),),
}

_BY_SPECIES = {
    "betula-pendula": "betula-pendula-01",
    "cytisus-scoparius": "cytisus-scoparius-01",
    "juncus-effusus": "juncus-effusus-01",
    "pteridium-aquilinum": "pteridium-aquilinum-01",
    "rubus-fruticosus": "rubus-fruticosus-01",
    "salix-cinerea": "salix-cinerea-01",
    "conifer-unknown": "conifer-proxy-01",
    "cryptomeria-japonica": "conifer-proxy-01",
}


def asset_key(species_id: str) -> str:
    return _BY_SPECIES.get(species_id, f"{SPECIES[species_id].kind}-proxy-01")


def revolve(profile: tuple[tuple[float, float], ...]) -> tuple[list[Vertex], list[int]]:
    """Fait tourner un profil autour de l'axe vertical. Les faces regardent vers l'extérieur."""
    vertices: list[Vertex] = []
    for radius, y in profile:
        for step in range(SEGMENTS):
            angle = 2 * pi * step / SEGMENTS
            vertices.append((radius * cos(angle), y, radius * sin(angle)))
    indices: list[int] = []
    for ring in range(len(profile) - 1):
        for step in range(SEGMENTS):
            low, low_next = (ring * SEGMENTS + s % SEGMENTS for s in (step, step + 1))
            high, high_next = low + SEGMENTS, low_next + SEGMENTS
            # Un rayon nul réduit l'anneau à un point : un des deux triangles disparaît.
            if profile[ring][0] > 0:
                indices += (low, high, low_next)
            if profile[ring + 1][0] > 0:
                indices += (high, high_next, low_next)
    return vertices, indices
