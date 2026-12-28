"""Croissance animée : formes plus jeunes d'une plante construite à sa taille finale.

Toutes les formes ont les mêmes sommets : rien n'apparaît ni ne disparaît brusquement.
Un arbre pousse par ses extrémités (`tree_forms`). Les autres plantes s'étirent (`today`) : leurs
branches s'allongent, les feuilles gardent leur taille ; une partie naît peu à peu,
sinon une jeune plante aurait autant de feuilles qu'une grande. Fonctions pures et déterministes.
"""

from collections.abc import Sequence

import numpy as np

from app.assets import Vertex
from app.growth import GOLDEN_RATIO, GrowingTree, Mesh, vigor
from app.models import PlantGrowth

# Couverts dont l'image porte une tige ou une fronde entière : elle grandit avec la plante.
WHOLE_STEMS = {"juncus-effusus-01", "pteridium-aquilinum-01"}
# Écart admis avec les dimensions simulées.
TOLERANCE = 0.01
MIN_MOVE_M = 1e-3


def yearly_progress(growth: PlantGrowth) -> list[float] | None:
    """Avancement de 0 à 1, une valeur par an ; rien si la plante ne grandit plus.

    Hauteur et couronne comblent chaque année la même part de leur écart : un seul avancement
    donne donc les deux.
    """
    sizes = max(growth.height_m, growth.crown_diameter_m, key=lambda size: size[-1] - size[0])
    total = sizes[-1] - sizes[0]
    if total < MIN_MOVE_M:
        return None
    return [(size - sizes[0]) / total for size in sizes]


def _size(points: np.ndarray) -> tuple[float, float]:
    """Hauteur, et diamètre moyen selon les deux axes horizontaux."""
    low, high = points.min(axis=0), points.max(axis=0)
    return high[1], (high[0] - low[0] + high[2] - low[2]) / 2


def leaf_numbers(anchors: np.ndarray) -> np.ndarray:
    """Numéro de la feuille de chaque sommet : ceux d'une feuille se suivent, à la même attache."""
    return np.cumsum(np.any(np.diff(anchors, axis=0, prepend=np.nan) != 0, axis=1))


def _present(anchors: np.ndarray, points: np.ndarray, share: float) -> np.ndarray:
    """Sommets des feuilles déjà sorties, réparties régulièrement dans la plante."""
    leaf = leaf_numbers(anchors)
    # Celles du sommet et des bords donnent ses dimensions à la plante, toute sa croissance.
    edges = leaf[np.concatenate((points.argmax(axis=0), points[:, (0, 2)].argmin(axis=0)))]
    return (leaf * GOLDEN_RATIO % 1 < share) | np.isin(leaf, edges)


def today(key: str, meshes: list[Mesh], height_m: float, crown_m: float) -> list[list[Vertex]]:
    """Sommets de la plante ramenée à une taille plus petite, dans le même ordre."""
    anchors = np.concatenate([np.array(mesh.anchors, dtype=float) for mesh in meshes])
    offsets = np.concatenate([np.array(mesh.positions, dtype=float) for mesh in meshes]) - anchors
    # Un bois a des matières opaques, un feuillage des images découpées.
    foliage = np.concatenate(
        [np.full(len(m.positions), m.material.alpha_cutoff is not None) for m in meshes]
    )
    leafy = foliage & (key not in WHOLE_STEMS)
    height, crown = _size(anchors + offsets)

    # Comme dans une scène fixe, le feuillage est à peu près proportionnel à la charpente.
    height_share, crown_share = height_m / height, crown_m / crown
    share = crown_share**2 if key in WHOLE_STEMS else (height_share * crown_share) ** 0.5
    offsets[foliage] *= _present(anchors[foliage], (anchors + offsets)[foliage], share)[:, None]

    leaf = 1.0
    while True:
        up, across = height_m / height, crown_m / crown
        for _ in range(12):
            # Le bois s'affine avec la hauteur ; une tige entière raccourcit aussi.
            slim = min(1, up)
            wide = np.where(leafy, leaf, slim * leaf if key in WHOLE_STEMS else slim)
            tall = np.where(leafy, leaf, slim)
            around = np.stack((wide, tall, wide), axis=1)
            points = anchors * (across, up, across) + offsets * around
            top, width = _size(points)
            if abs(top / height_m - 1) < TOLERANCE and abs(width / crown_m - 1) < TOLERANCE:
                break
            up, across = up * height_m / top, across * crown_m / width
        else:
            # Des feuilles entières dépasseraient d'une si petite plante : elles rapetissent.
            leaf *= 0.8
            if leaf > 0.05:
                continue
        break
    ends = np.cumsum([len(mesh.positions) for mesh in meshes])[:-1]
    return [part.tolist() for part in np.split(points, ends)]


