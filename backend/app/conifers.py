"""Conifères : tronc droit et étages de branches, aux dimensions réelles. Fonction pure.

Une branche tire son hasard de la graine et de sa place : la même demande donne le même arbre.
"""

from functools import partial
from math import pi, radians, sin, sqrt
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
    fitted,
    grow,
    mix,
    perpendicular,
    simplified,
    triangle_count,
    tubes,
    unit,
)

MAX_SPREAD = 4


class ConiferModel(NamedTuple):
    bark: Material
    needles: Material
    card: CardShape
    # Rayon du tronc à la base, en part de la hauteur.
    trunk_radius_ratio: float
    # Hauteur des premières branches, en part de la hauteur.
    crown_base_ratio: float
    # Écart entre deux étages, et nombre de branches par étage.
    whorl_spacing_m: float
    whorl_size: int
    # Angle des branches avec la verticale, en bas puis en haut.
    branch_angles_deg: tuple[float, float]
    # Redressement des branches, à la base puis au bout.
    branch_lift: tuple[float, float]
    # Forme de la couronne : 1 donne un cône, moins de 1 une silhouette plus pleine.
    taper: float
    sprig_spacing_m: float
    sprig_length_m: float
    # Tendance des rameaux à se dresser ; négative, ils pendent.
    sprig_rise: float
    # Teintes multipliées à l'écorce : tronc, branches.
    trunk_tint: Vertex
    branch_tint: Vertex


def _parts(
    model: ConiferModel, seed: str, spread: float, height: float, crown: float
) -> tuple[list[Branch], list[Sprig]]:
    trunk_radius = model.trunk_radius_ratio * height
    sprig_length = min(model.sprig_length_m * spread, 0.25 * crown)
    sprig_spacing = min(model.sprig_spacing_m, 0.05 * crown) * spread
    trunk = [(0.0, 0.97 * height * index / 16, 0.0) for index in range(17)]
    branches = [Branch("trunk", trunk, trunk_radius, 0.004, 12, False)]
    sprigs = []

    rng = Random(f"{seed}/top")
    for index in range(4):
        direction = direction_at(index * pi / 2, 0.12)
        sprigs.append(
            Sprig(
                # Origines distinctes : chaque rameau est une feuille à part dans l'animation.
                (0.0, height * (0.94 - 0.01 * index), 0.0),
                direction,
                perpendicular(direction, direction_at(index * pi / 2, pi / 2)),
                (0.0, height * 0.85, 0.0),
                min(sprig_length, 0.08 * height),
                rng.randrange(4),
                1.0,
            )
        )

    spacing = min(model.whorl_spacing_m, height / 10) * spread
    whorls = max(5, round(height * (1 - model.crown_base_ratio) / spacing))
    low, high = model.branch_angles_deg
    for whorl in range(whorls):
        share = (whorl + 0.3) / whorls
        level = height * (model.crown_base_ratio + (0.95 - model.crown_base_ratio) * share)
        reach = crown / 2 * (0.05 + 0.95 * (1 - share) ** model.taper)
        for index in range(model.whorl_size):
            path = f"w{whorl}/{index}"
            rng = Random(f"{seed}/{path}")
            azimuth = whorl * GOLDEN_ANGLE + 2 * pi * index / model.whorl_size
            tilt = radians(low + (high - low) * share + rng.uniform(-6, 6))
            length = max(0.06, reach * rng.uniform(0.8, 1.05) / sin(tilt))
            line = grow(
                # Les branches d'un étage ne partent pas toutes de la même hauteur.
                (0.0, level + rng.uniform(-0.25, 0.25) * height / whorls, 0.0),
                direction_at(azimuth + rng.uniform(-0.25, 0.25), tilt),
                length,
                5,
                (model.branch_lift[0] / length, model.branch_lift[1] / length),
                0.03,
                rng,
            )
            # Une branche basse ne s'enfonce pas dans le sol.
            line = [(x, max(0.03, y), z) for x, y, z in line]
            radius = min(0.35 * trunk_radius * (1 - share) + 0.003, 0.012 * length + 0.003)
            branches.append(Branch(path, line, radius, 0.002, 4, True))
            center = (0.0, level - 0.6 * reach, 0.0)
            count = max(3, round(length / sprig_spacing))
            for step in range(count):
                place = 0.12 + 0.88 * (step + 1) / count
                origin, along = along_at(line, place)
                side = unit(cross(along, (0, 1, 0)))
                turn = (1 if step % 2 else -1) * rng.uniform(0.7, 1.2)
                direction = add(along, side, 0.1 * turn if step == count - 1 else turn)
                direction = unit(add(direction, (0, model.sprig_rise, 0)))
                facing = (rng.uniform(-0.4, 0.4), 1, rng.uniform(-0.4, 0.4))
                # Près du tronc, les rameaux sont à l'ombre.
                light = (0.5 + 0.5 * place) * rng.uniform(0.85, 1.1)
                sprigs.append(
                    Sprig(
                        origin,
                        direction,
                        perpendicular(direction, facing),
                        center,
                        min(sprig_length, 0.7 * length + 0.05) * rng.uniform(0.75, 1.1),
                        rng.randrange(4),
                        min(1, light),
                    )
                )
    return branches, sprigs


def build_conifer(
    model: ConiferModel, seed: str, height_m: float, crown_m: float, budget: int
) -> list[Mesh]:
    """Bois puis aiguilles, aux dimensions demandées. `budget` : nombre de triangles visé."""
    coarse = budget < COARSE_BELOW
    card = model.card._replace(segments=1) if coarse else model.card

    def wood(branches: list[Branch]) -> list[Branch]:
        return simplified(branches) if coarse else branches

    def bark(branch: Branch, point: Vertex, radius: float) -> tuple[float, Vertex]:
        if branch.path != "trunk":
            return radius, model.branch_tint
        # Pied évasé.
        foot = max(0, 1 - point[1] / (0.06 * height_m))
        tint = mix(model.branch_tint, model.trunk_tint, min(1, radius / 0.03))
        return radius * (1 + 0.4 * foot**2), tint

    def build(spread: float, height: float, crown: float) -> list[Mesh]:
        branches, sprigs = _parts(model, seed, spread, height, crown)
        return [tubes(model.bark, wood(branches), bark), cards(model.needles, sprigs, card)]

    spread = 1.0
    while True:
        branches, sprigs = _parts(model, seed, spread, height_m, crown_m)
        excess = triangle_count(wood(branches), sprigs, card) / budget
        if excess <= 1 or spread >= MAX_SPREAD:
            return fitted(partial(build, spread), height_m, crown_m)
        # Moins d'étages et moins de rameaux par branche : à peu près au carré.
        spread *= max(1.05, sqrt(excess))
