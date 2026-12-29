"""Réglages 3D des espèces : port, écorce et feuilles, d'après leur description botanique.

Changer une valeur impose d'incrémenter `ASSET_CATALOG_VERSION`.
"""

from math import sqrt

from app.assets import Material
from app.conifers import ConiferModel
from app.growth import CardShape
from app.seasons import SEASONS
from app.shrubs import BROOM, GREY_WILLOW, ShrubModel
from app.trees import BIRCH, TreeModel

# Écorces déjà présentes, que chaque espèce teinte à sa couleur.
FURROWED = GREY_WILLOW.bark
# À bandes horizontales, comme le cerisier.
BANDED = BIRCH.bark
SMOOTH = BROOM.bark

CARD = CardShape(image_half_width=0.42, half_width=0.42)


def _foliage(image: str, roughness: float = 0.75) -> Material:
    """Image de `app.foliage`."""
    return Material(
        name=image.replace("_", "-"),
        color_image=f"{image}.png",
        roughness=roughness,
        alpha_cutoff=0.4,
        double_sided=True,
        seasons=SEASONS.get(image),
    )


def _rounded(share: float) -> float:
    """Couronne en boule, la plus large vers le tiers de sa hauteur."""
    return sqrt(max(0.04, 1 - ((share - 0.35) / 0.67) ** 2))


def _tall(share: float) -> float:
    """Couronne haute et ovale, la plus large à mi-hauteur."""
    return sqrt(max(0.05, 1 - ((share - 0.45) / 0.57) ** 2))


def _open(share: float) -> float:
    """Couronne évasée des petits fruitiers."""
    return 0.7 + 0.3 * share / 0.4 if share < 0.4 else 1 - 0.65 * (share - 0.4) / 0.6


_BROADLEAF = BIRCH._replace(
    bark=FURROWED,
    card=CARD,
    crown_shape=_rounded,
    trunk_radius_ratio=0.013,
    crown_base_ratio=0.2,
    primary_count=26,
    primary_angles_deg=(75, 35),
    primary_lift=(0.4, 0.1),
    secondary_spacing_m=0.24,
    twig_spacing_m=0.22,
    twig_length_m=(0.3, 0.7),
    twig_droop_per_m=0.4,
    sprig_spacing_m=0.13,
    sprig_rise=0.1,
    trunk_tint=(1, 0.95, 0.88),
    base_tint=(0.7, 0.65, 0.6),
    twig_tint=(0.5, 0.42, 0.34),
)
_FRUIT = _BROADLEAF._replace(
    bark=BANDED,
    crown_shape=_open,
    crown_base_ratio=0.25,
    primary_count=18,
    primary_angles_deg=(65, 32),
    trunk_tint=(0.16, 0.12, 0.1),
    base_tint=(0.1, 0.08, 0.07),
    twig_tint=(0.15, 0.08, 0.06),
)

