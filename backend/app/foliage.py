"""Feuillages, fleurs, chatons, fruits et feuilles tombées, dessinés au moment du rendu.

Les dessins suivent la description botanique des espèces.

Chaque image a quatre cases de deux colonnes. L'attache est en haut au milieu, la pousse descend.
Les images de `app/textures/` viennent, elles, de `tools/draw_foliage.py`.
Changer un dessin impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from functools import cache
from io import BytesIO
from math import atan2, cos, log, pi, sin, sqrt
from random import Random
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageFilter

TILE = 256
OVERSAMPLING = 3
SIZE = TILE * OVERSAMPLING

Color = tuple[int, int, int]
Point = tuple[float, float]


class Leaf(NamedTuple):
    """Rameau à feuilles larges. Les longueurs sont en part de la case."""

    color: Color
    # Feuille entière, pétiole compris si elle est composée.
    length: float
    # Demi-largeur la plus grande, en part de la longueur, et sa place de la base (0) au bout (1).
    width: float
    peak: float = 0.45
    # Points d'attache le long du rameau.
    count: int = 9
    # Deux feuilles face à face, sinon une seule, d'un côté puis de l'autre.
    opposite: bool = False
    teeth: int = 0
    veins: int = 6
    # Lobes arrondis de chaque côté, comme le chêne.
    lobes: int = 0
    # Lobes en éventail, comme le figuier.
    fingers: int = 0
    # Angle entre deux lobes en éventail, en radians. Écartés, ce sont des folioles, comme la ronce.
    fan: float = 0.62
    # Folioles d'une feuille composée, en nombre impair.
    leaflets: int = 0
    stem: Color = (104, 84, 60)


class Needles(NamedTuple):
    """Rameau garni d'aiguilles des deux côtés, ou de folioles minuscules comme le genêt."""

    color: Color
    length: float
    # Angle des petits rameaux avec l'axe, en radians.
    angle: float
    shoots: int
    stem: Color = (112, 84, 56)
    # Longueur des petits rameaux du haut, en part de la case, et part perdue par ceux du bout.
    reach: float = 0.44
    taper: float = 0.75


class Blossoms(NamedTuple):
    """Bouquet de fleurs. Le rayon d'une fleur est en part de la case."""

    color: Color
    count: int
    radius: float
    # Sans pétale, la fleur est une clochette.
    petals: int = 5
    # Grappe qui s'amincit vers le bout, sinon bouquet rond.
    cone: bool = False
    heart: Color = (212, 186, 96)


class Catkins(NamedTuple):
    """Chatons le long d'un bout de rameau. Longueur et demi-largeur en part de la case."""

    color: Color
    count: int
    length: float
    width: float


class Fruits(NamedTuple):
    """Fruits mûrs au bout de leur queue. Le rayon est en part de la case."""

    color: Color
    count: int
    radius: float
    # Hauteur, en part de la largeur.
    stretch: float = 1
    # Aminci vers la queue, comme la poire et la figue.
    neck: bool = False
    # Joue plus rouge, au soleil.
    blush: Color | None = None
    # Cupule du gland, collerette de la noisette.
    cup: Color | None = None
    # Bogue de la châtaigne.
    spikes: bool = False
    # Fait de petits grains, comme la mûre.
    grains: bool = False


class Litter(NamedTuple):
    """Feuilles, pétales ou fruits tombés, vus de dessus : trois cases où ils sont éparpillés.

    La dernière case n'en porte qu'un, en grand : c'est lui qu'on voit tomber.
    """

    shape: Leaf | Fruits
    count: int
    # Longueur d'un élément éparpillé, en part de la case.
    size: float
    petiole: bool = True

    @property
    def color(self) -> Color:
        return self.shape.color


# Cases où les éléments sont éparpillés ; la suivante est celle de l'élément seul.
SCATTERED_TILES = 3
# Longueur de cet élément seul, en part de sa case.
ALONE_SIZE = 0.82
# Côté d'une case posée au sol, en mètres.
LITTER_TILE_M = 0.45

PEDICEL: Color = (122, 132, 72)

