"""Arbres détaillés, construits aux dimensions réelles. Fonction pure et déterministe.

Repère glTF : y vers le haut, pied du tronc à l'origine, en mètres. Une branche tire son hasard de
la graine et de sa place dans l'arbre : quand la plante grandit, elle garde la même charpente.
Changer un paramètre ou une forme impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from collections.abc import Iterator
from math import cos, hypot, pi, radians, sin, sqrt
from random import Random
from typing import NamedTuple

from app.assets import Material, Vertex

GOLDEN_RATIO = 0.6180339887
GOLDEN_ANGLE = 2 * pi * GOLDEN_RATIO
# Au-delà, les rameaux feuillés sont plus espacés et un peu plus grands : le fichier reste borné.
MAX_SPRIGS = 7000


class TreeModel(NamedTuple):
    bark: Material
    leaves: Material
    # Rayon du tronc à la base, en part de la hauteur.
    trunk_radius_ratio: float
    # Hauteur des premières branches, en part de la hauteur.
    crown_base_ratio: float
    primary_count: int
    # Angle des branches avec la verticale, en bas puis en haut de la couronne.
    primary_angles_deg: tuple[float, float]
    secondary_spacing_m: float
    twig_spacing_m: float
    twig_length_m: tuple[float, float]
    # Tendance des rameaux à pendre, par mètre.
    twig_droop_per_m: float
    sprig_spacing_m: float
    # Longueur d'un rameau feuillé, constante quel que soit l'âge de l'arbre.
    sprig_length_m: float
    # Teintes multipliées à l'écorce : tronc, pied du tronc, rameaux fins.
    trunk_tint: Vertex
    base_tint: Vertex
    twig_tint: Vertex


BIRCH = TreeModel(
    bark=Material(
        name="birch-bark",
        color_image="birch_bark_color.jpg",
        normal_image="birch_bark_normal.jpg",
        roughness_image="birch_bark_roughness.jpg",
    ),
    leaves=Material(
        name="birch-leaves",
        color_image="birch_leaves.png",
        roughness=0.7,
        alpha_cutoff=0.4,
        double_sided=True,
    ),
    trunk_radius_ratio=0.0095,
    crown_base_ratio=0.2,
    primary_count=46,
    primary_angles_deg=(62, 28),
    secondary_spacing_m=0.2,
    twig_spacing_m=0.2,
    twig_length_m=(0.35, 0.95),
    twig_droop_per_m=3.2,
    sprig_spacing_m=0.115,
    sprig_length_m=0.3,
    trunk_tint=(1, 1, 1),
    base_tint=(0.16, 0.14, 0.13),
    twig_tint=(0.16, 0.09, 0.07),
)

TREES = {"betula-pendula-01": BIRCH}


class Mesh(NamedTuple):
    material: Material
    positions: list[Vertex]
    normals: list[Vertex]
    uvs: list[tuple[float, float]]
    colors: list[Vertex]
    indices: list[int]


class _Branch(NamedTuple):
    path: str
    points: list[Vertex]
    base_radius: float
    tip_radius: float
    segments: int
    # Porte directement des feuilles.
    leafy: bool


class _Sprig(NamedTuple):
    origin: Vertex
    direction: Vertex
    # Perpendiculaire à la direction, vers l'extérieur de la couronne.
    normal: Vertex
    length: float
    tile: int
    light: float


def _add(a: Vertex, b: Vertex, factor: float = 1) -> Vertex:
    return (a[0] + b[0] * factor, a[1] + b[1] * factor, a[2] + b[2] * factor)


def _dot(a: Vertex, b: Vertex) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vertex, b: Vertex) -> Vertex:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a: Vertex) -> Vertex:
    length = sqrt(_dot(a, a)) or 1
    return (a[0] / length, a[1] / length, a[2] / length)


def _mix(a: Vertex, b: Vertex, share: float) -> Vertex:
    return tuple(x + (y - x) * share for x, y in zip(a, b, strict=True))


def _perpendicular(direction: Vertex, hint: Vertex) -> Vertex:
    """Composante de `hint` perpendiculaire à `direction`."""
    result = _add(hint, direction, -_dot(hint, direction))
    if _dot(result, result) < 1e-6:
        result = _cross(direction, (0.6, 0, 0.8) if abs(direction[1]) > 0.8 else (0, 1, 0))
    return _unit(result)


def _direction(azimuth: float, from_vertical: float) -> Vertex:
    return (
        sin(from_vertical) * cos(azimuth),
        cos(from_vertical),
        sin(from_vertical) * sin(azimuth),
    )


def _grow(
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
        direction = _unit(_add(direction, nudge))
        points.append(_add(points[-1], direction, step))
    return points


def _along(points: list[Vertex], share: float) -> tuple[Vertex, Vertex]:
    """Point et direction à une fraction de la branche."""
    position = min(share, 0.9999) * (len(points) - 1)
    index = int(position)
    a, b = points[index], points[index + 1]
    return _mix(a, b, position - index), _unit(_add(b, a, -1))


def _shares(count: int, start: float) -> Iterator[float]:
    """Répartition régulière dont les premières places ne bougent pas quand `count` augmente."""
    for index in range(count):
        yield start + (1 - start) * ((index + 1) * GOLDEN_RATIO % 1)


def _crown_profile(share: float) -> float:
    """Largeur relative de la couronne, de sa base (0) à la cime (1)."""
    if share < 0.3:
        return 0.72 + 0.28 * share / 0.3
    return ((1 - share) / 0.7) ** 0.8


def _skeleton(
    model: TreeModel, seed: str, height: float, crown: float, spread: float
) -> list[_Branch]:
    """`spread` élargit l'espacement des rameaux des très grands arbres."""
    rng = Random(f"{seed}/trunk")
    trunk_radius = model.trunk_radius_ratio * height
    phase, sway = rng.uniform(0, 2 * pi), 0.006 * height
    trunk = [
        (
            sway * (sin(phase + 5 * t) - sin(phase)),
            height * t,
            sway * (cos(phase * 2 + 4 * t) - cos(phase * 2)),
        )
        for t in (index / 24 for index in range(25))
    ]
    branches = [_Branch("trunk", trunk, trunk_radius, 0.004, 14, False)]

    def twigs(parent: _Branch, start: float) -> None:
        points = parent.points
        length = (len(points) - 1) * sqrt(_dot(d := _add(points[1], points[0], -1), d))
        count = max(2, round(length * (1 - start) / (model.twig_spacing_m * spread)))
        for index, share in enumerate(_shares(count, start)):
            path = f"{parent.path}/t{index}"
            rng = Random(f"{seed}/{path}")
            origin, along = _along(points, share)
            aside = _direction(rng.uniform(0, 2 * pi), rng.uniform(1, 2.2))
            twig_length = rng.uniform(*model.twig_length_m) * min(1.4, 0.5 + height / 16)
            # Un rameau ne traîne pas au sol.
            twig_length = min(twig_length, max(0.15, origin[1] - 0.06 * height))
            line = _grow(
                origin,
                _unit(_add(along, aside, 0.8)),
                twig_length,
                4,
                (-model.twig_droop_per_m * 0.6, -model.twig_droop_per_m * 1.4),
                0.05,
                rng,
            )
            branches.append(_Branch(path, line, 0.004, 0.0015, 3, True))

    for index in range(model.primary_count):
        path = f"p{index}"
        rng = Random(f"{seed}/{path}")
        rank = ((index + 0.5) / model.primary_count) ** 0.9
        level = model.crown_base_ratio + (0.97 - model.crown_base_ratio) * rank
        origin, _ = _along(trunk, level)
        low, high = model.primary_angles_deg
        tilt = radians(low + (high - low) * rank + rng.uniform(-7, 7))
        reach = crown / 2 * _crown_profile(rank) * rng.uniform(0.82, 1.05)
        length = max(0.25, reach / sin(tilt) * 0.95)
        azimuth = index * GOLDEN_ANGLE + rng.uniform(-0.35, 0.35)
        # Dressée à la base, la branche s'arque au bout sous son poids.
        line = _grow(
            origin, _direction(azimuth, tilt), length, 9, (0.3 / length, -1.1 / length), 0.035, rng
        )
        radius = min(0.4 * trunk_radius * (1 - level) + 0.006, 0.02 * length + 0.004)
        primary = _Branch(path, line, radius, 0.004, 6, False)
        branches.append(primary)
        count = max(2, round(length * 0.8 / (model.secondary_spacing_m * spread)))
        for child, share in enumerate(_shares(count, 0.2)):
            child_path = f"{path}/s{child}"
            rng = Random(f"{seed}/{child_path}")
            origin, along = _along(line, share)
            side = _unit(_cross(along, (0, 1, 0)))
            turn = (1 if child % 2 else -1) * rng.uniform(0.5, 1.1)
            direction = _unit(_add(_add(along, side, turn), (0, 1, 0), rng.uniform(-0.1, 0.5)))
            child_length = max(0.2, length * rng.uniform(0.3, 0.5) * (1.1 - 0.7 * share))
            points = _grow(
                origin,
                direction,
                child_length,
                5,
                (0.1 / child_length, -0.9 / child_length),
                0.05,
                rng,
            )
            secondary = _Branch(child_path, points, radius * 0.4 * (1.2 - share), 0.003, 4, False)
            branches.append(secondary)
            twigs(secondary, 0.25)
        twigs(primary, 0.55)
    return branches


