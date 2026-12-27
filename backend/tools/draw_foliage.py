"""Dessine les feuillages de `app/textures/`, d'après la description botanique des espèces.

Aucune photo libre convenable n'a été trouvée. Dans chaque case, l'attache est en haut au milieu
et la pousse descend. À relancer depuis `backend/` : `uv run python tools/draw_foliage.py`.
"""

from collections.abc import Callable
from math import cos, pi, radians, sin
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw, ImageFilter

TILE = 512
OVERSAMPLING = 4
SIZE = TILE * OVERSAMPLING
TEXTURES = Path(__file__).parents[1] / "app/textures"

Color = tuple[int, int, int]
Point = tuple[float, float]


def _birch_half_width(t: float) -> float:
    """Demi-largeur du limbe, de la base (0) à la pointe (1), pour une longueur de 1."""
    if t < 0.28:
        return 0.40 * sin(t / 0.28 * pi / 2) ** 0.75
    return 0.40 * ((1 - t) / 0.72) ** 1.25


def _shade(color: Color, factor: float) -> Color:
    return tuple(min(255, max(0, round(c * factor))) for c in color)


def _birch_leaf(
    image: Image.Image, base: tuple[float, float], angle: float, length: float, rng: Random
):
    """`angle` : direction de la pointe. `length` et `base` en pixels."""
    draw = ImageDraw.Draw(image)
    along = (cos(angle), sin(angle))
    across = (-along[1], along[0])
    # Une feuille vue de biais paraît plus étroite.
    tilt = rng.uniform(0.55, 1)
    color = _shade((92 + rng.randint(-8, 14), 132 + rng.randint(-8, 10), 44), rng.uniform(0.8, 1.1))

    def at(t: float, side: float) -> tuple[float, float]:
        return (
            base[0] + length * (along[0] * t + across[0] * side * tilt),
            base[1] + length * (along[1] * t + across[1] * side * tilt),
        )

    for side, light in ((-1, 0.93), (1, 1.07)):
        edge = []
        steps = 84
        for step in range(steps + 1):
            t = step / steps
            # Grandes dents au bout des nervures, petites dents entre elles.
            teeth = 0.030 * ((t * 7) % 1) + 0.016 * ((t * 21) % 1)
            edge.append(at(t, side * max(0, _birch_half_width(t) + teeth * (t > 0.12) * (1 - t))))
        draw.polygon([at(0, 0), *edge, at(1, 0)], fill=_shade(color, light))
    vein = _shade(color, 1.28)
    for index in range(1, 7):
        t = index / 7.6
        for side in (-1, 1):
            tip = min(0.97, t + 0.17)
            draw.line(
                [at(t, 0), at(tip, side * _birch_half_width(tip) * 0.9)],
                fill=vein,
                width=max(1, round(length * 0.009)),
            )
    draw.line([at(0, 0), at(0.97, 0)], fill=vein, width=max(2, round(length * 0.016)))


def _birch(seed: int) -> Image.Image:
    """Bouleau verruqueux : limbe triangulaire, pointe effilée, double dentelure."""
    rng = Random(seed)
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    sway, phase = rng.uniform(0.02, 0.05), rng.uniform(0, 2 * pi)

    def stem(t: float) -> tuple[float, float]:
        x = 0.5 + sway * (sin(phase + t * 4) - sin(phase))
        return x * SIZE, t * 0.76 * SIZE

    twig = (96, 62, 44)
    draw.line([stem(i / 30) for i in range(31)], fill=twig, width=round(SIZE * 0.007))
    leaves = []
    count = 13
    for index in range(count):
        side = 1 if index % 2 else -1
        t = 0.05 + 0.92 * index / (count - 1)
        angle = radians(90 - side * rng.uniform(28, 72) * (1 - 0.6 * (index == count - 1)))
        leaves.append((t, angle, SIZE * rng.uniform(0.19, 0.25) * (1 - 0.15 * t)))
        if index % 3 == 0:
            leaves.append((t, radians(90 + side * rng.uniform(20, 65)), SIZE * 0.18))
    rng.shuffle(leaves)
    for t, angle, length in leaves:
        x, y = stem(t)
        petiole = length * 0.28
        end = (x + petiole * cos(angle), y + petiole * sin(angle))
        draw.line([(x, y), end], fill=(120, 116, 58), width=round(SIZE * 0.004))
        _birch_leaf(image, end, angle + rng.uniform(-0.25, 0.25), length, rng)
    return image.resize((TILE, TILE), Image.Resampling.LANCZOS)


