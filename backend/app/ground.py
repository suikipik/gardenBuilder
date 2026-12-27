"""Sol en relief de la scène 3D : grille fine, eau creusée, surfaces découpées sur ses triangles.

Chaque surface est découpée sur les mêmes triangles, et la hauteur est linéaire dans chacun : deux
surfaces voisines ont exactement le même bord, sans fente. Fonctions pures et déterministes.
"""

from math import ceil, floor, sqrt
from typing import NamedTuple

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import LineString, Polygon, box
from shapely.geometry.base import BaseGeometry

from app.assets import Vertex
from app.models import DEFAULT_POND_DROP_M, DEFAULT_STREAM_DROP_M, Parcel, Terrain

Array = NDArray[np.float64]

STEP_M = 0.5
# Un très grand terrain a des triangles plus larges.
MAX_TRIANGLES = 250_000
# Les berges descendent d'un mètre tous les deux mètres.
BANK_SLOPE = 0.5


class Surface(NamedTuple):
    """Maillage dans le repère glTF : `y` vers le haut, l'ordonnée du plan devient `-z`."""

    positions: Array
    normals: Array
    indices: NDArray[np.int64]


class _Pond(NamedTuple):
    shape: Polygon
    level_m: float


class _Stream(NamedTuple):
    line: LineString
    shape: BaseGeometry
    # Distance depuis l'amont et niveau de l'eau en chaque point de la ligne.
    along_m: Array
    levels_m: Array