def _sprigs(
    model: TreeModel, seed: str, branches: list[_Branch], height: float, crown: float, spread: float
) -> list[_Sprig]:
    center = (0, height * (model.crown_base_ratio + 1) / 2 * 0.9, 0)
    sprigs = []
    for branch in branches:
        if not branch.leafy:
            continue
        rng = Random(f"{seed}/{branch.path}/leaves")
        length = sum(
            sqrt(_dot(d := _add(b, a, -1), d))
            for a, b in zip(branch.points, branch.points[1:], strict=False)
        )
        count = max(1, round(length / model.sprig_spacing_m))
        for index in range(count):
            origin, along = _along(branch.points, (index + 1) / count)
            aside = _direction(rng.uniform(0, 2 * pi), rng.uniform(0.8, 2.4))
            direction = _unit(_add(_add(along, aside, 0.75), (0, -0.35, 0)))
            outward = _unit(_add(origin, center, -1))
            jitter = _direction(rng.uniform(0, 2 * pi), rng.uniform(0, pi))
            normal = _perpendicular(direction, _add(outward, jitter, 0.9))
            if _dot(normal, outward) < 0:
                normal = (-normal[0], -normal[1], -normal[2])
            # Le feuillage intérieur reçoit moins de lumière.
            depth = hypot(
                hypot(origin[0], origin[2]) / (crown / 2),
                (origin[1] - center[1]) / (height - center[1]),
            )
            light = (0.52 + 0.48 * min(1, depth) ** 1.5) * rng.uniform(0.85, 1.12)
            sprigs.append(
                _Sprig(
                    origin,
                    direction,
                    normal,
                    model.sprig_length_m * spread * rng.uniform(0.8, 1.15),
                    rng.randrange(4),
                    min(1, light),
                )
            )
    return sprigs