def form_years(growth: PlantGrowth) -> list[int]:
    """Années dont la forme est enregistrée : moins nombreuses si l'arbre change peu."""
    last = len(growth.height_m) - 1
    young = growth.height_m[-1] >= 1.5 * growth.height_m[0]
    shares = (0, 0.2, 0.4, 0.7, 1) if young else (0, 0.4, 1)
    return sorted({round(last * share) for share in shares})


def form_weights(progress: list[float], years: list[int]) -> list[list[float]]:
    """Part de chaque forme, la première exceptée : une ligne par an."""
    rows = []
    for year, done in enumerate(progress):
        after = next(index for index in range(1, len(years)) if year <= years[index])
        low, high = progress[years[after - 1]], progress[years[after]]
        share = (done - low) / (high - low) if high > low else 1.0
        row = [0.0] * len(years)
        row[after - 1], row[after] = 1 - share, share
        rows.append(row[1:])
    return rows


class _Tree:
    """Tableaux tirés d'un arbre à sa taille finale, pour le ramener à un âge plus jeune."""

    def __init__(self, tree: GrowingTree) -> None:
        self.crown = tree.crown
        branches = tree.branches
        index = {branch.path: rank for rank, branch in enumerate(branches)}
        # Tracé des branches ; les lignes courtes sont complétées par des zéros, jamais lus.
        self.counts = np.array([len(branch.points) for branch in branches])
        self.lines = np.zeros((len(branches), self.counts.max(), 3))
        for rank, branch in enumerate(branches):
            self.lines[rank, : len(branch.points)] = branch.points
        steps = np.linalg.norm(np.diff(self.lines, axis=1), axis=2)
        inside = np.arange(steps.shape[1]) < (self.counts - 1)[:, None]
        self.lengths = np.maximum((steps * inside).sum(axis=1), 1e-6)
        self.roots = self.lines[:, 0]
        self.tips = self.lines[np.arange(len(branches)), self.counts - 1]
        self.parents = np.array([index.get(branch.parent, 0) for branch in branches])
        self.starts = np.array([branch.start for branch in branches], dtype=float)

        # Branches du tronc, puis leurs ramifications, puis les rameaux feuillés de ces dernières.
        limb = np.array([branch.parent == "trunk" for branch in branches])
        leafy = np.array([branch.leafy for branch in branches])
        self.is_twig = leafy & ~limb
        self.limbs = np.flatnonzero(limb)
        self.forks = np.flatnonzero(~limb & ~leafy)[1:]  # sans le tronc, toujours premier
        self.twigs = np.flatnonzero(self.is_twig)
        self.brief = [branch.brief_reach > 0 for branch in branches]
        # Plus grande portée de chaque branche du tronc, en part du rayon final de la couronne.
        self.reaches = [b.brief_reach or tree.crown.width(b.start) for b in branches]

        meshes = tree.meshes
        places = [place for mesh in meshes for place in mesh.places]
        self.branch = np.array([index[path] for path, _ in places])
        self.share = np.array([share for _, share in places])
        self.anchors = np.concatenate([np.array(mesh.anchors, dtype=float) for mesh in meshes])
        points = np.concatenate([np.array(mesh.positions, dtype=float) for mesh in meshes])
        self.offsets = points - self.anchors
        self.is_leaf = np.concatenate(
            [np.full(len(m.positions), m.material.alpha_cutoff is not None) for m in meshes]
        )
        self.leaf_m = np.linalg.norm(self.offsets[self.is_leaf], axis=1).max()

    def _at(self, branches: np.ndarray, shares: np.ndarray) -> np.ndarray:
        """Point de chaque branche à une fraction de son tracé."""
        steps = self.counts[branches] - 1
        position = np.clip(shares, 0, 1) * steps
        low = np.minimum(position.astype(int), steps - 1)
        before, after = self.lines[branches, low], self.lines[branches, low + 1]
        return before + (after - before) * (position - low)[:, None]

    def shape(self, tall: float, wide: float, crown_m: float) -> np.ndarray:
        """Sommets quand tronc et couronne ont ces parts de leur taille finale.

        Le bois déjà formé ne bouge pas : seul ce qui dépasse le bout actuel d'une branche y est
        ramené, sans épaisseur. `crown_m` : diamètre final de la couronne.
        """
        # Part déjà poussée de chaque branche, et vigueur de ses feuilles.
        grown, alive = np.zeros(len(self.counts)), np.ones(len(self.counts))
        grown[0] = tall
        for limb in self.limbs:
            start = self.starts[limb]
            level = start / tall
            if level >= 1:
                continue
            reach = wide * self.crown.width(level) / self.reaches[limb]
            # Près de la cime, une jeune pousse a déjà une petite longueur.
            reach = max(reach, 0.15 * wide * crown_m / self.lengths[limb])
            born = min(1, (1 - level) / min(0.04, 1 - start))
            if self.brief[limb]:
                alive[limb] = vigor(level, max(self.crown.base, start))
            grown[limb] = min(1, reach) * born * alive[limb]
        forks, twigs = self.forks, self.twigs
        carrier = self.parents[forks]
        starts = self.starts[forks]
        grown[forks] = np.clip((grown[carrier] - starts) / np.maximum(1 - starts, 1e-6), 0, 1)
        alive[forks] = alive[carrier]

        # Bout actuel de chaque branche. Pas encore née, elle attend au bout de celle qui la porte.
        ends = np.zeros((len(self.counts), 3))
        ends[:1] = self._at(np.array([0]), grown[:1])
        for group in (self.limbs, forks):
            carrier = self.parents[group]
            reached = self.starts[group] <= grown[carrier]
            waiting = np.where(reached[:, None], self.roots[group], ends[carrier])
            current = self._at(group, grown[group])
            ends[group] = np.where(grown[group][:, None] > 0, current, waiting)

        # Les rameaux feuillés se renouvellent chaque année : ils garnissent toujours le bout.
        carrier, starts = self.parents[twigs], self.starts[twigs]
        carried = grown[carrier]
        slide = self._at(carrier, starts * carried) - self._at(carrier, starts)
        feet = np.zeros_like(ends)
        feet[twigs] = np.where(carried[:, None] > 0, self.roots[twigs] + slide, ends[carrier])
        sprouted = np.ones(len(self.counts))
        sprouted[twigs] = np.minimum(1, 2.5 * carried)
        length = np.minimum(1, np.maximum(wide, 0.3 * wide * crown_m / self.lengths[twigs]))
        grown[twigs] = length * sprouted[twigs]
        alive[twigs] = alive[carrier]

        branch, share = self.branch, self.share
        done = grown[branch]
        on_twig = self.is_twig[branch]
        # Le bourgeon du bout avance avec lui ; les autres feuilles restent où elles sont nées.
        bud = self.is_leaf & ~on_twig & (share > 0.999)
        formed = (done > 0) & (share <= done) & ~bud
        spots = np.where(formed[:, None], self.anchors, ends[branch])
        spots[bud] += ((self.anchors - self.tips[branch]) * done[:, None])[bud]
        moved = feet[branch] + (self.anchors - self.roots[branch]) * done[:, None]
        spots[on_twig] = moved[on_twig]

        # Une branche s'affine jusqu'à son bout actuel.
        left = 1 - share
        wood = np.where(left > 1e-6, (done - share) / np.maximum(left, 1e-6), done >= 1)
        leaf = np.where(bud, 10 * done, (done - share) / np.clip(left, 1e-6, 0.1))
        size = np.where(on_twig, np.where(self.is_leaf, sprouted[branch], done), wood)
        size = np.where(self.is_leaf & ~on_twig, leaf, size)
        # Sur un jeune plant étroit, les feuilles restent plus petites que la couronne.
        small = min(1, max(wide, 0.25 * wide * crown_m / self.leaf_m))
        size = np.clip(size, 0, 1) * np.where(self.is_leaf, small * alive[branch], 1)
        return spots + self.offsets * size[:, None]


