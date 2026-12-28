"""Outils communs aux plantes détaillées : branches, tubes de bois et cartes de feuillage.

Repère glTF : y vers le haut, pied de la plante à l'origine, en mètres.
"""

from collections.abc import Callable, Iterator
from math import cos, pi, sin, sqrt
from random import Random
from typing import NamedTuple

from app.assets import Material, Vertex

GOLDEN_RATIO = 0.6180339887
GOLDEN_ANGLE = 2 * pi * GOLDEN_RATIO

# Triangles d'une plante quand rien ne la limite.
FULL_BUDGET = 100_000
# Sous ce budget, le bois a moins de facettes et chaque carte de feuillage est une seule surface.
COARSE_BELOW = 40_000


class Mesh(NamedTuple):
    material: Material
    positions: list[Vertex]
    normals: list[Vertex]
    uvs: list[tuple[float, float]]
    colors: list[Vertex]
    indices: list[int]
    # Point de la branche ou attache de la feuille dont dépend chaque sommet.
    anchors: list[Vertex]
    # Branche de chaque sommet, et sa place le long d'elle, de 0 à 1.
    places: list[tuple[str, float]]


class Branch(NamedTuple):
    path: str
    points: list[Vertex]
    base_radius: float
    tip_radius: float
    segments: int
    # Porte directement des feuilles.
    leafy: bool
    # Branche qui la porte, et place du départ le long d'elle, de 0 à 1.
    parent: str = ""
    start: float = 0
    # Branche provisoire d'un jeune arbre : sa plus grande portée, en part du rayon final de la
    # couronne. Nulle pour une branche qui dure.
    brief_reach: float = 0


class Sprig(NamedTuple):
    origin: Vertex
    direction: Vertex
    # Perpendiculaire à la direction, vers l'extérieur de la couronne.
    normal: Vertex
    # Milieu de la plante, d'où les feuilles se tournent vers l'extérieur.
    center: Vertex
    length: float
    tile: int
    light: float
    # Branche qui le porte, et sa place le long d'elle.
    path: str = ""
    place: float = 0


class CardShape(NamedTuple):
    """Surface portant l'image d'une pousse, attachée en haut de sa case."""

    # Disposition des cases dans l'image.
    columns: int = 2
    rows: int = 2
    # Demi-largeur utile, en part de la case, puis en part de la longueur.
    image_half_width: float = 0.32
    half_width: float = 0.32
    # Part de la case utilisée en longueur : sous 1, la case suivante ne déborde pas.
    image_length: float = 1
    segments: int = 2
    # Retombée du bout, en part de la longueur.
    curl: float = 0.12
    # Lumière reçue à l'attache ; elle est complète au bout.
    base_light: float = 1


def add(a: Vertex, b: Vertex, factor: float = 1) -> Vertex:
    return (a[0] + b[0] * factor, a[1] + b[1] * factor, a[2] + b[2] * factor)


def dot(a: Vertex, b: Vertex) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vertex, b: Vertex) -> Vertex:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(a: Vertex) -> Vertex:
    length = sqrt(dot(a, a)) or 1
    return (a[0] / length, a[1] / length, a[2] / length)


def mix(a: Vertex, b: Vertex, share: float) -> Vertex:
    return tuple(x + (y - x) * share for x, y in zip(a, b, strict=True))


def perpendicular(direction: Vertex, hint: Vertex) -> Vertex:
    """Composante de `hint` perpendiculaire à `direction`."""
    result = add(hint, direction, -dot(hint, direction))
    if dot(result, result) < 1e-6:
        result = cross(direction, (0.6, 0, 0.8) if abs(direction[1]) > 0.8 else (0, 1, 0))
    return unit(result)


def direction_at(azimuth: float, from_vertical: float) -> Vertex:
    return (
        sin(from_vertical) * cos(azimuth),
        cos(from_vertical),
        sin(from_vertical) * sin(azimuth),
    )


def grow(
    start: Vertex,
    direction: Vertex,
    length: float,
    steps: int,
    lift: tuple[float, float],
    wobble: float,
    rng: Random,
) -> list[Vertex]:
    """Trace une branche. `lift` : redressement par mètre, à la base puis au bout."""
    points, step = [start], length / steps
    for index in range(steps):
        bend = lift[0] + (lift[1] - lift[0]) * index / steps
        nudge = (rng.gauss(0, wobble), bend * step, rng.gauss(0, wobble))
        direction = unit(add(direction, nudge))
        points.append(add(points[-1], direction, step))
    return points


def along_at(points: list[Vertex], share: float) -> tuple[Vertex, Vertex]:
    """Point et direction à une fraction de la branche."""
    position = min(share, 0.9999) * (len(points) - 1)
    index = int(position)
    a, b = points[index], points[index + 1]
    return mix(a, b, position - index), unit(add(b, a, -1))


