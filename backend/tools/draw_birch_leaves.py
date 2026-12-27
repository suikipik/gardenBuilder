"""Dessine `app/textures/birch_leaves.png` : quatre rameaux de bouleau verruqueux.

Aucune photo libre de feuilles de Betula pendula n'a été trouvée ; celles-ci sont dessinées
d'après leur description botanique : limbe triangulaire, pointe effilée, double dentelure.
À relancer depuis `backend/` : `uv run python tools/draw_birch_leaves.py`.
"""

from math import cos, pi, radians, sin
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw, ImageFilter

TILE = 512
OVERSAMPLING = 4
SIZE = TILE * OVERSAMPLING
OUTPUT = Path(__file__).parents[1] / "app/textures/birch_leaves.png"

Color = tuple[int, int, int]


def _half_width(t: float) -> float:
    """Demi-largeur du limbe, de la base (0) à la pointe (1), pour une longueur de 1."""
    if t < 0.28:
        return 0.40 * sin(t / 0.28 * pi / 2) ** 0.75
    return 0.40 * ((1 - t) / 0.72) ** 1.25


def _shade(color: Color, factor: float) -> Color:
    return tuple(min(255, max(0, round(c * factor))) for c in color)


def _leaf(image: Image.Image, base: tuple[float, float], angle: float, length: float, rng: Random):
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
            edge.append(at(t, side * max(0, _half_width(t) + teeth * (t > 0.12) * (1 - t))))
        draw.polygon([at(0, 0), *edge, at(1, 0)], fill=_shade(color, light))
    vein = _shade(color, 1.28)
    for index in range(1, 7):
        t = index / 7.6
        for side in (-1, 1):
            tip = min(0.97, t + 0.17)
            draw.line(
                [at(t, 0), at(tip, side * _half_width(tip) * 0.9)],
                fill=vein,
                width=max(1, round(length * 0.009)),
            )
    draw.line([at(0, 0), at(0.97, 0)], fill=vein, width=max(2, round(length * 0.016)))


def _sprig(seed: int) -> Image.Image:
    """Rameau attaché en haut de l'image et pendant vers le bas."""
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
        _leaf(image, end, angle + rng.uniform(-0.25, 0.25), length, rng)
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


def main() -> None:
    atlas = Image.new("RGBA", (2 * TILE, 2 * TILE), (0, 0, 0, 0))
    for index in range(4):
        atlas.paste(_sprig(index + 1), (index % 2 * TILE, index // 2 * TILE))
    _bleed(atlas).save(OUTPUT, optimize=True)


if __name__ == "__main__":
    main()
