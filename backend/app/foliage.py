"""Feuillages dessinés au moment du rendu, d'après la description botanique des espèces.

Chaque image a quatre cases de deux colonnes. L'attache est en haut au milieu, la pousse descend.
Les images de `app/textures/` viennent, elles, de `tools/draw_foliage.py`.
Changer un dessin impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from functools import cache
from io import BytesIO
from math import atan2, cos, log, pi, sin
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
    # Folioles d'une feuille composée, en nombre impair.
    leaflets: int = 0
    stem: Color = (104, 84, 60)


class Needles(NamedTuple):
    """Rameau de conifère, garni d'aiguilles des deux côtés."""

    color: Color
    length: float
    # Angle des petits rameaux avec l'axe, en radians.
    angle: float
    shoots: int
    stem: Color = (112, 84, 56)


FOLIAGE: dict[str, Leaf | Needles] = {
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
    "bamboo_leaves.png": Leaf(
        (112, 146, 62), 0.34, 0.08, 0.3, count=10, veins=0, stem=(128, 138, 70)
    ),
    "sitka_needles.png": Needles((78, 112, 96), 0.055, 0.85, 11),
    "cryptomeria_needles.png": Needles((88, 122, 62), 0.038, 0.5, 9, stem=(96, 116, 58)),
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
            turn = (index - middle) * 0.62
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
        length = SIZE * 0.44 * (1 - 0.75 * share) * rng.uniform(0.85, 1.05)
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


def _bleed(image: Image.Image, color: Color) -> Image.Image:
    """Étend le vert sous les pixels transparents, sinon les bords s'assombrissent de loin."""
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
        else:
            _branchlet(draw, foliage, rng)
        small = tile.resize((TILE, TILE), Image.Resampling.LANCZOS)
        atlas.paste(small, (index % 2 * TILE, index // 2 * TILE))
    buffer = BytesIO()
    _bleed(atlas, foliage.color).save(buffer, "PNG", optimize=True)
    return buffer.getvalue()