def _bleed(image: Image.Image) -> Image.Image:
    """Étend le vert sous les pixels transparents, sinon les bords s'assombrissent de loin."""
    result = Image.new("RGBA", image.size, (88, 124, 42, 255))
    for radius in (24, 8, 3):
        # Flou en couleurs prémultipliées, sinon les pixels transparents faussent la teinte.
        layer = image.convert("RGBa").filter(ImageFilter.GaussianBlur(radius)).convert("RGBA")
        layer.putalpha(layer.getchannel("A").point(lambda alpha: 255 if alpha > 24 else 0))
        result.alpha_composite(layer)
    result.alpha_composite(image)
    result.putalpha(image.getchannel("A"))
    return result


def _canvas(height: int = SIZE) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGBA", (SIZE, height), (0, 0, 0, 0))
    return image, ImageDraw.Draw(image)


def _reduced(image: Image.Image) -> Image.Image:
    size = (image.width // OVERSAMPLING, image.height // OVERSAMPLING)
    return image.resize(size, Image.Resampling.LANCZOS)


def _toward(point: Point, angle: float, distance: float) -> Point:
    return point[0] + distance * cos(angle), point[1] + distance * sin(angle)


def _curve(start: Point, angle: float, length: float, bend: float, steps: int = 16) -> list[Point]:
    """Trait courbe ; `bend` est la rotation totale, en radians."""
    points = [start]
    for step in range(steps):
        points.append(_toward(points[-1], angle + bend * step / steps, length / steps))
    return points


def _stroke(draw: ImageDraw.ImageDraw, points: list[Point], color: Color, start: float, end: float):
    """Trait effilé, de largeur `start` à `end`."""
    for index, (a, b) in enumerate(zip(points, points[1:], strict=False)):
        width = start + (end - start) * index / (len(points) - 1)
        draw.line([a, b], fill=color, width=max(1, round(width)))
        draw.ellipse(
            [b[0] - width / 2, b[1] - width / 2, b[0] + width / 2, b[1] + width / 2], color
        )


def _blade(
    draw: ImageDraw.ImageDraw,
    base: Point,
    angle: float,
    length: float,
    color: Color,
    half_width: Callable[[float], float],
    tilt: float = 1,
    teeth: int = 0,
    veins: int = 0,
) -> None:
    """Feuille ou foliole : deux moitiés de teinte différente, dents et nervures facultatives."""
    along, across = (cos(angle), sin(angle)), (-sin(angle), cos(angle))

    def at(t: float, side: float) -> Point:
        return (
            base[0] + length * (along[0] * t + across[0] * side * tilt),
            base[1] + length * (along[1] * t + across[1] * side * tilt),
        )

    steps = max(12, teeth * 4)
    for side, light in ((-1, 0.9), (1, 1.1)):
        edge = []
        for step in range(steps + 1):
            t = step / steps
            tooth = 0.035 * (t * teeth % 1) * (0.05 < t < 0.97) if teeth else 0
            edge.append(at(t, side * (half_width(t) + tooth)))
        draw.polygon([at(0, 0), *edge, at(1, 0)], fill=_shade(color, light))
    if veins:
        vein = _shade(color, 1.25)
        for index in range(1, veins + 1):
            t = index / (veins + 1.5)
            for side in (-1, 1):
                tip = min(0.96, t + 0.14)
                end = at(tip, side * half_width(tip) * 0.88)
                draw.line([at(t, 0), end], fill=vein, width=max(1, round(length * 0.01)))
        draw.line([at(0, 0), at(0.96, 0)], fill=vein, width=max(2, round(length * 0.02)))


def _grey_willow(seed: int) -> Image.Image:
    """Saule cendré : feuilles ovales, plus larges vers le bout, gris-vert, au revers pâle."""
    rng = Random(100 + seed)
    image, draw = _canvas()
    stem = _curve(
        (SIZE / 2, 0), pi / 2 + rng.uniform(-0.1, 0.1), SIZE * 0.76, rng.uniform(-0.3, 0.3)
    )
    _stroke(draw, stem, (104, 88, 72), SIZE * 0.012, SIZE * 0.005)
    order = list(range(17))
    rng.shuffle(order)
    for index in order:
        t = 0.04 + 0.95 * index / 16
        x, y = stem[min(16, round(t * 16))]
        side = 1 if index % 2 else -1
        angle = pi / 2 - side * rng.uniform(0.45, 1.15) * (1 - 0.75 * (index > 14))
        pale = rng.random() < 0.22
        color = (
            (148, 160, 132) if pale else (108 + rng.randint(-8, 10), 127 + rng.randint(-9, 9), 82)
        )
        length = SIZE * rng.uniform(0.17, 0.235)
        _blade(
            draw,
            _toward((x, y), angle, length * 0.08),
            angle + rng.uniform(-0.2, 0.2),
            length,
            _shade(color, rng.uniform(0.85, 1.1)),
            lambda t: 0.235 * sin(pi * min(1, t**1.35)) ** 0.7,
            tilt=rng.uniform(0.65, 1),
            veins=6,
        )
    return _reduced(image)


def _broom(seed: int) -> Image.Image:
    """Genêt à balais : tiges vertes dressées, folioles minuscules, fleurs jaunes en mai et juin."""
    rng = Random(200 + seed)
    image, draw = _canvas()
    flowers = []
    main = _curve((SIZE / 2, 0), pi / 2, SIZE * 0.93, rng.uniform(-0.12, 0.12))
    stems = [main]
    for index in range(9):
        side = 1 if index % 2 else -1
        start = main[1 + index]
        length = (SIZE * 0.95 - start[1]) * rng.uniform(0.72, 0.98)
        bend = side * rng.uniform(0.15, 0.4)
        stems.append(_curve(start, pi / 2 - side * rng.uniform(0.3, 0.52), length, bend))
    for stem in stems:
        green = _shade((78, 112, 46), rng.uniform(0.85, 1.15))
        _stroke(draw, stem, green, SIZE * 0.0105, SIZE * 0.005)
        for index in range(1, len(stem)):
            for _ in range(2):
                angle = pi / 2 + rng.choice((-1, 1)) * rng.uniform(0.4, 1.1)
                for turn in (-0.5, 0, 0.5):
                    size = SIZE * rng.uniform(0.018, 0.028)
                    leaf = _shade((94, 130, 56), rng.uniform(0.85, 1.15))
                    _blade(
                        draw, stem[index], angle + turn, size, leaf, lambda t: 0.25 * sin(pi * t)
                    )
            if index > 5 and rng.random() < (0.42 if seed % 2 else 0.05):
                flowers.append((stem[index], rng.choice((-1, 1))))
    for point, side in flowers:
        angle = pi / 2 - side * rng.uniform(0.5, 1.1)
        size = SIZE * rng.uniform(0.042, 0.056)
        center = _toward(point, angle, size * 0.6)
        yellow = _shade((240, 196, 28), rng.uniform(0.9, 1.05))
        for turn, scale, light in ((-0.75, 0.9, 0.93), (0.75, 0.9, 0.97), (0, 1.05, 1.04)):
            petal = _shade(yellow, light)
            _blade(
                draw, center, angle + turn, size * scale, petal, lambda t: 0.4 * sin(pi * t) ** 0.6
            )
    return _reduced(image)


def _rush(seed: int) -> Image.Image:
    """Jonc diffus : tiges rondes sans feuilles, inflorescence brune sur le côté, sous la pointe."""
    rng = Random(300 + seed)
    image, draw = _canvas()
    for index in range(15):
        lean = (index / 14 - 0.5) * 0.62 + rng.uniform(-0.05, 0.05)
        length = SIZE * rng.uniform(0.7, 0.97)
        start = (SIZE * (0.5 + (index / 14 - 0.5) * 0.12), 0)
        stem = _curve(start, pi / 2 - lean * 0.6, length, -lean * rng.uniform(0.3, 1), 24)
        color = _shade((82, 116, 50), rng.uniform(0.75, 1.15))
        _stroke(draw, stem, color, SIZE * 0.0125, SIZE * 0.0045)
        dry = _shade((158, 132, 76), rng.uniform(0.9, 1.1))
        _stroke(draw, stem[-3:], dry, SIZE * 0.005, SIZE * 0.003)
        if rng.random() < 0.35:
            x, y = stem[19]
            side = rng.choice((-1, 1))
            for _ in range(26):
                dx, dy = side * abs(rng.gauss(0.011, 0.011)) * SIZE, rng.gauss(0, 0.013) * SIZE
                r = SIZE * rng.uniform(0.003, 0.0055)
                brown = _shade((134, 96, 52), rng.uniform(0.75, 1.25))
                draw.line([(x, y), (x + dx, y + dy)], fill=brown, width=3)
                draw.ellipse([x + dx - r, y + dy - r, x + dx + r, y + dy + r], brown)
    return _reduced(image)


def _bracken(seed: int) -> Image.Image:
    """Fougère aigle : fronde triangulaire, trois fois divisée, au bout d'un long pétiole nu."""
    rng = Random(400 + seed)
    height = 2 * SIZE
    image, draw = _canvas(height)
    rachis = _curve((SIZE / 2, 0), pi / 2, height * 0.985, rng.uniform(-0.04, 0.04), 60)
    pairs = 17
    for index in range(pairs):
        t = 0.3 + 0.68 * (index / (pairs - 1)) ** 0.82
        base = rachis[round(t * 60)]
        reach = (
            SIZE * 0.485 * (1 - index / pairs) ** 0.85 * (0.9 if index == 0 else 1) + SIZE * 0.012
        )
        for side in (-1, 1):
            angle = pi / 2 - side * (1.32 - 0.42 * index / pairs + rng.uniform(-0.05, 0.05))
            pinna = _curve(base, angle, reach, side * 0.28, 40)
            shade = rng.uniform(0.86, 1.1)
            green = _shade((108, 150, 58), shade)
            _stroke(draw, pinna, _shade((128, 142, 66), shade), SIZE * 0.006, SIZE * 0.002)
            count = max(4, round(reach / SIZE * 40))
            for step in range(count):
                share = (step + 0.6) / count
                origin = pinna[min(40, round(share * 40))]
                # Longueur d'une pinnule : la moitié au plus de l'écart entre deux pennes.
                size = SIZE * 0.088 * (1 - share) ** 0.7 * (1 - 0.55 * index / pairs) + SIZE * 0.008
                for half in (-1, 1):
                    turn = angle + side * 0.28 * share + half * 1.2
                    _blade(
                        draw,
                        origin,
                        turn,
                        size,
                        _shade(green, rng.uniform(0.92, 1.08)),
                        lambda t: 0.17 * (1 - t) ** 0.6 * (0.72 + 0.28 * abs(sin(t * 5 * pi))),
                    )
    _stroke(draw, rachis, (138, 138, 72), SIZE * 0.017, SIZE * 0.003)
    return _reduced(image)


def _bramble(seed: int) -> Image.Image:
    """Ronce : tige rougeâtre, feuilles de trois à cinq folioles dentées, quelques fleurs."""
    rng = Random(500 + seed)
    image, draw = _canvas()
    stem = _curve((SIZE / 2, 0), pi / 2, SIZE * 0.72, rng.uniform(-0.35, 0.35))
    _stroke(draw, stem, (122, 74, 58), SIZE * 0.014, SIZE * 0.007)
    for index in (0, 3, 1, 4, 2):
        x, y = stem[1 + round(index * 3.7)]
        side = 1 if index % 2 else -1
        angle = pi / 2 - side * (0.2 if index == 4 else rng.uniform(0.75, 1.15))
        hub = _toward((x, y), angle, SIZE * 0.075)
        _stroke(draw, [(x, y), hub], (128, 104, 62), SIZE * 0.006, SIZE * 0.005)
        green = _shade(
            (80 + rng.randint(-6, 12), 116 + rng.randint(-8, 10), 50), rng.uniform(0.85, 1.12)
        )
        turns = (-1.9, 1.9, -0.95, 0.95, 0) if rng.random() < 0.6 else (-1.25, 1.25, 0)
        for turn in turns:
            size = SIZE * (0.2 - 0.034 * abs(turn))
            _blade(
                draw,
                _toward(hub, angle + turn, SIZE * 0.012),
                angle + turn,
                size,
                _shade(green, rng.uniform(0.9, 1.1)),
                lambda t: 0.33 * sin(pi * t**0.8) ** 0.8,
                tilt=rng.uniform(0.8, 1),
                teeth=11,
                veins=6,
            )
    if seed == 1:
        for _ in range(5):
            x, y = (
                stem[-1][0] + rng.uniform(-0.09, 0.09) * SIZE,
                stem[-1][1] + rng.uniform(0, 0.16) * SIZE,
            )
            for petal in range(5):
                angle = petal * 2 * pi / 5
                _blade(
                    draw,
                    (x, y),
                    angle,
                    SIZE * 0.036,
                    (238, 226, 230),
                    lambda t: 0.42 * sin(pi * t) ** 0.6,
                )
            r = SIZE * 0.009
            draw.ellipse([x - r, y - r, x + r, y + r], (196, 186, 110))
    return _reduced(image)


def _save(name: str, tiles: list[Image.Image], columns: int) -> None:
    width, height = tiles[0].size
    atlas = Image.new("RGBA", (columns * width, len(tiles) // columns * height), (0, 0, 0, 0))
    for index, tile in enumerate(tiles):
        atlas.paste(tile, (index % columns * width, index // columns * height))
    _bleed(atlas).save(TEXTURES / f"{name}.png", optimize=True)


def main() -> None:
    _save("birch_leaves", [_birch(seed) for seed in range(1, 5)], 2)
    for name, draw in (
        ("grey_willow_leaves", _grey_willow),
        ("broom_stems", _broom),
        ("rush_stems", _rush),
        ("bramble_leaves", _bramble),
    ):
        _save(name, [draw(seed) for seed in range(4)], 2)
    _save("bracken_fronds", [_bracken(seed) for seed in range(2)], 2)


if __name__ == "__main__":
    main()