def shares(count: int, start: float) -> Iterator[float]:
    """Répartition régulière dont les premières places ne bougent pas quand `count` augmente."""
    for index in range(count):
        yield start + (1 - start) * ((index + 1) * GOLDEN_RATIO % 1)


def simplified(branches: list[Branch]) -> list[Branch]:
    """Mêmes branches avec moins de facettes, pour les plantes au budget réduit."""
    result = []
    for branch in branches:
        steps = len(branch.points) - 1
        kept = max(1, round(steps / 2.5))
        points = [branch.points[round(index * steps / kept)] for index in range(kept + 1)]
        segments = max(3, round(branch.segments * 0.6))
        result.append(branch._replace(points=points, segments=segments))
    return result


def triangle_count(branches: list[Branch], sprigs: list[Sprig], shape: CardShape) -> int:
    """Triangles que produiront `tubes` et `cards`."""
    wood = sum(2 * branch.segments * (len(branch.points) - 1) for branch in branches)
    return wood + 4 * shape.segments * len(sprigs)


def extent(branches: list[Branch], sprigs: list[Sprig]) -> tuple[float, float]:
    """Hauteur, et diamètre moyen selon les deux axes horizontaux."""
    points = [point for branch in branches for point in branch.points]
    points += [add(s.origin, s.direction, s.length * 0.95) for s in sprigs]
    xs, ys, zs = zip(*points, strict=True)
    return max(ys), (max(xs) - min(xs) + max(zs) - min(zs)) / 2


def tubes(
    material: Material,
    branches: list[Branch],
    bark: Callable[[Branch, Vertex, float], tuple[float, Vertex]],
) -> Mesh:
    """`bark` donne le rayon et la teinte en un point, selon la branche, le point et le rayon."""
    mesh = Mesh(material, [], [], [], [], [], [], [])
    for branch in branches:
        points, count = branch.points, branch.segments
        side = (1.0, 0.0, 0.0)
        travelled = 0.0
        first = len(mesh.positions)
        for index, point in enumerate(points):
            before, after = points[max(0, index - 1)], points[min(len(points) - 1, index + 1)]
            along = unit(add(after, before, -1))
            side = perpendicular(along, side)
            other = cross(along, side)
            share = index / (len(points) - 1)
            radius = branch.base_radius + (branch.tip_radius - branch.base_radius) * share
            if index:
                travelled += sqrt(dot(d := add(point, points[index - 1], -1), d))
            radius, tint = bark(branch, point, radius)
            for step in range(count + 1):
                angle = 2 * pi * step / count
                normal = add(
                    (side[0] * cos(angle), side[1] * cos(angle), side[2] * cos(angle)),
                    other,
                    sin(angle),
                )
                mesh.positions.append(add(point, normal, radius))
                mesh.anchors.append(point)
                mesh.places.append((branch.path, share))
                mesh.normals.append(normal)
                # Proportions de la texture conservées autour de la branche.
                mesh.uvs.append((step / count, travelled / (2 * pi * branch.base_radius)))
                mesh.colors.append(tint)
        for ring in range(len(points) - 1):
            for step in range(count):
                low = first + ring * (count + 1) + step
                high = low + count + 1
                mesh.indices.extend((low, low + 1, high, low + 1, high + 1, high))
    return mesh


def cards(material: Material, sprigs: list[Sprig], shape: CardShape) -> Mesh:
    mesh = Mesh(material, [], [], [], [], [], [], [])
    for sprig in sprigs:
        first = len(mesh.positions)
        across = cross(sprig.direction, sprig.normal)
        left = sprig.tile % shape.columns / shape.columns
        top = sprig.tile // shape.columns / shape.rows
        for row in range(shape.segments + 1):
            down = row / shape.segments
            for column in (-1, 0, 1):
                # Surface pliée le long de la tige et courbée vers le bas.
                position = add(sprig.origin, sprig.direction, down * sprig.length)
                position = add(position, across, column * shape.half_width * sprig.length)
                lift = 0.07 * (1 - abs(column)) - shape.curl * down**2 - 0.05 * abs(column)
                position = add(position, sprig.normal, lift * sprig.length)
                # Normale surtout tournée vers l'extérieur : la plante s'éclaire en volume.
                outward = unit(add(position, sprig.center, -1))
                facing = add(sprig.normal, across, 0.4 * column)
                mesh.positions.append(position)
                mesh.anchors.append(sprig.origin)
                mesh.places.append((sprig.path, sprig.place))
                mesh.normals.append(unit(add(outward, facing, 0.8)))
                u = left + (0.5 + column * shape.image_half_width) / shape.columns
                mesh.uvs.append((u, top + down * shape.image_length / shape.rows))
                light = sprig.light * (shape.base_light + (1 - shape.base_light) * down)
                mesh.colors.append((light,) * 3)
        for row in range(shape.segments):
            for column in range(2):
                a = first + row * 3 + column
                mesh.indices.extend((a, a + 1, a + 3, a + 1, a + 4, a + 3))
    return mesh


