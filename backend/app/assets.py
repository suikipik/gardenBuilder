"""Catalogue des modèles 3D : matériaux et formes simples.

Une forme simple est une surface de révolution dans un volume unité : 1 m de haut, 1 m de
diamètre, posée en y = 0. Les plantes détaillées et le choix du modèle sont dans `app.plants`.
Changer une forme ou une couleur impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from math import cos, pi, sin
from typing import Literal, NamedTuple

from app.seasons import Blooming, Seasons

ASSET_CATALOG_VERSION = "0.10.0"
SEGMENTS = 10

Vertex = tuple[float, float, float]


class Falling(NamedTuple):
    """Façon de tomber d'une feuille, d'un pétale ou d'un fruit, jouée par le viewer."""

    # Ce qui se détache de la plante.
    source: Literal["leaves", "flowers", "fruits"]
    # Côté de la case d'un élément seul.
    size_m: float
    # Au plus fort de la chute, par mètre carré de tapis.
    per_m2_s: float
    # Vitesse de descente ; sans elle, chute libre.
    speed_m_s: float | None = None
    # Balancement de part et d'autre de la descente.
    sway_m: float = 0
    sway_hz: float = 0
    # Tours autour de la verticale, puis autour de la nervure.
    spin_hz: float = 0
    roll_hz: float = 0
    # Plus grande inclinaison.
    tilt_rad: float = 0


class Material(NamedTuple):
    """Matière d'une plante détaillée. Images de `app/textures/` ou dessinées par `app.foliage`."""

    name: str
    # Sans image, la teinte des sommets suffit.
    color_image: str | None = None
    normal_image: str | None = None
    roughness_image: str | None = None
    roughness: float = 1
    # Sous cette opacité, un point de l'image est découpé.
    alpha_cutoff: float | None = None
    double_sided: bool = False
    # Sans calendrier, la matière garde le même aspect toute l'année.
    seasons: Seasons | None = None
    # Fleurs, fruits et tapis au sol ne se voient que pendant leur saison.
    blooming: Blooming | None = None
    # Pour un tapis au sol : comment tombe ce qui le forme.
    falling: Falling | None = None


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