FOLIAGE: dict[str, Leaf | Needles | Blossoms | Catkins | Fruits | Litter] = {
    "oak_leaves.png": Leaf((86, 118, 48), 0.3, 0.32, 0.6, lobes=4),
    "chestnut_leaves.png": Leaf((92, 130, 50), 0.38, 0.17, 0.5, count=7, teeth=15, veins=12),
    "walnut_leaves.png": Leaf((104, 134, 58), 0.5, 0.26, 0.5, count=4, leaflets=7),
    "cherry_leaves.png": Leaf((82, 122, 46), 0.3, 0.24, 0.55, teeth=14, stem=(110, 58, 44)),
    "plum_leaves.png": Leaf((88, 120, 54), 0.25, 0.28, 0.55, count=10, teeth=10),
    "mirabelle_leaves.png": Leaf((104, 134, 60), 0.22, 0.3, 0.5, count=11, teeth=9),
    "peach_leaves.png": Leaf((98, 136, 52), 0.36, 0.12, 0.45, count=11, stem=(128, 74, 52)),
    "pear_leaves.png": Leaf((74, 112, 46), 0.25, 0.33, 0.42, count=10, veins=5),
    "fig_leaves.png": Leaf((84, 122, 54), 0.38, 0.2, 0.6, count=5, fingers=5, veins=4),
    "ginkgo_leaves.png": Leaf((124, 154, 64), 0.25, 0.52, 0.8, count=9, veins=0),
    "katsura_leaves.png": Leaf((102, 142, 78), 0.24, 0.45, 0.36, count=8, opposite=True, veins=4),
    "hazel_leaves.png": Leaf((96, 134, 54), 0.3, 0.4, 0.55, count=8, teeth=12),
    "elder_leaves.png": Leaf((82, 122, 48), 0.48, 0.24, 0.45, count=3, opposite=True, leaflets=7),
    "lilac_leaves.png": Leaf((86, 126, 62), 0.3, 0.38, 0.32, count=6, opposite=True),
    "arbutus_leaves.png": Leaf(
        (58, 98, 44), 0.3, 0.19, 0.55, count=12, teeth=12, stem=(142, 66, 48)
    ),
    "dogwood_leaves.png": Leaf(
        (92, 130, 52), 0.27, 0.3, 0.45, count=6, opposite=True, veins=4, stem=(140, 48, 42)
    ),
    "amelanchier_leaves.png": Leaf((108, 138, 72), 0.23, 0.31, 0.5, count=11, teeth=10),
    "viburnum_leaves.png": Leaf((78, 112, 52), 0.28, 0.28, 0.5, count=6, opposite=True, teeth=10),
    "azalea_leaves.png": Leaf((80, 122, 50), 0.27, 0.2, 0.55, count=14, veins=3),
    "osier_leaves.png": Leaf((112, 136, 78), 0.4, 0.045, 0.4, count=15, veins=0),
    # Revers soyeux : le feuillage paraît argenté.
    "white_willow_leaves.png": Leaf((158, 174, 146), 0.34, 0.07, 0.45, count=15, veins=0),
    # Feuille en triangle.
    "poplar_leaves.png": Leaf((92, 128, 52), 0.28, 0.42, 0.3, count=9, teeth=12),
    "ash_leaves.png": Leaf(
        (84, 122, 52), 0.5, 0.2, 0.45, count=3, opposite=True, leaflets=11, stem=(118, 116, 98)
    ),
    # Paires de petites feuilles, au bout de tiges vertes.
    "mistletoe_leaves.png": Leaf(
        (132, 146, 62), 0.22, 0.16, 0.6, count=7, opposite=True, veins=0, stem=(122, 134, 66)
    ),
    "bamboo_leaves.png": Leaf(
        (112, 146, 62), 0.34, 0.08, 0.3, count=10, veins=0, stem=(128, 138, 70)
    ),
    "sitka_needles.png": Needles((78, 112, 96), 0.055, 0.85, 11),
    "cryptomeria_needles.png": Needles((88, 122, 62), 0.038, 0.5, 9, stem=(96, 116, 58)),
    # Tiges vertes dressées.
    "broom_stems.png": Needles(
        (94, 130, 56), 0.024, 0.42, 9, stem=(78, 112, 46), reach=0.9, taper=1
    ),
    # Épines longues et serrées, sur des rameaux courts.
    "gorse_stems.png": Needles((78, 108, 58), 0.07, 0.75, 9, stem=(92, 112, 58), reach=0.36),
    "bramble_leaves.png": Leaf(
        (84, 118, 50), 0.32, 0.33, 0.42, count=5, teeth=11, fingers=5, fan=0.95, stem=(122, 74, 58)
    ),
    "peach_flowers.png": Blossoms((238, 142, 172), 9, 0.1, heart=(176, 62, 92)),
    "plum_flowers.png": Blossoms((250, 249, 243), 12, 0.08),
    "mirabelle_flowers.png": Blossoms((250, 249, 240), 14, 0.075),
    "pear_flowers.png": Blossoms((252, 251, 248), 11, 0.09, heart=(150, 82, 92)),
    "cherry_flowers.png": Blossoms((252, 248, 248), 11, 0.09),
    "amelanchier_flowers.png": Blossoms((250, 250, 246), 14, 0.075, cone=True),
    "lilac_flowers.png": Blossoms(
        (178, 144, 208), 110, 0.036, petals=4, cone=True, heart=(132, 96, 168)
    ),
    "azalea_flowers.png": Blossoms((226, 98, 148), 8, 0.12, heart=(184, 52, 104)),
    "broom_flowers.png": Blossoms((240, 196, 28), 16, 0.06, petals=3, heart=(222, 160, 20)),
    "gorse_flowers.png": Blossoms((244, 200, 36), 20, 0.055, petals=3, heart=(226, 166, 24)),
    "elder_flowers.png": Blossoms((246, 240, 214), 130, 0.028, heart=(226, 208, 130)),
    "dogwood_flowers.png": Blossoms((246, 243, 226), 60, 0.042, petals=4),
    "bramble_flowers.png": Blossoms((244, 224, 232), 6, 0.11, heart=(196, 186, 110)),
    "arbutus_flowers.png": Blossoms((247, 243, 228), 22, 0.05, petals=0, cone=True),
    "viburnum_flowers.png": Blossoms((250, 226, 234), 34, 0.055, heart=(226, 138, 166)),
    "hazel_catkins.png": Catkins((214, 190, 84), 4, 0.6, 0.045),
    "willow_catkins.png": Catkins((226, 206, 92), 6, 0.2, 0.06),
    "birch_catkins.png": Catkins((190, 164, 82), 3, 0.6, 0.045),
    "chestnut_catkins.png": Catkins((238, 230, 188), 6, 0.62, 0.028),
    "peach_fruits.png": Fruits((236, 170, 92), 1, 0.2, blush=(204, 72, 60)),
    "plum_fruits.png": Fruits((92, 62, 116), 3, 0.13, 1.25),
    "mirabelle_fruits.png": Fruits((236, 186, 62), 5, 0.1, blush=(222, 140, 62)),
    "pear_fruits.png": Fruits((190, 184, 84), 1, 0.19, 1.15, neck=True),
    "cherry_fruits.png": Fruits((176, 28, 40), 3, 0.11),
    "amelanchier_fruits.png": Fruits((76, 40, 84), 7, 0.06),
    "elder_fruits.png": Fruits((38, 26, 44), 90, 0.024),
    "dogwood_fruits.png": Fruits((40, 38, 58), 30, 0.038),
    "bramble_fruits.png": Fruits((44, 28, 50), 5, 0.09, grains=True),
    "arbutus_fruits.png": Fruits((206, 58, 40), 3, 0.13, grains=True),
    "hazel_fruits.png": Fruits((178, 126, 72), 3, 0.13, 1.1, cup=(134, 146, 78)),
    "chestnut_fruits.png": Fruits((158, 146, 66), 2, 0.17, spikes=True),
    # Brou encore vert.
    "walnut_fruits.png": Fruits((126, 134, 62), 2, 0.16, 1.1),
    "oak_fruits.png": Fruits((162, 118, 60), 2, 0.11, 1.5, cup=(116, 100, 74)),
    "fig_fruits.png": Fruits((104, 62, 88), 2, 0.15, neck=True),
    # Commune à toutes les espèces : la scène lui donne sa teinte.
    "fallen_petals.png": Litter(Leaf((252, 250, 250), 0, 0.38, 0.5, veins=0), 45, 0.06, False),
}

