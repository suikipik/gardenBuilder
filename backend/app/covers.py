"""Couverts : touffes, frondes ou tiges arquées réparties sur le sol. Fonctions pures.

Les pieds sont posés du centre vers le bord : quand le couvert s'étend, les anciens restent.
"""

from math import cos, hypot, pi, sin
from random import Random

from app.assets import Material
from app.flowers import FLOWERING, blossoms
from app.growth import (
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
    spots,
    tubes,
    unit,
)
from app.seasons import SEASONS

RUSH_STEMS = Material(
    name="rush-stems",
    color_image="rush_stems.png",
    roughness=0.6,
    alpha_cutoff=0.35,
    double_sided=True,
)
BRACKEN_FRONDS = Material(
    name="bracken-fronds",
    color_image="bracken_fronds.png",
    roughness=0.85,
    alpha_cutoff=0.35,
    double_sided=True,
    seasons=SEASONS["bracken_fronds"],
)
BRAMBLE_LEAVES = Material(
    name="bramble-leaves",
    color_image="bramble_leaves.png",
    roughness=0.7,
    alpha_cutoff=0.4,
    double_sided=True,
    seasons=SEASONS["bramble_leaves"],
)
BRAMBLE_CANES = Material(name="bramble-canes")

# Plafonds : au-delà, les pieds s'espacent et le fichier reste borné.
MAX_TUSSOCKS = 260
MAX_FRONDS = 1400
MAX_CANES = 420
# Triangles d'un pied, à peu près.
TUSSOCK_TRIANGLES = 144
FROND_TRIANGLES = 28
CANE_TRIANGLES = 230


def _spacing(crown: float, wanted: float, maximum: int) -> float:
    return max(wanted, crown / 2 * (pi / maximum) ** 0.5)


