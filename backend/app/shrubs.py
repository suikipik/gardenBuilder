"""Arbustes à plusieurs tiges, construits à leurs dimensions réelles. Fonction pure et déterministe.

Une plante bien plus large que haute est un fourré : elle est faite de plusieurs pieds.
"""

from functools import partial
from math import cos, pi, radians, sin, sqrt
from random import Random
from typing import NamedTuple

from app.assets import Material, Vertex
from app.flowers import Flowering, blossoms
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
    direction_at,
    dot,
    fitted,
    grow,
    mix,
    perpendicular,
    shares,
    simplified,
    spots,
    triangle_count,
    tubes,
    unit,
)
from app.seasons import SEASONS

# Au-delà, les pousses sont plus espacées et plus grandes : le fichier reste borné.
MAX_TRIANGLES = 90_000
MAX_FEET = 40
# Un pied allégé au plus compte à peu près autant de triangles.
MIN_FOOT_TRIANGLES = 900


class ShrubModel(NamedTuple):
    bark: Material
    foliage: Material
    card: CardShape
    stem_count: int
    # Angle des tiges avec la verticale, au centre puis au bord.
    stem_angles_deg: tuple[float, float]
    # Largeur d'un pied, en part de sa hauteur. Au-delà, la plante compte plusieurs pieds.
    max_width_ratio: float
    branch_spacing_m: float
    # Part de la tige sans branche ni feuille.
    bare_ratio: float
    sprig_spacing_m: float
    sprig_length_m: float
    # Tendance des pousses à se dresser.
    sprig_rise: float
    # Teintes multipliées à l'écorce : tiges, rameaux fins.
    stem_tint: Vertex
    twig_tint: Vertex
    flowers: Flowering | None = None


GREY_WILLOW = ShrubModel(
    bark=Material(
        name="willow-bark",
        color_image="willow_bark_color.jpg",
        normal_image="willow_bark_normal.jpg",
        roughness_image="willow_bark_roughness.jpg",
    ),
    foliage=Material(
        name="grey-willow-leaves",
        color_image="grey_willow_leaves.png",
        roughness=0.85,
        alpha_cutoff=0.4,
        double_sided=True,
        seasons=SEASONS["grey_willow_leaves"],
    ),
    card=CardShape(image_half_width=0.27, half_width=0.27),
    stem_count=24,
    stem_angles_deg=(4, 56),
    max_width_ratio=1.5,
    branch_spacing_m=0.095,
    bare_ratio=0.16,
    sprig_spacing_m=0.075,
    sprig_length_m=0.27,
    sprig_rise=0.45,
    stem_tint=(0.95, 0.95, 0.9),
    twig_tint=(0.4, 0.34, 0.28),
)

BROOM = ShrubModel(
    # Tiges vertes et lisses : une teinte suffit.
    bark=Material(name="broom-bark"),
    foliage=Material(
        name="broom-stems",
        color_image="broom_stems.png",
        roughness=0.8,
        alpha_cutoff=0.35,
        double_sided=True,
    ),
    card=CardShape(
        image_half_width=0.29, half_width=0.29, image_length=0.97, curl=-0.03, base_light=0.6
    ),
    stem_count=13,
    stem_angles_deg=(4, 42),
    max_width_ratio=1.25,
    branch_spacing_m=0.19,
    bare_ratio=0.18,
    sprig_spacing_m=0.085,
    sprig_length_m=0.42,
    sprig_rise=1.1,
    stem_tint=(0.14, 0.11, 0.06),
    twig_tint=(0.09, 0.17, 0.035),
)


def _stems(model: ShrubModel, seed: str, foot: Vertex, height: float, width: float, spread: float):
    """Tiges et branches d'un pied. Les pousses prolongent leur bout, d'où la marge."""
    branches = []
    margin = 0.6 * model.sprig_length_m
    top, reach = max(0.15, height - margin), max(0.1, width / 2 - margin * 0.7)
    for index in range(model.stem_count):
        path = f"s{index}"
        rng = Random(f"{seed}/{path}")
        rank = (index + 0.5) / model.stem_count
        low, high = model.stem_angles_deg
        tilt = radians(low + (high - low) * rank**0.7 + rng.uniform(-5, 5))
        azimuth = index * GOLDEN_ANGLE + rng.uniform(-0.4, 0.4)
        # Le bout des tiges dessine un dôme.
        length = rng.uniform(0.84, 1) / sqrt((sin(tilt) / reach) ** 2 + (cos(tilt) / top) ** 2)
        base = 0.1 * reach * sqrt(rank)
        origin = add(foot, (base * cos(azimuth), 0, base * sin(azimuth)))
        line = grow(
            origin, direction_at(azimuth, tilt), length, 6, (0.05 / length, 0.4 / length), 0.05, rng
        )
        radius = 0.006 + 0.0085 * length
        stem = Branch(path, line, radius, 0.003, 5, False)
        branches.append(stem)
        count = max(2, round(length / (model.branch_spacing_m * spread)))
        for child, share in enumerate(shares(count, model.bare_ratio)):
            child_path = f"{path}/b{child}"
            rng = Random(f"{seed}/{child_path}")
            start, along = along_at(line, share)
            aside = direction_at(rng.uniform(0, 2 * pi), rng.uniform(0.9, 1.7))
            direction = unit(add(add(along, aside, 0.85), (0, 1, 0), 0.25))
            child_length = max(0.08, length * rng.uniform(0.26, 0.5) * (1.2 - share))
            points = grow(start, direction, child_length, 2, (0.2, 0.2), 0.06, rng)
            branches.append(
                Branch(child_path, points, radius * 0.45 * (1.2 - share), 0.002, 3, True)
            )
    return branches