# Longueur d'une feuille tombée, ou d'une foliole si la feuille est composée, en mètres.
FALLEN_LEAF_M: dict[str, float] = {
    "birch_leaves": 0.05,
    "oak_leaves": 0.1,
    "chestnut_leaves": 0.18,
    "walnut_leaves": 0.1,
    "cherry_leaves": 0.1,
    "plum_leaves": 0.065,
    "mirabelle_leaves": 0.05,
    "peach_leaves": 0.12,
    "pear_leaves": 0.065,
    "fig_leaves": 0.19,
    "ginkgo_leaves": 0.07,
    "katsura_leaves": 0.065,
    "hazel_leaves": 0.09,
    "elder_leaves": 0.075,
    "lilac_leaves": 0.09,
    "dogwood_leaves": 0.07,
    "osier_leaves": 0.13,
    "grey_willow_leaves": 0.065,
    "white_willow_leaves": 0.08,
    "poplar_leaves": 0.08,
    "ash_leaves": 0.07,
    "amelanchier_leaves": 0.05,
    "viburnum_leaves": 0.07,
    "bramble_leaves": 0.1,
}
# Fruits qui restent un moment au sol, et leur longueur en mètres. La châtaigne est sortie de sa
# bogue, la noix de son brou.
FALLEN_FRUITS: dict[str, tuple[Fruits, float]] = {
    "chestnut_fruits": (Fruits((112, 58, 34), 0, 0, 0.85), 0.032),
    "walnut_fruits": (Fruits((178, 138, 92), 0, 0, 1.15), 0.042),
    "oak_fruits": (Fruits((150, 104, 52), 0, 0, 1.5, cup=(116, 100, 74)), 0.032),
    "hazel_fruits": (Fruits((170, 114, 62), 0, 0, 1.1), 0.02),
    "plum_fruits": (Fruits((92, 62, 116), 0, 0, 1.25), 0.038),
    "mirabelle_fruits": (Fruits((236, 186, 62), 0, 0, blush=(222, 140, 62)), 0.025),
}
# Leur brun d'hiver ; la scène donne d'abord à chaque espèce sa couleur d'automne.
FALLEN_BROWN: Color = (122, 88, 56)
# Feuilles dont le rameau est dessiné par `tools/draw_foliage.py`.
_OTHER_LEAVES = {
    "birch_leaves": Leaf(FALLEN_BROWN, 0, 0.38, 0.32, teeth=14),
    "grey_willow_leaves": Leaf(FALLEN_BROWN, 0, 0.23, 0.6),
}