TREE_MODELS: dict[str, TreeModel] = {
    "betula-pendula": BIRCH,
    # Large et noueux, branches presque horizontales.
    "quercus-robur": _BROADLEAF._replace(
        leaves=_foliage("oak_leaves"),
        trunk_radius_ratio=0.016,
        primary_angles_deg=(84, 35),
        sprig_length_m=0.4,
    ),
    "castanea-sativa": _BROADLEAF._replace(
        leaves=_foliage("chestnut_leaves", 0.6),
        trunk_radius_ratio=0.015,
        sprig_length_m=0.5,
        sprig_spacing_m=0.17,
        sprig_rise=-0.1,
        trunk_tint=(0.9, 0.78, 0.66),
    ),
    "juglans-regia": _BROADLEAF._replace(
        leaves=_foliage("walnut_leaves"),
        primary_count=22,
        sprig_length_m=0.6,
        sprig_spacing_m=0.2,
        trunk_tint=(1, 1, 0.98),
        base_tint=(0.85, 0.82, 0.78),
    ),
    # Grand et élancé, branches montantes ; le gui s'y installe.
    "populus": _BROADLEAF._replace(
        leaves=_foliage("poplar_leaves", 0.55),
        crown_shape=_tall,
        trunk_radius_ratio=0.011,
        crown_base_ratio=0.22,
        primary_count=32,
        primary_angles_deg=(54, 24),
        sprig_length_m=0.34,
        sprig_rise=-0.15,
        trunk_tint=(0.95, 0.93, 0.86),
        mistletoe_from_m=12,
    ),
    # Couronne claire, écorce grise.
    "fraxinus-excelsior": _BROADLEAF._replace(
        leaves=_foliage("ash_leaves"),
        crown_shape=_tall,
        trunk_radius_ratio=0.012,
        crown_base_ratio=0.25,
        primary_count=22,
        primary_angles_deg=(62, 28),
        sprig_length_m=0.55,
        sprig_spacing_m=0.18,
        trunk_tint=(0.95, 0.97, 0.9),
        base_tint=(0.75, 0.75, 0.68),
        twig_tint=(0.55, 0.55, 0.48),
    ),
    # Feuillage argenté, rameaux souples et jaunâtres.
    "salix-alba": _BROADLEAF._replace(
        leaves=_foliage("white_willow_leaves", 0.6),
        crown_base_ratio=0.15,
        trunk_radius_ratio=0.015,
        primary_count=28,
        primary_angles_deg=(60, 28),
        twig_droop_per_m=1.4,
        sprig_length_m=0.4,
        sprig_rise=-0.25,
        twig_tint=(0.6, 0.5, 0.24),
    ),
    # Tronc brun rouge à bandes, branches montantes, feuilles pendantes.
    "prunus-avium": _FRUIT._replace(
        leaves=_foliage("cherry_leaves", 0.65),
        crown_shape=_rounded,
        crown_base_ratio=0.2,
        primary_count=24,
        primary_angles_deg=(62, 28),
        sprig_length_m=0.38,
        sprig_rise=-0.4,
        trunk_tint=(0.32, 0.17, 0.13),
        base_tint=(0.16, 0.1, 0.08),
    ),
    "prunus-domestica": _FRUIT._replace(leaves=_foliage("plum_leaves"), sprig_length_m=0.28),
    "prunus-domestica-syriaca": _FRUIT._replace(
        leaves=_foliage("mirabelle_leaves"),
        crown_shape=_rounded,
        primary_count=22,
        primary_angles_deg=(72, 35),
        sprig_length_m=0.24,
        sprig_spacing_m=0.11,
    ),
    # Bas, très ouvert, feuilles longues et retombantes.
    "prunus-persica": _FRUIT._replace(
        leaves=_foliage("peach_leaves", 0.65),
        crown_base_ratio=0.18,
        primary_angles_deg=(62, 40),
        sprig_length_m=0.36,
        sprig_rise=-0.3,
        trunk_tint=(0.24, 0.14, 0.1),
        twig_tint=(0.22, 0.1, 0.05),
    ),
    # Étroit, en pyramide, branches dressées.
    "pyrus-communis": _FRUIT._replace(
        bark=FURROWED,
        leaves=_foliage("pear_leaves", 0.55),
        crown_shape=BIRCH.crown_shape,
        primary_count=24,
        primary_angles_deg=(48, 22),
        sprig_length_m=0.28,
        trunk_tint=(0.8, 0.74, 0.68),
        base_tint=(0.6, 0.55, 0.5),
        twig_tint=(0.5, 0.38, 0.3),
    ),
    # Ramifié presque dès le sol, écorce lisse et grise, grandes feuilles.
    "ficus-carica": _BROADLEAF._replace(
        bark=SMOOTH,
        leaves=_foliage("fig_leaves"),
        crown_base_ratio=0.08,
        primary_count=16,
        primary_angles_deg=(76, 38),
        sprig_length_m=0.5,
        sprig_spacing_m=0.18,
        trunk_tint=(0.32, 0.3, 0.26),
        base_tint=(0.24, 0.22, 0.19),
        twig_tint=(0.2, 0.18, 0.12),
    ),
    # Élancé et peu ramifié, feuilles en éventail serrées sur les branches.
    "ginkgo-biloba": _BROADLEAF._replace(
        leaves=_foliage("ginkgo_leaves"),
        crown_shape=BIRCH.crown_shape,
        trunk_radius_ratio=0.011,
        primary_count=22,
        primary_angles_deg=(66, 38),
        twig_length_m=(0.2, 0.45),
        sprig_length_m=0.28,
        sprig_spacing_m=0.1,
        trunk_tint=(0.95, 0.9, 0.82),
    ),
    # Souvent à plusieurs troncs ; ici des branches basses et dressées.
    "cercidiphyllum-japonicum": _BROADLEAF._replace(
        leaves=_foliage("katsura_leaves"),
        crown_base_ratio=0.1,
        trunk_radius_ratio=0.011,
        primary_count=30,
        primary_angles_deg=(52, 24),
        sprig_length_m=0.28,
        sprig_spacing_m=0.11,
        trunk_tint=(0.9, 0.76, 0.62),
        twig_tint=(0.5, 0.3, 0.22),
    ),
}