class Ground:
    def __init__(self, parcel: Parcel, terrain: Terrain) -> None:
        self._origin = np.array(terrain.origin_m)
        coarse = np.array(terrain.heights_m)
        rows, columns = coarse.shape
        width, height = (columns - 1) * terrain.spacing_m, (rows - 1) * terrain.spacing_m
        wanted = max(STEP_M, sqrt(2 * width * height / MAX_TRIANGLES))
        parts = max(1, ceil(terrain.spacing_m / STEP_M - 1e-6))
        if wanted > STEP_M:
            parts = max(1, floor(terrain.spacing_m / wanted))
        self._step = terrain.spacing_m / parts
        # Les nœuds du relief restent des nœuds de la grille fine.
        x, y = np.arange((columns - 1) * parts + 1), np.arange((rows - 1) * parts + 1)
        by_row = np.array([np.interp(x, np.arange(columns) * parts, row) for row in coarse])
        self._heights = np.array(
            [np.interp(y, np.arange(rows) * parts, column) for column in by_row.T]
        ).T
        self.extent = box(*self._origin, *(self._origin + (width, height)))
        self._nodes = np.stack(np.meshgrid(x, y), axis=-1) * self._step + self._origin
        self._dig(parcel)
        across, up = (np.gradient(self._heights, self._step, axis=axis) for axis in (1, 0))
        self._normals = np.stack((-across, np.ones_like(across), up), axis=-1)

        # Deux triangles par maille, séparés par la diagonale qui monte vers la droite.
        a, b, c, d = (
            self._nodes[j, i].reshape(-1, 2)
            for j, i in (
                (slice(-1), slice(-1)),
                (slice(-1), slice(1, None)),
                (slice(1, None), slice(1, None)),
                (slice(1, None), slice(-1)),
            )
        )
        self._corners = np.concatenate((np.stack((a, b, c), 1), np.stack((a, c, d), 1)))
        self._triangles = shapely.polygons(self._corners)

    def _sample(self, values: Array, points: Array) -> Array:
        """Valeur linéaire dans chaque triangle ; hors du relief, celle du bord."""
        rows, columns = self._heights.shape
        place = np.clip((points - self._origin) / self._step, 0, (columns - 1, rows - 1))
        i, j = np.minimum(np.floor(place).astype(int), (columns - 2, rows - 2)).T
        u, v = (place - np.stack((i, j), 1)).T
        if values.ndim == 3:
            u, v = u[:, None], v[:, None]
        a, b, c, d = values[j, i], values[j, i + 1], values[j + 1, i + 1], values[j + 1, i]
        return np.where(u >= v, a + u * (b - a) + v * (c - b), a + v * (d - a) + u * (c - d))

    def heights(self, points: Array) -> Array:
        return self._sample(self._heights, points)

    def height(self, x: float, y: float) -> float:
        return float(self.heights(np.array([[x, y]]))[0])

    def drape(self, positions: list[Vertex], x: float, y: float) -> list[Vertex]:
        """Fait suivre le sol à une plante posée en (x, y), sommet par sommet."""
        points = np.array(positions)
        ground = self.heights(np.column_stack((x + points[:, 0], y - points[:, 2])))
        points[:, 1] += ground - self.height(x, y)
        return [tuple(point) for point in points.tolist()]

    def surface(self, shape: BaseGeometry, *, water: bool = False) -> Surface | None:
        """Découpe une surface du plan sur les triangles du sol."""
        shapely.prepare(shape)
        left, bottom, right, top = shape.bounds
        low, high = self._corners.min(1), self._corners.max(1)
        near = np.flatnonzero(((high >= (left, bottom)) & (low <= (right, top))).all(1))
        near = near[shapely.intersects(shape, self._triangles[near])]
        inside = shapely.covers(shape, self._triangles[near])
        pieces = shapely.intersection(self._triangles[near[~inside]], shape)
        cut = shapely.get_parts(shapely.constrained_delaunay_triangles(shapely.get_parts(pieces)))
        points = np.concatenate(
            (
                self._corners[near[inside]].reshape(-1, 2),
                shapely.get_coordinates(cut).reshape(-1, 4, 2)[:, :3].reshape(-1, 2),
            )
        )
        # Les sommets communs, au micromètre près, ne sont écrits qu'une fois.
        unique, corners = np.unique(np.round(points, 6) @ np.array([1, 1j]), return_inverse=True)
        points = np.column_stack((unique.real, unique.imag))
        indices = corners.reshape(-1, 3)
        a, b, c = (points[indices[:, n]] for n in range(3))
        area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        indices[area < 0] = indices[area < 0][:, ::-1]
        indices = indices[np.abs(area) > 1e-9]
        if not len(indices):
            return None
        used, indices = np.unique(indices, return_inverse=True)
        points = points[used]
        if water:
            normals = np.tile([0.0, 1.0, 0.0], (len(points), 1))
        else:
            normals = self._sample(self._normals, points)
            normals /= np.linalg.norm(normals, axis=1, keepdims=True)
        positions = np.column_stack((points[:, 0], self.heights(points), -points[:, 1]))
        return Surface(positions, normals, indices.ravel())

    def _dig(self, parcel: Parcel) -> None:
        """Creuse mares et ruisseaux, que le modèle de terrain ne montre pas."""
        # Un triangle qui touche l'eau a ses trois sommets à moins de cette distance.
        reach = self._step * sqrt(2) * 1.001
        ponds, streams = self._water(parcel, reach)
        if not ponds and not streams:
            return
        nodes = shapely.points(self._nodes)
        dug = self._heights.copy()
        wet = []
        # Une mare l'emporte sur le ruisseau qui la traverse : sa surface reste horizontale.
        for water in (*streams, *ponds):
            distance = shapely.distance(nodes, water.shape)
            if isinstance(water, _Stream):
                place = shapely.line_locate_point(water.line, nodes)
                level = np.interp(place, water.along_m, water.levels_m)
            else:
                level = np.full(distance.shape, water.level_m)
            dug = np.minimum(dug, level + np.maximum(0, distance - reach) * BANK_SLOPE)
            wet.append((distance <= reach, level))
        for near, level in wet:
            dug[near] = level[near]
        self._heights = dug

    def _water(self, parcel: Parcel, reach: float) -> tuple[list[_Pond], list[_Stream]]:
        """Niveau de l'eau : horizontal dans une mare, jamais montant vers l'aval d'un ruisseau."""
        shapes, levels = [], []
        for zone in parcel.zones:
            if zone.type != "pond" or not self.extent.intersects(Polygon(zone.polygon)):
                continue
            shape = Polygon(zone.polygon)
            drop = DEFAULT_POND_DROP_M if zone.water_drop_m is None else zone.water_drop_m
            shore = shapely.get_coordinates(shapely.segmentize(shape.exterior, self._step))
            shapes.append(shape)
            levels.append(self.heights(shore).min() - drop)
        streams = []
        for stream in parcel.watercourses:
            line = LineString(stream.path)
            if not self.extent.intersects(line):
                continue
            drop = DEFAULT_STREAM_DROP_M if stream.water_drop_m is None else stream.water_drop_m
            along = np.linspace(0, line.length, ceil(line.length / self._step) + 1)
            middle = shapely.get_coordinates(shapely.line_interpolate_point(line, along))
            direction = np.gradient(middle, axis=0)
            length = np.linalg.norm(direction, axis=1, keepdims=True)
            side = direction[:, ::-1] * (-1, 1) / np.where(length, length, 1) * stream.width_m / 2
            banks = [self.heights(middle + offset) for offset in (0 * side, side, -side)]
            shape = line.buffer(stream.width_m / 2)
            streams.append(_Stream(line, shape, along, np.min(banks, axis=0) - drop))

        # Deux eaux qui se touchent ont le même niveau. Les niveaux ne font que baisser, parmi un
        # nombre fini de valeurs : la boucle s'arrête.
        crossings = [
            [
                shapely.distance(shape, shapely.line_interpolate_point(s.line, s.along_m))
                <= reach + shapely.distance(s.line, shapely.boundary(s.shape))
                for s in streams
            ]
            for shape in shapes
        ]
        before = None
        while levels != before:
            before = levels.copy()
            for i, shape in enumerate(shapes):
                for j in range(i):
                    if shape.distance(shapes[j]) <= 2 * reach:
                        levels[i] = levels[j] = min(levels[i], levels[j])
            for n, stream in enumerate(streams):
                profile = stream.levels_m
                for i in range(len(shapes)):
                    near = crossings[i][n]
                    profile[near] = np.minimum(profile[near], levels[i])
                np.minimum.accumulate(profile, out=profile)
                for i in range(len(shapes)):
                    if crossings[i][n].any():
                        levels[i] = min(levels[i], profile[crossings[i][n]].min())
        return [_Pond(s, level) for s, level in zip(shapes, levels, strict=True)], streams