def _fallen_leaves(image: str, length_m: float) -> Litter:
    leaf = _OTHER_LEAVES.get(image) or FOLIAGE[f"{image}.png"]
    size = length_m / LITTER_TILE_M
    # Autant de sol couvert pour toutes les espèces, donc plus de petites feuilles que de grandes.
    width = 0.35 if leaf.fingers else leaf.width
    count = min(90, max(7, round(0.31 / (width * size**2))))
    return Litter(leaf._replace(color=FALLEN_BROWN, leaflets=0), count, size)


FOLIAGE |= {
    f"fallen_{image}.png": _fallen_leaves(image, length_m)
    for image, length_m in FALLEN_LEAF_M.items()
}
FOLIAGE |= {
    f"fallen_{image}.png": Litter(fruits, 5, length_m / LITTER_TILE_M)
    for image, (fruits, length_m) in FALLEN_FRUITS.items()
}


def _shade(color: Color, factor: float) -> Color:
    return tuple(min(255, max(0, round(c * factor))) for c in color)


def _toward(point: Point, angle: float, distance: float) -> Point:
    return point[0] + distance * cos(angle), point[1] + distance * sin(angle)


def _curve(start: Point, angle: float, length: float, bend: float, steps: int = 16) -> list[Point]:
    """Trait courbe ; `bend` est la rotation totale, en radians."""
    points = [start]
    for step in range(steps):
        points.append(_toward(points[-1], angle + bend * step / steps, length / steps))
    return points


def _stroke(draw: ImageDraw.ImageDraw, points: list[Point], color: Color, width: float) -> None:
    """Trait qui s'affine de moitié."""
    for index, (a, b) in enumerate(zip(points, points[1:], strict=False)):
        size = width * (1 - 0.5 * index / len(points))
        draw.line([a, b], fill=color, width=max(1, round(size)))