CONIFER_MODELS: dict[str, ConiferModel] = {
    # Cône régulier, branches horizontales relevées au bout, aiguilles bleutées.
    "picea-sitchensis": ConiferModel(
        bark=FURROWED,
        needles=_foliage("sitka_needles", 0.65),
        card=CARD._replace(curl=0.15),
        trunk_radius_ratio=0.013,
        crown_base_ratio=0.05,
        whorl_spacing_m=0.45,
        whorl_size=6,
        branch_angles_deg=(98, 52),
        branch_lift=(-0.1, 0.7),
        taper=0.9,
        sprig_spacing_m=0.12,
        sprig_length_m=0.65,
        sprig_rise=-0.2,
        trunk_tint=(0.85, 0.74, 0.68),
        branch_tint=(0.6, 0.5, 0.42),
    ),
    # Plus étroit, écorce brun rouge, rameaux en cordelettes retombantes.
    "cryptomeria-japonica": ConiferModel(
        bark=FURROWED,
        needles=_foliage("cryptomeria_needles", 0.75),
        card=CARD._replace(curl=0.25),
        trunk_radius_ratio=0.014,
        crown_base_ratio=0.06,
        whorl_spacing_m=0.36,
        whorl_size=5,
        branch_angles_deg=(86, 42),
        branch_lift=(-0.3, 0.6),
        taper=0.7,
        sprig_spacing_m=0.1,
        sprig_length_m=0.5,
        sprig_rise=-0.45,
        trunk_tint=(1, 0.6, 0.42),
        branch_tint=(0.7, 0.45, 0.32),
    ),
}

_SHRUB = GREY_WILLOW._replace(card=CARD, sprig_spacing_m=0.09, sprig_rise=0.25)