def _extent(branches: list[_Branch], sprigs: list[_Sprig]) -> tuple[float, float]:
    """Hauteur, et diamètre moyen selon les deux axes horizontaux."""
    points = [point for branch in branches for point in branch.points]
    points += [_add(s.origin, s.direction, s.length * 0.95) for s in sprigs]
    xs, ys, zs = zip(*points, strict=True)
    return max(ys), (max(xs) - min(xs) + max(zs) - min(zs)) / 2


def _scaled(branches: list[_Branch], across: float, up: float) -> list[_Branch]:
    return [
        b._replace(points=[(x * across, y * up, z * across) for x, y, z in b.points])
        for b in branches
    ]


def _wood_mesh(model: TreeModel, branches: list[_Branch], height: float) -> Mesh:
    mesh = Mesh(model.bark, [], [], [], [], [])
    for branch in branches:
        points, count = branch.points, branch.segments
        trunk = branch.path == "trunk"
        side = (1.0, 0.0, 0.0)
        travelled = 0.0
        first = len(mesh.positions)
        for index, point in enumerate(points):
            before, after = points[max(0, index - 1)], points[min(len(points) - 1, index + 1)]
            along = _unit(_add(after, before, -1))
            side = _perpendicular(along, side)
            other = _cross(along, side)
            share = index / (len(points) - 1)
            radius = branch.base_radius + (branch.tip_radius - branch.base_radius) * share
            if index:
                travelled += sqrt(_dot(d := _add(point, points[index - 1], -1), d))
            # Les rameaux fins sont bruns, l'écorce blanche vient avec l'épaisseur.
            tint = _mix(model.twig_tint, model.trunk_tint, min(1, max(0, (radius - 0.008) / 0.014)))
            if trunk:
                # Pied évasé, à l'écorce sombre et crevassée.
                foot = max(0, 1 - point[1] / (0.09 * height))
                radius *= 1 + 0.45 * foot**2
                tint = _mix(tint, model.base_tint, min(1, foot * 1.1))
            for step in range(count + 1):
                angle = 2 * pi * step / count
                normal = _add(
                    (side[0] * cos(angle), side[1] * cos(angle), side[2] * cos(angle)),
                    other,
                    sin(angle),
                )
                mesh.positions.append(_add(point, normal, radius))
                mesh.normals.append(normal)
                # Proportions de la texture conservées autour du tronc.
                mesh.uvs.append((step / count, travelled / (2 * pi * branch.base_radius)))
                mesh.colors.append(tint)
        for ring in range(len(points) - 1):
            for step in range(count):
                low = first + ring * (count + 1) + step
                high = low + count + 1
                mesh.indices.extend((low, low + 1, high, low + 1, high + 1, high))
    return mesh