def _half_width(leaf: Leaf, t: float) -> float:
    """Demi-largeur du limbe à une fraction de sa longueur."""
    share = t ** (log(0.5) / log(leaf.peak))
    width = leaf.width * max(0.0, sin(pi * share)) ** 0.75
    return width * (1 - 0.45 * (0.5 - 0.5 * cos(2 * pi * leaf.lobes * t)))


def _blade(
    draw: ImageDraw.ImageDraw,
    leaf: Leaf,
    base: Point,
    angle: float,
    length: float,
    color: Color,
    tilt: float,
) -> None:
    """Limbe en deux moitiés de teinte différente. `length` est en pixels."""
    along, across = (cos(angle), sin(angle)), (-sin(angle), cos(angle))

    def at(t: float, side: float) -> Point:
        return (
            base[0] + length * (along[0] * t + across[0] * side * tilt),
            base[1] + length * (along[1] * t + across[1] * side * tilt),
        )

    steps = max(32, leaf.teeth * 4)
    for side, light in ((-1, 0.9), (1, 1.1)):
        edge = []
        for step in range(steps + 1):
            t = step / steps
            tooth = 0.03 * (t * leaf.teeth % 1) if 0.05 < t < 0.97 else 0
            edge.append(at(t, side * (_half_width(leaf, t) + tooth)))
        draw.polygon([at(0, 0), *edge, at(1, 0)], fill=_shade(color, light))
    if not leaf.veins:
        return
    vein = _shade(color, 1.25)
    for index in range(1, leaf.veins + 1):
        t = index / (leaf.veins + 1.5)
        tip = min(0.96, t + 0.12)
        for side in (-1, 1):
            end = at(tip, side * _half_width(leaf, tip) * 0.85)
            draw.line([at(t, 0), end], fill=vein, width=max(1, round(length * 0.01)))
    draw.line([at(0, 0), at(0.95, 0)], fill=vein, width=max(2, round(length * 0.02)))


def _draw_leaf(
    draw: ImageDraw.ImageDraw, leaf: Leaf, attach: Point, angle: float, rng: Random
) -> None:
    length = SIZE * leaf.length * rng.uniform(0.82, 1.05)
    color = _shade(leaf.color, rng.uniform(0.82, 1.14))
    petiole = _shade(leaf.color, 1.15)
    # Une feuille vue de biais paraît plus étroite.
    tilt = rng.uniform(0.7, 1)
    thin = max(2, round(SIZE * 0.006))
    if leaf.leaflets:
        draw.line([attach, _toward(attach, angle, length * 0.68)], fill=petiole, width=thin)
        pairs = leaf.leaflets // 2
        for pair in range(pairs):
            node = _toward(attach, angle, length * (0.24 + 0.42 * pair / pairs))
            for side in (-1, 1):
                _blade(draw, leaf, node, angle + side * 1.05, length * 0.37, color, tilt)
        _blade(draw, leaf, _toward(attach, angle, length * 0.64), angle, length * 0.38, color, tilt)
        return
    base = _toward(attach, angle, length * 0.12)
    draw.line([attach, base], fill=petiole, width=thin)
    if leaf.fingers:
        middle = (leaf.fingers - 1) / 2
        # Du bord vers le milieu : le doigt central passe devant.
        for index in sorted(range(leaf.fingers), key=lambda i: -abs(i - middle)):
            turn = (index - middle) * leaf.fan
            reach = length * 0.88 * (1 - 0.25 * abs(turn))
            _blade(draw, leaf, base, angle + turn, reach, color, 1)
        return
    _blade(draw, leaf, base, angle + rng.uniform(-0.2, 0.2), length * 0.88, color, tilt)