SHRUB_MODELS: dict[str, ShrubModel] = {
    "cytisus-scoparius": BROOM,
    # Le genêt, en plus trapu et plus serré ; des épines au lieu de longues tiges souples.
    "ulex-europaeus": BROOM._replace(
        foliage=_foliage("gorse_stems", 0.85),
        card=CARD,
        stem_count=16,
        stem_angles_deg=(4, 58),
        max_width_ratio=1.4,
        branch_spacing_m=0.15,
        bare_ratio=0.12,
        sprig_length_m=0.3,
        sprig_rise=0.7,
        stem_tint=(0.2, 0.15, 0.09),
        twig_tint=(0.11, 0.15, 0.05),
    ),
    "salix-cinerea": GREY_WILLOW,
    # Longues tiges droites qui s'évasent depuis la souche.
    "corylus-avellana": _SHRUB._replace(
        bark=SMOOTH,
        foliage=_foliage("hazel_leaves", 0.85),
        stem_count=18,
        stem_angles_deg=(4, 44),
        branch_spacing_m=0.14,
        sprig_length_m=0.32,
        stem_tint=(0.24, 0.19, 0.14),
        twig_tint=(0.17, 0.12, 0.08),
    ),
    "sambucus-nigra": _SHRUB._replace(
        foliage=_foliage("elder_leaves"),
        stem_count=13,
        stem_angles_deg=(6, 56),
        branch_spacing_m=0.17,
        sprig_length_m=0.42,
        sprig_spacing_m=0.13,
        sprig_rise=0,
        stem_tint=(1, 0.92, 0.8),
        twig_tint=(0.7, 0.65, 0.5),
    ),
    "syringa-vulgaris": _SHRUB._replace(
        foliage=_foliage("lilac_leaves", 0.6),
        stem_count=14,
        stem_angles_deg=(4, 38),
        max_width_ratio=1.2,
        branch_spacing_m=0.13,
        sprig_length_m=0.3,
        sprig_rise=0.5,
        stem_tint=(0.9, 0.84, 0.76),
        twig_tint=(0.55, 0.47, 0.38),
    ),
    # Persistant : feuilles sombres et luisantes, écorce rougeâtre, peu de troncs.
    "arbutus-unedo": _SHRUB._replace(
        foliage=_foliage("arbutus_leaves", 0.45),
        stem_count=9,
        stem_angles_deg=(6, 48),
        bare_ratio=0.24,
        branch_spacing_m=0.09,
        sprig_length_m=0.26,
        sprig_spacing_m=0.075,
        sprig_rise=0.6,
        stem_tint=(1, 0.62, 0.44),
        twig_tint=(0.75, 0.32, 0.22),
    ),
    # Rameaux rouges.
    "cornus-sanguinea": _SHRUB._replace(
        bark=SMOOTH,
        foliage=_foliage("dogwood_leaves"),
        stem_count=20,
        stem_angles_deg=(4, 48),
        branch_spacing_m=0.12,
        sprig_length_m=0.27,
        stem_tint=(0.2, 0.09, 0.06),
        twig_tint=(0.3, 0.045, 0.035),
    ),
    # Longues baguettes dressées, garnies de feuilles étroites.
    "salix-viminalis": _SHRUB._replace(
        bark=SMOOTH,
        foliage=_foliage("osier_leaves", 0.7),
        stem_count=26,
        stem_angles_deg=(2, 27),
        max_width_ratio=1.1,
        branch_spacing_m=0.16,
        bare_ratio=0.08,
        sprig_length_m=0.42,
        sprig_rise=0.9,
        stem_tint=(0.27, 0.25, 0.09),
        twig_tint=(0.32, 0.32, 0.09),
    ),
    "amelanchier": _SHRUB._replace(
        bark=SMOOTH,
        foliage=_foliage("amelanchier_leaves"),
        stem_count=11,
        stem_angles_deg=(4, 40),
        max_width_ratio=1.2,
        bare_ratio=0.24,
        branch_spacing_m=0.12,
        sprig_length_m=0.22,
        sprig_spacing_m=0.075,
        stem_tint=(0.27, 0.25, 0.23),
        twig_tint=(0.18, 0.1, 0.08),
    ),
    "viburnum": _SHRUB._replace(
        bark=SMOOTH,
        foliage=_foliage("viburnum_leaves"),
        stem_count=15,
        stem_angles_deg=(4, 44),
        branch_spacing_m=0.1,
        sprig_length_m=0.26,
        sprig_spacing_m=0.08,
        stem_tint=(0.24, 0.18, 0.13),
        twig_tint=(0.24, 0.13, 0.08),
    ),
    # Bas et dense, petites feuilles au bout des rameaux.
    "rhododendron": _SHRUB._replace(
        bark=SMOOTH,
        foliage=_foliage("azalea_leaves", 0.6),
        stem_count=20,
        stem_angles_deg=(6, 64),
        max_width_ratio=1.8,
        branch_spacing_m=0.06,
        sprig_length_m=0.15,
        sprig_spacing_m=0.05,
        sprig_rise=0.7,
        stem_tint=(0.22, 0.16, 0.12),
        twig_tint=(0.2, 0.13, 0.08),
    ),
}