def _shoots(model: ShrubModel, seed: str, foot: Vertex, height: float, branches, spread: float):
    sprigs = []
    center = add(foot, (0, height * 0.35, 0))
    for branch in branches:
        rng = Random(f"{seed}/{branch.path}/shoots")
        points = branch.points
        length = (len(points) - 1) * sqrt(dot(d := add(points[1], points[0], -1), d))
        # Une tige principale ne porte de pousses que vers son bout.
        start = 0 if branch.leafy else 0.75
        count = max(1, round(length * (1 - start) / model.sprig_spacing_m))
        for index in range(count):
            origin, along = along_at(points, start + (1 - start) * (index + 1) / count)
            aside = direction_at(rng.uniform(0, 2 * pi), rng.uniform(0.7, 1.8))
            direction = unit(add(add(along, aside, 0.7), (0, 1, 0), model.sprig_rise))
            outward = unit(add(origin, center, -1))
            jitter = direction_at(rng.uniform(0, 2 * pi), rng.uniform(0, pi))
            normal = perpendicular(direction, add(outward, jitter, 0.9))
            if dot(normal, outward) < 0:
                normal = (-normal[0], -normal[1], -normal[2])
            depth = min(1, origin[1] / height + 0.35 * dot(outward, outward))
            sprigs.append(
                Sprig(
                    origin,
                    direction,
                    normal,
                    center,
                    model.sprig_length_m * min(spread, 2.2) * rng.uniform(0.75, 1.1),
                    rng.randrange(4),
                    min(1, (0.55 + 0.45 * depth) * rng.uniform(0.85, 1.12)),
                )
            )
    return sprigs


def build_shrub(
    model: ShrubModel, seed: str, height_m: float, crown_m: float, budget: int
) -> list[Mesh]:
    """Bois puis pousses, dont l'ensemble atteint la hauteur et la couronne demandées.

    `budget` : nombre de triangles visé.
    """
    budget = min(budget, MAX_TRIANGLES)
    coarse = budget < COARSE_BELOW
    card = model.card._replace(segments=1) if coarse else model.card
    stem_count = max(6, round(model.stem_count * min(1, budget / COARSE_BELOW) ** 0.5))
    model = model._replace(stem_count=stem_count)

    # Les pieds sont fixés avant tout ajustement : alléger le feuillage n'en ajoute pas.
    width_m = min(crown_m, model.max_width_ratio * height_m)
    feet = [(0.0, 0.0)]
    if crown_m > width_m:
        radius = (crown_m - width_m) / 2
        max_feet = min(MAX_FEET, max(5, budget // MIN_FOOT_TRIANGLES))
        spacing = max(0.46 * width_m, radius * sqrt(pi / max_feet))
        feet = spots(radius, spacing, Random(f"{seed}/feet"))

    def plant(height: float, crown: float, spread: float) -> tuple[list[Branch], list[Sprig]]:
        across = crown / crown_m
        width = width_m * across
        branches, sprigs = [], []
        for index, (x, z) in enumerate(feet):
            rng = Random(f"{seed}/f{index}")
            foot_seed = f"{seed}/f{index}"
            size = height * (rng.uniform(0.72, 1) if index else 1)
            parts = _stems(model, foot_seed, (x * across, 0, z * across), size, width, spread)
            branches += parts
            sprigs += _shoots(model, foot_seed, (x * across, 0, z * across), size, parts, spread)
        return branches, sprigs

    def bark(branch: Branch, point: Vertex, radius: float) -> tuple[float, Vertex]:
        share = min(1, max(0, (radius - 0.004) / 0.012))
        return radius, mix(model.twig_tint, model.stem_tint, share)

    def wood(branches: list[Branch]) -> list[Branch]:
        return simplified(branches) if coarse else branches

    def build(spread: float, height: float, crown: float) -> list[Mesh]:
        branches, sprigs = plant(height, crown, spread)
        return [
            tubes(model.bark, wood(branches), bark),
            cards(model.foliage, sprigs, card),
            *blossoms(model.flowers, height_m, sprigs, budget),
        ]

    spread = 1.0
    while True:
        # Compter avant de construire : le jardin peut avoir des dizaines d'arbustes.
        branches, sprigs = plant(height_m, crown_m, spread)
        excess = triangle_count(wood(branches), sprigs, card) / budget
        if excess <= 1 or spread > 4:
            return fitted(partial(build, spread), height_m, crown_m)
        spread *= max(1.05, sqrt(excess))