def _branchlet(draw: ImageDraw.ImageDraw, leaf: Leaf, rng: Random) -> None:
    lean, bend = rng.uniform(-0.08, 0.08), rng.uniform(-0.25, 0.25)
    stem = _curve((SIZE / 2, 0), pi / 2 + lean, SIZE * (0.95 - leaf.length), bend)
    _stroke(draw, stem, leaf.stem, SIZE * 0.014)
    places = [(1.0, 0)]
    for index in range(leaf.count - 1):
        share = 0.08 + 0.9 * index / (leaf.count - 1)
        sides = (-1, 1) if leaf.opposite else (1 if index % 2 else -1,)
        places += [(share, side) for side in sides]
    rng.shuffle(places)
    for share, side in places:
        attach = stem[round(share * (len(stem) - 1))]
        _draw_leaf(draw, leaf, attach, pi / 2 - side * rng.uniform(0.5, 1.1), rng)


def _spray(draw: ImageDraw.ImageDraw, needles: Needles, rng: Random) -> None:
    steps = 24
    main = _curve((SIZE / 2, 0), pi / 2, SIZE * 0.88, rng.uniform(-0.12, 0.12), steps)
    axes = [main]
    for index in range(needles.shoots):
        share = 0.08 + 0.78 * index / needles.shoots
        side = 1 if index % 2 else -1
        length = SIZE * needles.reach * (1 - needles.taper * share) * rng.uniform(0.85, 1.05)
        angle = pi / 2 - side * (needles.angle + rng.uniform(-0.1, 0.1))
        axes.append(_curve(main[round(share * steps)], angle, length, side * 0.35))
    for axis in axes:
        for a, b in zip(axis, axis[1:], strict=False):
            heading = atan2(b[1] - a[1], b[0] - a[0])
            for step in range(6):
                start = (a[0] + (b[0] - a[0]) * step / 6, a[1] + (b[1] - a[1]) * step / 6)
                for side in (-1, 1):
                    end = _toward(
                        start,
                        heading + side * rng.uniform(0.45, 0.95),
                        SIZE * needles.length * rng.uniform(0.75, 1.1),
                    )
                    color = _shade(needles.color, rng.uniform(0.75, 1.25))
                    draw.line([start, end], fill=color, width=round(SIZE * 0.006))
        _stroke(draw, axis, needles.stem, SIZE * 0.009)


def _disc(draw: ImageDraw.ImageDraw, center: Point, radius: float, color: Color) -> None:
    x, y = center
    draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill=color)


def _flower(draw: ImageDraw.ImageDraw, blossoms: Blossoms, center: Point, rng: Random) -> None:
    radius = SIZE * blossoms.radius * rng.uniform(0.8, 1.05)
    color = _shade(blossoms.color, rng.uniform(0.88, 1.04))
    if not blossoms.petals:
        x, y = center
        draw.ellipse([x - 0.65 * radius, y - radius, x + 0.65 * radius, y + radius], fill=color)
        return
    phase = rng.uniform(0, 2 * pi)
    for petal in range(blossoms.petals):
        middle = _toward(center, phase + 2 * pi * petal / blossoms.petals, 0.55 * radius)
        _disc(draw, middle, 0.45 * radius, _shade(color, rng.uniform(0.92, 1.03)))
    _disc(draw, center, 0.24 * radius, blossoms.heart)


def _bouquet(draw: ImageDraw.ImageDraw, blossoms: Blossoms, rng: Random) -> None:
    places = []
    for _ in range(blossoms.count):
        if blossoms.cone:
            down = 0.1 + 0.8 * rng.random() ** 1.5
            half_width = 0.04 + 0.32 * (1 - down)
            places.append((0.5 + rng.uniform(-half_width, half_width), down))
        else:
            distance = (0.46 - blossoms.radius) * sqrt(rng.random())
            places.append(_toward((0.5, 0.5), rng.uniform(0, 2 * pi), distance))
    centers = [(x * SIZE, y * SIZE) for x, y in places]
    end = SIZE * (0.85 if blossoms.cone else 0.5)
    draw.line([(SIZE / 2, 0), (SIZE / 2, end)], fill=PEDICEL, width=round(SIZE * 0.014))
    for x, y in centers:
        start = min(end, max(0, y - 0.12 * SIZE))
        draw.line([(SIZE / 2, start), (x, y)], fill=PEDICEL, width=round(SIZE * 0.008))
    for center in centers:
        _flower(draw, blossoms, center, rng)


