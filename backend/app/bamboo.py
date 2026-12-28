"""Bambou : hautes cannes serrées et feuillage léger. Fonction pure et déterministe."""

from math import cos, pi, sin, sqrt
from random import Random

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
    direction_at,
    fitted,
    grow,
    perpendicular,
    simplified,
    tubes,
    unit,
)

CANES = Material(name="bamboo-canes", roughness=0.5)
LEAVES = Material(
    name="bamboo-leaves",
    color_image="bamboo_leaves.png",
    roughness=0.7,
    alpha_cutoff=0.4,
    double_sided=True,
)
CARD = CardShape(image_half_width=0.42, half_width=0.42, curl=0.2)

MAX_CANES = 45
# Une canne et son feuillage, à peu près.
CANE_TRIANGLES = 450
SPRAYS_PER_CANE = 60
CANE_TINTS = ((0.17, 0.27, 0.05), (0.33, 0.34, 0.08))


def build_bamboo(seed: str, height_m: float, crown_m: float, budget: int) -> list[Mesh]:
    """`budget` : nombre de triangles visé."""
    coarse = budget < COARSE_BELOW
    card = CARD._replace(segments=1) if coarse else CARD
    count = min(MAX_CANES, max(7, round(7 * crown_m)), max(7, budget // CANE_TRIANGLES))
    sprays = max(12, min(SPRAYS_PER_CANE, budget // count // (4 * card.segments) - 12))

    def build(height: float, crown: float) -> list[Mesh]:
        canes, twigs, sprigs = [], [], []
        # Un jeune plant n'a pas de feuilles plus grandes que lui.
        leafy = min(0.45, 0.25 * crown)
        for index in range(count):
            rng = Random(f"{seed}/c{index}")
            rank = (index + 0.5) / count
            azimuth = index * GOLDEN_ANGLE + rng.uniform(-0.3, 0.3)
            size = height * (rng.uniform(0.7, 1) if index else 1)
            base = 0.5 * crown / 2 * sqrt(rank)
            bend = 0.4 * crown / 2 * (0.3 + 0.7 * rank) * rng.uniform(0.6, 1.1)
            line: list[Vertex] = []
            for step in range(13):
                t = step / 12
                # Droite sur les deux tiers, la canne s'incline ensuite sous son feuillage.
                out = base + bend * t**2.5
                line.append((out * cos(azimuth), size * t * (1 - 0.06 * t**3), out * sin(azimuth)))
            canes.append(Branch(f"c{index}", line, 0.003 + 0.0032 * size, 0.002, 6, False))
            for spray in range(sprays):
                share = 0.3 + 0.7 * ((spray + 1) / sprays) ** 0.8
                origin, along = along_at(line, share)
                aside = direction_at(rng.uniform(0, 2 * pi), rng.uniform(1, 1.7))
                reach = leafy * rng.uniform(0.2, 1.3) * (1.2 - share)
                twig = grow(origin, unit(add(aside, along, 0.4)), reach, 2, (0, -0.5), 0.05, rng)
                if spray % 4 == 0:
                    twigs.append(Branch(f"c{index}/t{spray}", twig, 0.003, 0.0015, 3, True))
                direction = unit(add(aside, (0, -0.35, 0)))
                outward = (rng.uniform(-0.5, 0.5), 1, rng.uniform(-0.5, 0.5))
                sprigs.append(
                    Sprig(
                        twig[-1],
                        direction,
                        perpendicular(direction, outward),
                        (0, 0.4 * height, 0),
                        leafy * rng.uniform(0.75, 1.15),
                        rng.randrange(4),
                        min(1, (0.6 + 0.4 * share) * rng.uniform(0.85, 1.1)),
                    )
                )
        wood = [*canes, *twigs]
        if coarse:
            wood = simplified(wood)

        def bark(branch: Branch, _point: Vertex, radius: float) -> tuple[float, Vertex]:
            # Les cannes jaunissent en vieillissant : toutes n'ont pas la même teinte.
            return radius, CANE_TINTS[int(branch.path[1:].split("/")[0]) % 3 == 0]

        return [tubes(CANES, wood, bark), cards(LEAVES, sprigs, card)]

    return fitted(build, height_m, crown_m)
