"""Arbres détaillés, construits aux dimensions réelles. Fonction pure et déterministe.

Repère glTF : y vers le haut, pied du tronc à l'origine, en mètres. Une branche tire son hasard de
la graine et de sa place dans l'arbre : quand la plante grandit, elle garde la même charpente.
Changer un paramètre ou une forme impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from collections.abc import Callable
from math import cos, hypot, pi, radians, sin, sqrt
from random import Random
from typing import NamedTuple

from app.assets import Material, Vertex
from app.growth import (
    COARSE_BELOW,
    GOLDEN_ANGLE,
    Branch,
    CardShape,
    Mesh,
    Sprig,
    add,
    along_at,
    cards,
    cross,
    direction_at,
    dot,
    extent,
    grow,
    mix,
    perpendicular,
    scaled,
    shares,
    simplified,
    triangle_count,
    tubes,
    unit,
)

# Au-delà, les rameaux feuillés sont plus espacés et un peu plus grands : le fichier reste borné.
MAX_SPRIGS = 7000
MAX_SPREAD = 4
MIN_HEIGHT_M = 2


def _birch_crown(share: float) -> float:
    """Largeur relative de la couronne, de sa base (0) à la cime (1)."""
    if share < 0.3:
        return 0.72 + 0.28 * share / 0.3
    return ((1 - share) / 0.7) ** 0.8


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
    crown_shape: Callable[[float], float] = _birch_crown
    # Redressement des branches, à la base puis au bout.
    primary_lift: tuple[float, float] = (0.3, -1.1)
    # Tendance des feuilles à se dresser ; négative, elles pendent.
    sprig_rise: float = -0.35
    card: CardShape = CardShape()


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


def _skeleton(
    model: TreeModel, seed: str, height: float, crown: float, primaries: int, spread: float
) -> list[Branch]:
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
    branches = [Branch("trunk", trunk, trunk_radius, 0.004, 14, False)]

    def twigs(parent: Branch, start: float) -> None:
        points = parent.points
        length = (len(points) - 1) * sqrt(dot(d := add(points[1], points[0], -1), d))
        count = max(2, round(length * (1 - start) / (model.twig_spacing_m * spread)))
        for index, share in enumerate(shares(count, start)):
            path = f"{parent.path}/t{index}"
            rng = Random(f"{seed}/{path}")
            origin, along = along_at(points, share)
            aside = direction_at(rng.uniform(0, 2 * pi), rng.uniform(1, 2.2))
            twig_length = rng.uniform(*model.twig_length_m) * min(1.4, 0.5 + height / 16)
            # Un rameau ne traîne pas au sol.
            twig_length = min(twig_length, max(0.15, origin[1] - 0.06 * height))
            line = grow(
                origin,
                unit(add(along, aside, 0.8)),
                twig_length,
                4,
                (-model.twig_droop_per_m * 0.6, -model.twig_droop_per_m * 1.4),
                0.05,
                rng,
            )
            branches.append(Branch(path, line, 0.004, 0.0015, 3, True))

    for index in range(primaries):
        path = f"p{index}"
        rng = Random(f"{seed}/{path}")
        rank = ((index + 0.5) / primaries) ** 0.9
        level = model.crown_base_ratio + (0.97 - model.crown_base_ratio) * rank
        origin, _ = along_at(trunk, level)
        low, high = model.primary_angles_deg
        tilt = radians(low + (high - low) * rank + rng.uniform(-7, 7))
        reach = crown / 2 * model.crown_shape(rank) * rng.uniform(0.82, 1.05)
        length = max(0.25, reach / sin(tilt) * 0.95)
        azimuth = index * GOLDEN_ANGLE + rng.uniform(-0.35, 0.35)
        # Dressée à la base, une branche souple s'arque au bout sous son poids.
        lift = model.primary_lift
        line = grow(
            origin,
            direction_at(azimuth, tilt),
            length,
            9,
            (lift[0] / length, lift[1] / length),
            0.035,
            rng,
        )
        radius = min(0.4 * trunk_radius * (1 - level) + 0.006, 0.02 * length + 0.004)
        primary = Branch(path, line, radius, 0.004, 6, False)
        branches.append(primary)
        count = max(2, round(length * 0.8 / (model.secondary_spacing_m * spread)))
        for child, share in enumerate(shares(count, 0.2)):
            child_path = f"{path}/s{child}"
            rng = Random(f"{seed}/{child_path}")
            origin, along = along_at(line, share)
            side = unit(cross(along, (0, 1, 0)))
            turn = (1 if child % 2 else -1) * rng.uniform(0.5, 1.1)
            direction = unit(add(add(along, side, turn), (0, 1, 0), rng.uniform(-0.1, 0.5)))
            child_length = max(0.2, length * rng.uniform(0.3, 0.5) * (1.1 - 0.7 * share))
            points = grow(
                origin,
                direction,
                child_length,
                5,
                (0.1 / child_length, -0.9 / child_length),
                0.05,
                rng,
            )
            secondary = Branch(child_path, points, radius * 0.4 * (1.2 - share), 0.003, 4, False)
            branches.append(secondary)
            twigs(secondary, 0.25)
        twigs(primary, 0.55)
    return branches


def _sprigs(
    model: TreeModel, seed: str, branches: list[Branch], height: float, crown: float, spread: float
) -> list[Sprig]:
    center = (0, height * (model.crown_base_ratio + 1) / 2 * 0.9, 0)
    # Sur un jeune plant étroit, les rameaux feuillés restent plus petits que la couronne.
    leafy_length = min(model.sprig_length_m * spread, 0.25 * crown)
    sprigs = []
    for branch in branches:
        if not branch.leafy:
            continue
        rng = Random(f"{seed}/{branch.path}/leaves")
        length = sum(
            sqrt(dot(d := add(b, a, -1), d))
            for a, b in zip(branch.points, branch.points[1:], strict=False)
        )
        count = max(1, round(length / model.sprig_spacing_m))
        for index in range(count):
            origin, along = along_at(branch.points, (index + 1) / count)
            aside = direction_at(rng.uniform(0, 2 * pi), rng.uniform(0.8, 2.4))
            direction = unit(add(add(along, aside, 0.75), (0, model.sprig_rise, 0)))
            outward = unit(add(origin, center, -1))
            jitter = direction_at(rng.uniform(0, 2 * pi), rng.uniform(0, pi))
            normal = perpendicular(direction, add(outward, jitter, 0.9))
            if dot(normal, outward) < 0:
                normal = (-normal[0], -normal[1], -normal[2])
            # Le feuillage intérieur reçoit moins de lumière.
            depth = hypot(
                hypot(origin[0], origin[2]) / (crown / 2),
                (origin[1] - center[1]) / (height - center[1]),
            )
            light = (0.52 + 0.48 * min(1, depth) ** 1.5) * rng.uniform(0.85, 1.12)
            sprigs.append(
                Sprig(
                    origin,
                    direction,
                    normal,
                    (0, height * 0.45, 0),
                    leafy_length * rng.uniform(0.8, 1.15),
                    rng.randrange(4),
                    min(1, light),
                )
            )
    return sprigs


def _scaled(branches: list[Branch], across: float, up: float) -> list[Branch]:
    return [
        b._replace(points=[(x * across, y * up, z * across) for x, y, z in b.points])
        for b in branches
    ]


def build_tree(
    model: TreeModel, seed: str, height_m: float, crown_diameter_m: float, budget: int
) -> list[Mesh]:
    """Bois puis feuillage, dont l'ensemble atteint la hauteur et la couronne demandées.

    `budget` : nombre de triangles visé.
    """
    if height_m < MIN_HEIGHT_M:
        # Un semis est la réduction d'un jeune arbre, sinon ses feuilles dépasseraient sa couronne.
        scale = height_m / MIN_HEIGHT_M
        return [
            scaled(mesh, scale, scale)
            for mesh in build_tree(model, seed, MIN_HEIGHT_M, crown_diameter_m / scale, budget)
        ]
    size = height_m, crown_diameter_m
    coarse = budget < COARSE_BELOW
    card = model.card._replace(segments=1) if coarse else model.card
    primaries = max(8, round(model.primary_count * min(1, budget / COARSE_BELOW) ** 0.5))

    def wood(branches: list[Branch]) -> list[Branch]:
        return simplified(branches) if coarse else branches

    spread = 1.0
    while True:
        base = _skeleton(model, seed, *size, primaries, spread)
        leaves = _sprigs(model, seed, base, *size, spread)
        excess = max(len(leaves) / MAX_SPRIGS, triangle_count(wood(base), leaves, card) / budget)
        if excess <= 1 or spread >= MAX_SPREAD:
            break
        # Espacer les rameaux agit sur deux niveaux de branches, donc à peu près au carré.
        spread *= max(1.03, sqrt(excess))
    across = up = 1.0
    # Les feuilles dépassent des rameaux sans changer de taille : on ajuste par approches.
    for _ in range(5):
        branches = _scaled(base, across, up)
        sprigs = _sprigs(model, seed, branches, *size, spread)
        height, crown = extent(branches, sprigs)
        across *= crown_diameter_m / crown
        up *= height_m / height

    def bark(branch: Branch, point: Vertex, radius: float) -> tuple[float, Vertex]:
        # Les rameaux fins sont bruns, l'écorce blanche vient avec l'épaisseur.
        tint = mix(model.twig_tint, model.trunk_tint, min(1, max(0, (radius - 0.008) / 0.014)))
        if branch.path == "trunk":
            # Pied évasé, à l'écorce sombre et crevassée.
            foot = max(0, 1 - point[1] / (0.09 * height_m))
            radius *= 1 + 0.45 * foot**2
            tint = mix(tint, model.base_tint, min(1, foot * 1.1))
        return radius, tint

    return [tubes(model.bark, wood(branches), bark), cards(model.leaves, sprigs, card)]