def _catkins(draw: ImageDraw.ImageDraw, catkins: Catkins, rng: Random) -> None:
    twig = SIZE * (0.9 - catkins.length)
    draw.line([(SIZE / 2, 0), (SIZE / 2, twig)], fill=(104, 84, 60), width=round(SIZE * 0.016))
    steps = 28
    for index in range(catkins.count):
        start = SIZE / 2, twig * (index + 1) / catkins.count
        angle = pi / 2 + (1 if index % 2 else -1) * rng.uniform(0.05, 0.45)
        length = SIZE * catkins.length * rng.uniform(0.8, 1)
        for step, point in enumerate(_curve(start, angle, length, rng.uniform(-0.2, 0.2), steps)):
            # Le bout et l'attache sont plus minces.
            radius = SIZE * catkins.width * (0.35 + 0.65 * sin(pi * step / steps) ** 0.5)
            for side in (-0.5, 0.5):
                grain = (point[0] + side * radius, point[1] + rng.uniform(-0.3, 0.3) * radius)
                _disc(draw, grain, 0.6 * radius, _shade(catkins.color, rng.uniform(0.78, 1.12)))


def _fruit(draw: ImageDraw.ImageDraw, fruits: Fruits, center: Point, rng: Random) -> None:
    x, y = center
    radius = SIZE * fruits.radius * rng.uniform(0.88, 1.04)
    color = _shade(fruits.color, rng.uniform(0.9, 1.08))
    if fruits.spikes:
        for _ in range(110):
            end = _toward(center, rng.uniform(0, 2 * pi), radius * rng.uniform(1, 1.3))
            tint = _shade(color, rng.uniform(0.75, 1.25))
            draw.line([center, end], fill=tint, width=round(SIZE * 0.006))
        _disc(draw, center, 0.8 * radius, _shade(color, 0.9))
        for _ in range(60):
            start = _toward(center, rng.uniform(0, 2 * pi), 0.8 * radius * sqrt(rng.random()))
            end = _toward(start, rng.uniform(0, 2 * pi), 0.25 * radius)
            tint = _shade(color, rng.uniform(0.75, 1.25))
            draw.line([start, end], fill=tint, width=round(SIZE * 0.006))
        return
    if fruits.grains:
        _disc(draw, center, 0.85 * radius, _shade(color, 0.7))
        for index in range(22):
            spot = _toward(center, index * 2.4, 0.78 * radius * sqrt((index + 0.5) / 22))
            _disc(draw, spot, 0.2 * radius, _shade(color, rng.uniform(0.9, 1.3)))
        return
    tall = radius * fruits.stretch

    def oval(share: float, aside: float, fill: Color) -> None:
        left, top = x + aside * radius, y + aside * tall
        box = [left - share * radius, top - share * tall]
        draw.ellipse([*box, left + share * radius, top + share * tall], fill=fill)

    if fruits.neck:
        for step in range(9):
            share = step / 8
            spot = x, y - 1.5 * tall * (1 - share)
            _disc(draw, spot, radius * (0.35 + 0.5 * share), _shade(color, 0.92))
    # Ombre au bord, chair, puis reflet.
    oval(1, 0, _shade(color, 0.82))
    oval(0.86, -0.08, color)
    if fruits.blush:
        oval(0.6, 0.2, fruits.blush)
    if fruits.radius > 0.05:
        red, green, blue = (round(c + 0.35 * (255 - c)) for c in color)
        oval(0.2, -0.4, (red, green, blue))
    if fruits.cup:
        size = 1.08
        box = [x - size * radius, y - size * tall, x + size * radius, y + size * tall]
        # Angles dans le sens horaire depuis la droite : le haut du fruit.
        draw.chord(box, 195, 345, fill=fruits.cup)


def _cluster(draw: ImageDraw.ImageDraw, fruits: Fruits, rng: Random) -> None:
    """Fruits en éventail sous l'attache."""
    margin = fruits.radius * max(1.35 if fruits.spikes else 1.1, fruits.stretch * 1.1)
    highest = min(0.9 - margin, (2.4 if fruits.neck else 1.2) * margin + 0.08)
    spread = min(0.6, 0.18 * (fruits.count - 1))
    places = []
    for index in range(fruits.count):
        turn = spread * ((2 * index + 1) / fruits.count - 1) + rng.uniform(-0.08, 0.08)
        x, y = _toward((0.5, 0), pi / 2 + turn, rng.uniform(highest, 0.97 - margin))
        places.append((SIZE * min(0.98 - margin, max(0.02 + margin, x)), SIZE * y))
    rng.shuffle(places)
    for place in places:
        draw.line([(SIZE / 2, 0), place], fill=PEDICEL, width=round(SIZE * 0.009))
    for place in places:
        _fruit(draw, fruits, place, rng)