def _leaf_mesh(model: TreeModel, sprigs: list[_Sprig], height: float) -> Mesh:
    mesh = Mesh(model.leaves, [], [], [], [], [])
    center = (0, height * 0.45, 0)
    for sprig in sprigs:
        first = len(mesh.positions)
        across = _cross(sprig.direction, sprig.normal)
        left, top = sprig.tile % 2 / 2, sprig.tile // 2 / 2
        for row in range(3):
            down = row / 2
            for column in (-1, 0, 1):
                # Surface pliée le long de la tige et courbée vers le bas.
                position = _add(sprig.origin, sprig.direction, down * sprig.length)
                position = _add(position, across, column * 0.32 * sprig.length)
                lift = 0.07 * (1 - abs(column)) - 0.12 * down**2 - 0.05 * abs(column)
                position = _add(position, sprig.normal, lift * sprig.length)
                # Normale surtout tournée vers l'extérieur : le houppier s'éclaire en volume.
                outward = _unit(_add(position, center, -1))
                facing = _add(sprig.normal, across, 0.4 * column)
                mesh.positions.append(position)
                mesh.normals.append(_unit(_add(outward, facing, 0.8)))
                mesh.uvs.append((left + 0.25 + column * 0.16, top + down / 2))
                mesh.colors.append((sprig.light,) * 3)
        for row in range(2):
            for column in range(2):
                a = first + row * 3 + column
                mesh.indices.extend((a, a + 1, a + 3, a + 1, a + 4, a + 3))
    return mesh


def build_tree(model: TreeModel, seed: str, height_m: float, crown_diameter_m: float) -> list[Mesh]:
    """Bois puis feuillage, dont l'ensemble atteint la hauteur et la couronne demandées."""
    size = height_m, crown_diameter_m
    spread = 1.0
    base = _skeleton(model, seed, *size, spread)
    while (count := len(_sprigs(model, seed, base, *size, spread))) > MAX_SPRIGS:
        # Espacer les rameaux agit sur deux niveaux de branches, donc à peu près au carré.
        spread *= max(1.03, sqrt(count / MAX_SPRIGS))
        base = _skeleton(model, seed, *size, spread)
    across = up = 1.0
    # Les feuilles dépassent des rameaux sans changer de taille : on ajuste par approches.
    for _ in range(5):
        branches = _scaled(base, across, up)
        sprigs = _sprigs(model, seed, branches, *size, spread)
        height, crown = _extent(branches, sprigs)
        across *= crown_diameter_m / crown
        up *= height_m / height
    return [_wood_mesh(model, branches, height_m), _leaf_mesh(model, sprigs, height_m)]