def spots(radius: float, spacing: float, rng: Random) -> list[tuple[float, float]]:
    """Pieds répartis dans un disque, du centre vers le bord : les premiers ne bougent pas."""
    count = max(1, round((radius / spacing) ** 2 * pi))
    result = []
    for index in range(count):
        distance = spacing * sqrt(index / pi) + rng.uniform(-0.3, 0.3) * spacing * (index > 0)
        angle = index * GOLDEN_ANGLE + rng.uniform(-0.25, 0.25)
        distance = min(abs(distance), radius)
        result.append((distance * cos(angle), distance * sin(angle)))
    return result


def scaled(mesh: Mesh, across: float, up: float) -> Mesh:
    def stretch(points: list[Vertex]) -> list[Vertex]:
        return [(x * across, y * up, z * across) for x, y, z in points]

    return mesh._replace(positions=stretch(mesh.positions), anchors=stretch(mesh.anchors))


def stretched(branches: list[Branch], across: float, up: float) -> list[Branch]:
    return [
        b._replace(points=[(x * across, y * up, z * across) for x, y, z in b.points])
        for b in branches
    ]


def fitting(
    build: Callable[[float, float], list[Mesh]], height_m: float, crown_diameter_m: float
) -> tuple[list[Mesh], tuple[float, float], tuple[float, float]]:
    """Plante presque ajustée à ses dimensions, taille demandée à `build`, puis échelle restante."""
    height, crown = height_m, crown_diameter_m
    for _ in range(3):
        size = height, crown
        meshes = build(*size)
        xs, ys, zs = zip(*(p for mesh in meshes for p in mesh.positions), strict=True)
        up = height_m / max(ys)
        across = 2 * crown_diameter_m / (max(xs) - min(xs) + max(zs) - min(zs))
        height, crown = height * up, crown * across
    return meshes, size, (across, up)


def fitted(
    build: Callable[[float, float], list[Mesh]], height_m: float, crown_diameter_m: float
) -> list[Mesh]:
    """Ajuste une plante à ses dimensions : presque tout par sa forme, le reste par échelle."""
    meshes, _, (across, up) = fitting(build, height_m, crown_diameter_m)
    return [scaled(mesh, across, up) for mesh in meshes]


class Crown(NamedTuple):
    """Couronne d'un arbre. Les hauteurs sont des parts de celle du tronc."""

    base: float
    top: float
    # Largeur relative, de la base (0) à la cime (1).
    shape: Callable[[float], float]

    def width(self, level: float) -> float:
        rank = (level - self.base) / (self.top - self.base)
        return max(1e-3, self.shape(min(1, max(0, rank))))


class Youth(NamedTuple):
    """Taille au début de la croissance, en part de la taille finale."""

    height: float
    crown: float


class GrowingTree(NamedTuple):
    """Arbre à sa taille finale, avec les branches provisoires de ses jeunes années."""

    meshes: list[Mesh]
    # Le tronc d'abord ; mêmes points que les tubes de bois.
    branches: list[Branch]
    crown: Crown


# Part de la hauteur sur laquelle une branche basse dépérit avant de disparaître.
WITHERING = 0.08


def vigor(level: float, end: float) -> float:
    """Vigueur d'une branche provisoire, nulle quand sa hauteur relative descend à `end`."""
    return min(1, max(0, (level - end) / WITHERING))


def brief_branches(young: Youth, crown: Crown, spacing: float) -> list[tuple[float, float]]:
    """Hauteur et plus grande portée des branches provisoires, en parts des dimensions finales.

    Elles garnissent le bas du jeune arbre, là où l'arbre final a un tronc nu ou des branches
    trop espacées (`spacing`) pour une si petite taille.
    """
    if young.height > 0.97:
        return []
    result = []
    level = crown.base * young.height
    while level < 0.9:
        step = max(level / 8, young.height / 12)
        if level >= crown.base and step >= 0.9 * spacing:
            break
        reach = 0.0
        for index in range(41):
            age = index / 40
            place = level / (young.height + (1 - young.height) * age)
            if place < 1:
                size = young.crown + (1 - young.crown) * age
                alive = vigor(place, max(crown.base, level))
                reach = max(reach, size * crown.width(place) * alive)
        if reach > 0.02:
            result.append((level, reach))
        level += step
    return result