def build_rush(seed: str, height_m: float, crown_m: float, budget: int) -> list[Mesh]:
    """Jonc diffus : touffes denses de tiges dressées qui s'évasent."""
    spacing = _spacing(crown_m, 0.4, min(MAX_TUSSOCKS, max(12, budget // TUSSOCK_TRIANGLES)))

    def build(height: float, crown: float) -> list[Mesh]:
        sprigs = []
        feet = spots(max(0.02, crown / 2 - 0.3 * height), spacing, Random(f"{seed}/feet"))
        for index, (x, z) in enumerate(feet):
            rng = Random(f"{seed}/f{index}")
            size = height * (rng.uniform(0.72, 1) if index else 1)
            for _ in range(18):
                azimuth, tilt = rng.uniform(0, 2 * pi), 0.42 * rng.random() ** 0.8
                base = 0.09 * min(1, height) * rng.random() ** 0.5
                origin = (x + base * cos(azimuth), 0, z + base * sin(azimuth))
                direction = direction_at(azimuth, tilt)
                turn = rng.uniform(0, 2 * pi)
                normal = perpendicular(direction, (cos(turn), 0, sin(turn)))
                length = size * rng.uniform(0.8, 1)
                sprigs.append(
                    Sprig(
                        origin,
                        direction,
                        normal,
                        (x, -0.6 * height, z),
                        length,
                        rng.randrange(4),
                        rng.uniform(0.8, 1),
                    )
                )
        shape = CardShape(
            image_half_width=0.36, half_width=0.3, image_length=0.95, curl=0.08, base_light=0.35
        )
        return [cards(RUSH_STEMS, sprigs, shape)]

    return fitted(build, height_m, crown_m)


def build_bracken(seed: str, height_m: float, crown_m: float, budget: int) -> list[Mesh]:
    """Fougère aigle : frondes isolées, dressées puis arquées à l'horizontale."""
    spacing = _spacing(crown_m, 0.24, min(MAX_FRONDS, max(12, budget // FROND_TRIANGLES)))

    def build(height: float, crown: float) -> list[Mesh]:
        sprigs = []
        feet = spots(max(0.02, crown / 2 - 0.55 * height), spacing, Random(f"{seed}/feet"))
        for index, (x, z) in enumerate(feet):
            rng = Random(f"{seed}/f{index}")
            azimuth, tilt = rng.uniform(0, 2 * pi), rng.uniform(0.2, 0.7)
            origin = (x, 0, z)
            direction = direction_at(azimuth, tilt)
            # La face supérieure regarde le ciel quand la fronde s'incline.
            normal = perpendicular(direction, (-0.2 * cos(azimuth), 1, -0.2 * sin(azimuth)))
            length = 1.2 * height * (rng.uniform(0.6, 1) if index else 1)
            sprigs.append(
                Sprig(
                    origin,
                    direction,
                    normal,
                    (x, -2 * height, z),
                    length,
                    rng.randrange(2),
                    rng.uniform(0.85, 1),
                )
            )
        shape = CardShape(
            columns=2,
            rows=1,
            image_half_width=0.5,
            half_width=0.25,
            image_length=0.98,
            segments=7,
            curl=0.5,
            base_light=0.45,
        )
        return [cards(BRACKEN_FRONDS, sprigs, shape)]

    return fitted(build, height_m, crown_m)


def build_bramble(seed: str, height_m: float, crown_m: float, budget: int) -> list[Mesh]:
    """Ronce : longues tiges arquées et entremêlées, couvertes de feuilles."""
    spacing = _spacing(crown_m, 0.3, min(MAX_CANES, max(12, budget // CANE_TRIANGLES)))

    def build(height: float, crown: float) -> list[Mesh]:
        radius = crown / 2
        reach = min(1.7 * height, 0.8 * radius)
        canes, sprigs = [], []
        feet = spots(max(0.02, radius - 0.75 * reach), spacing, Random(f"{seed}/feet"))
        for index, (x, z) in enumerate(feet):
            rng = Random(f"{seed}/f{index}")
            # Le roncier s'abaisse vers son bord.
            edge = hypot(x, z) / radius
            rise = height * (rng.uniform(0.6, 1) if index else 1) * (1 - 0.5 * edge**3)
            azimuth = rng.uniform(0, 2 * pi)
            length = 0.6 * reach + 1.1 * rise
            line = grow(
                (x, 0, z), direction_at(azimuth, 0.35), length, 9, (0, -4.6 / length), 0.05, rng
            )
            # La tige retombe vers le sol sans s'y enfoncer.
            top = max(y for _, y, _ in line)
            line = [
                (px, max(0.05 * (n > 0), py * rise * 0.88 / top), pz)
                for n, (px, py, pz) in enumerate(line)
            ]
            canes.append(Branch(f"c{index}", line, 0.006, 0.0025, 3, True))
            count = max(3, round(length / 0.115))
            for step in range(count):
                origin, along = along_at(line, 0.03 + 0.97 * (step + 1) / count)
                aside = direction_at(rng.uniform(0, 2 * pi), rng.uniform(0.6, 1.7))
                direction = unit(add(aside, along, 0.7))
                normal = perpendicular(
                    direction, (rng.uniform(-0.6, 0.6), 1, rng.uniform(-0.6, 0.6))
                )
                depth = min(1, origin[1] / rise)
                sprigs.append(
                    Sprig(
                        origin,
                        direction,
                        normal,
                        (x, -1.2 * height, z),
                        rng.uniform(0.32, 0.46) * min(1, 0.4 + 0.6 * height),
                        rng.randrange(4),
                        (0.5 + 0.5 * depth) * rng.uniform(0.82, 1),
                    )
                )
        shape = CardShape(image_half_width=0.34, half_width=0.34, curl=0.15)
        wood = tubes(BRAMBLE_CANES, canes, lambda _branch, _point, r: (r, (0.2, 0.075, 0.05)))
        flowers = blossoms(FLOWERING["rubus-fruticosus"], height_m, sprigs, budget)
        return [wood, cards(BRAMBLE_LEAVES, sprigs, shape), *flowers]

    return fitted(build, height_m, crown_m)