def tree_forms(tree: GrowingTree, sizes: Sequence[tuple[float, float]]) -> list[list[list[Vertex]]]:
    """Sommets de l'arbre à chaque hauteur et couronne demandées ; la dernière est la finale."""
    source = _Tree(tree)
    ends = np.cumsum([len(mesh.positions) for mesh in tree.meshes])[:-1]
    final_height, final_crown = sizes[-1]
    forms = []
    for height_m, crown_m in sizes[:-1]:
        tall, wide = min(1, height_m / final_height), min(1, crown_m / final_crown)
        for _ in range(12):
            points = source.shape(tall, wide, final_crown)
            top, width = _size(points)
            if abs(top / height_m - 1) < TOLERANCE and abs(width / crown_m - 1) < TOLERANCE:
                break
            # Les feuilles dépassent des branches : on ajuste par approches.
            tall, wide = min(1, tall * height_m / top), min(1.5, wide * crown_m / width)
        # Le petit écart restant est comblé par échelle.
        forms.append(points * (crown_m / width, height_m / top, crown_m / width))
    # À la fin, seules les branches provisoires diffèrent de l'arbre fixe : elles ont disparu.
    forms.append(source.shape(1, 1, final_crown))
    return [[part.tolist() for part in np.split(points, ends)] for points in forms]