def _fallen(
    draw: ImageDraw.ImageDraw,
    litter: Litter,
    center: Point,
    angle: float,
    size: float,
    rng: Random,
) -> None:
    """Un élément tombé. `size` : sa longueur, en part de la case."""
    shape = litter.shape
    if isinstance(shape, Fruits):
        _fruit(draw, shape._replace(radius=size / 2 / max(1, shape.stretch)), center, rng)
        return
    base = _toward(center, angle, -SIZE * size / 2)
    if litter.petiole:
        _draw_leaf(draw, shape._replace(length=size), base, angle, rng)
        return
    length = SIZE * size * rng.uniform(0.75, 1)
    color = _shade(shape.color, rng.uniform(0.75, 1.15))
    _blade(draw, shape, base, angle, length, color, rng.uniform(0.7, 1))


def _scatter(draw: ImageDraw.ImageDraw, litter: Litter, rng: Random) -> None:
    shape = litter.shape
    wide = isinstance(shape, Leaf) and (shape.fingers > 0 or shape.width > 0.4)
    # Rien ne touche le bord de la case.
    margin = 0.03 + (0.7 if wide else 0.55) * litter.size
    for _ in range(litter.count):
        center = SIZE * rng.uniform(margin, 1 - margin), SIZE * rng.uniform(margin, 1 - margin)
        _fallen(draw, litter, center, rng.uniform(0, 2 * pi), litter.size, rng)


def _alone(draw: ImageDraw.ImageDraw, litter: Litter, rng: Random) -> None:
    """Le même élément, seul au milieu de sa case, la pointe en bas."""
    size = ALONE_SIZE * (0.8 if isinstance(litter.shape, Leaf) and litter.shape.fingers else 1)
    _fallen(draw, litter, (SIZE / 2, SIZE / 2), pi / 2, size, rng)


def _bleed(image: Image.Image, color: Color) -> Image.Image:
    """Étend la couleur sous les pixels transparents, sinon les bords s'assombrissent de loin."""
    result = Image.new("RGBA", image.size, (*color, 255))
    for radius in (12, 4, 2):
        # Flou en couleurs prémultipliées, sinon les pixels transparents faussent la teinte.
        layer = image.convert("RGBa").filter(ImageFilter.GaussianBlur(radius)).convert("RGBA")
        layer.putalpha(layer.getchannel("A").point(lambda alpha: 255 if alpha > 24 else 0))
        result.alpha_composite(layer)
    result.alpha_composite(image)
    result.putalpha(image.getchannel("A"))
    return result


@cache
def foliage_png(name: str) -> bytes:
    """Image PNG d'un feuillage de `FOLIAGE`, toujours identique pour un même nom."""
    foliage = FOLIAGE[name]
    atlas = Image.new("RGBA", (2 * TILE, 2 * TILE), (0, 0, 0, 0))
    for index in range(4):
        rng = Random(f"{name}/{index}")
        tile = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        draw = ImageDraw.Draw(tile)
        if isinstance(foliage, Needles):
            _spray(draw, foliage, rng)
        elif isinstance(foliage, Blossoms):
            _bouquet(draw, foliage, rng)
        elif isinstance(foliage, Catkins):
            _catkins(draw, foliage, rng)
        elif isinstance(foliage, Fruits):
            _cluster(draw, foliage, rng)
        elif isinstance(foliage, Litter):
            (_scatter if index < SCATTERED_TILES else _alone)(draw, foliage, rng)
        else:
            _branchlet(draw, foliage, rng)
        small = tile.resize((TILE, TILE), Image.Resampling.LANCZOS)
        atlas.paste(small, (index % 2 * TILE, index // 2 * TILE))
    buffer = BytesIO()
    _bleed(atlas, foliage.color).save(buffer, "PNG", optimize=True)
    return buffer.getvalue()
