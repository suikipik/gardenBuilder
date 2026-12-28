"""Calage GPS du plan, et import d'un modèle de terrain : fichiers ASC en Lambert-93.

Tout se passe ici : aucune position n'est envoyée à un service.
"""

from datetime import UTC, datetime
from math import atan2, atanh, ceil, cos, exp, hypot, radians, sin, sqrt
from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

from app.models import (
    MAX_TERRAIN_NODES,
    ControlPoint,
    GeoPoint,
    Georeference,
    GeoreferenceState,
    Point,
    Terrain,
)

Array = NDArray[np.float64]

DEFAULT_SOURCE = "RGE ALTI (IGN)"
MAX_TERRAIN_BYTES = 30 * 1024 * 1024
MAX_TERRAIN_FILES = 9
SPACING_M = 2
# Abords visibles autour de la parcelle.
MARGIN_M = 20
# Les altitudes sont arrondies à 0,1 m : sans lissage, un sol en pente douce ferait des marches.
# Écart type d'une moyenne pondérée qui porte sur 5 m environ.
SMOOTHING_M = 2
# Avec un GPS à quelques mètres près, des repères plus proches donneraient une rotation au hasard.
MIN_GEOREFERENCE_SPREAD_M = 10


class TerrainError(Exception):
    pass


class Tile(NamedTuple):
    # Centre de la case en bas à gauche.
    x0: float
    y0: float
    cell_m: float
    # Lignes du sud au nord ; NaN sans donnée.
    heights: Array


def to_lambert93(latitude_deg: float, longitude_deg: float) -> Point:
    """Projection officielle de la France métropolitaine, sur l'ellipsoïde GRS80."""
    e, n, c = 0.0818191910428158, 0.7256077650532670, 11754255.426096
    sine = sin(radians(latitude_deg))
    radius = c * exp(-n * (atanh(sine) - e * atanh(e * sine)))
    angle = n * radians(longitude_deg - 3)
    return 700000 + radius * sin(angle), 12655612.049876 - radius * cos(angle)


def read_asc(content: bytes) -> Tile:
    """Lit une grille au format texte « ESRI ASCII », celui du RGE ALTI."""
    if len(content) > MAX_TERRAIN_BYTES:
        raise TerrainError("Un fichier de relief dépasse 30 Mo.")
    try:
        words = content.decode("ascii").split()
        header: dict[str, float] = {}
        while len(words) > 2 * len(header) and words[2 * len(header)][0].isalpha():
            index = 2 * len(header)
            header[words[index].lower()] = float(words[index + 1])
        columns, rows, cell = int(header["ncols"]), int(header["nrows"]), header["cellsize"]
        x0, y0 = (
            header[f"{axis}llcenter"]
            if f"{axis}llcenter" in header
            else header[f"{axis}llcorner"] + cell / 2
            for axis in "xy"
        )
        values = np.array(words[2 * len(header) :], dtype=float)
        if min(columns, rows) < 1 or not 0 < cell < 1000 or len(values) != columns * rows:
            raise ValueError
    except (ValueError, KeyError, IndexError, OverflowError) as error:
        raise TerrainError("Relief illisible. Choisissez les fichiers .asc du RGE ALTI.") from error
    values[(values == header.get("nodata_value", -99999)) | ~np.isfinite(values)] = np.nan
    # Le fichier commence par la ligne la plus au nord.
    return Tile(x0, y0, cell, values.reshape(rows, columns)[::-1])


def _assemble(tiles: list[Tile], low: Array, high: Array) -> Tile:
    """Réunit la partie utile des dalles, d'un coin à l'autre en Lambert-93."""
    first = tiles[0]
    cell, start = first.cell_m, np.array([first.x0, first.y0])
    begin = np.floor((low - start) / cell).astype(int)
    columns, rows = np.ceil((high - start) / cell).astype(int) - begin + 1
    heights = np.full((rows, columns), np.nan)
    for tile in tiles:
        shift = (np.array([tile.x0, tile.y0]) - start) / cell - begin
        left, bottom = np.round(shift).astype(int)
        if abs(tile.cell_m - cell) > 1e-6 or np.abs(shift - (left, bottom)).max() > 0.01:
            raise TerrainError("Ces fichiers de relief n'ont pas la même grille.")
        height, width = tile.heights.shape
        x = slice(max(0, left), max(0, min(columns, left + width)))
        y = slice(max(0, bottom), max(0, min(rows, bottom + height)))
        if x.start >= x.stop or y.start >= y.stop:
            continue
        part = tile.heights[y.start - bottom : y.stop - bottom, x.start - left : x.stop - left]
        known = ~np.isnan(part)
        heights[y, x][known] = part[known]
    x0, y0 = start + begin * cell
    return Tile(x0, y0, cell, heights)


def _smooth(tile: Tile) -> Array:
    """Moyenne pondérée par une gaussienne ; au bord, seules les cases connues comptent."""
    reach = ceil(3 * SMOOTHING_M / tile.cell_m)
    kernel = np.exp(-((np.arange(-reach, reach + 1) * tile.cell_m / SMOOTHING_M) ** 2) / 2)

    def blur(values: Array) -> Array:
        for axis in (0, 1):
            padded = np.pad(values, [(reach, reach) if a == axis else (0, 0) for a in (0, 1)])
            windows = np.lib.stride_tricks.sliding_window_view(padded, len(kernel), axis)
            values = windows @ kernel
        return values

    known = ~np.isnan(tile.heights)
    # Soustraire une altitude proche évite de perdre en précision.
    base = np.nanmean(tile.heights) if known.any() else 0
    total = blur(np.where(known, tile.heights - base, 0))
    weight = blur(known.astype(float))
    return np.where(known, base + total / np.where(known, weight, 1), np.nan)


def _interpolate(tile: Tile, heights: Array, x: Array, y: Array) -> Array:
    column, row = (x - tile.x0) / tile.cell_m, (y - tile.y0) / tile.cell_m
    i = np.clip(np.floor(column).astype(int), 0, heights.shape[1] - 2)
    j = np.clip(np.floor(row).astype(int), 0, heights.shape[0] - 2)
    u, v = column - i, row - j
    return (1 - v) * ((1 - u) * heights[j, i] + u * heights[j, i + 1]) + v * (
        (1 - u) * heights[j + 1, i] + u * heights[j + 1, i + 1]
    )


class Fit(NamedTuple):
    """Rotation puis translation, du plan vers le Lambert-93. L'échelle du plan est conservée."""

    angle: float
    shift: Array
    error_m: float

    def to_lambert93(self, points: Array) -> Array:
        return points @ self._turn().T + self.shift

    def to_plan(self, points: Array) -> Array:
        return (points - self.shift) @ self._turn()

    def _turn(self) -> Array:
        return np.array([[cos(self.angle), -sin(self.angle)], [sin(self.angle), cos(self.angle)]])


def fit_points(points: list[ControlPoint]) -> Fit:
    """Meilleure superposition des repères, au sens des moindres carrés."""
    if len(points) < 2:
        raise TerrainError("Placez au moins deux repères GPS sur la photo.")
    plan = np.array([point.position_m for point in points])
    ground = np.array([to_lambert93(p.latitude_deg, p.longitude_deg) for p in points])
    a, b = plan - plan.mean(0), ground - ground.mean(0)
    if min(hypot(*np.ptp(side, axis=0)) for side in (a, b)) < 1:
        raise TerrainError("Les repères GPS sont trop proches les uns des autres.")
    angle = atan2((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum(), (a * b).sum())
    turned = Fit(angle, np.zeros(2), 0)
    shift = ground.mean(0) - turned.to_lambert93(plan).mean(0)
    residuals = turned.to_lambert93(plan) + shift - ground
    return Fit(angle, shift, sqrt((residuals**2).sum(1).mean()))


def check_georeference(points: list[ControlPoint]) -> None:
    fit_points(points)
    plan = np.array([point.position_m for point in points])
    ground = np.array([to_lambert93(p.latitude_deg, p.longitude_deg) for p in points])
    if min(hypot(*np.ptp(side, axis=0)) for side in (plan, ground)) < MIN_GEOREFERENCE_SPREAD_M:
        raise TerrainError(
            f"Prenez des repères éloignés d'au moins {MIN_GEOREFERENCE_SPREAD_M} m,"
            " si possible aux deux bouts du terrain."
        )


def describe_georeference(georeference: Georeference) -> GeoreferenceState:
    return GeoreferenceState(
        calibrated_at=georeference.calibrated_at,
        point_count=len(georeference.control_points),
        fit_error_m=round(fit_points(georeference.control_points).error_m, 2),
    )


def locate(georeference: Georeference, points: list[GeoPoint]) -> list[Point]:
    """Positions sur le plan, en mètres, de lieux donnés par le GPS."""
    if not points:
        return []
    ground = np.array([to_lambert93(p.latitude_deg, p.longitude_deg) for p in points])
    plan = fit_points(georeference.control_points).to_plan(ground)
    return [(x, y) for x, y in np.round(plan, 2).tolist()]


def build_terrain(
    files: list[bytes], points: list[ControlPoint], boundary: list[Point], source: str
) -> Terrain:
    fit = fit_points(points)
    corners = np.array(boundary)
    origin = np.round(corners.min(0) - MARGIN_M, 2)
    size = corners.max(0) + MARGIN_M - origin
    # Un très grand terrain a une grille plus large, pour que ses copies restent légères.
    spacing = max(SPACING_M, ceil(10 * sqrt(size[0] * size[1] / (0.9 * MAX_TERRAIN_NODES))) / 10)
    columns, rows = np.ceil(size / spacing).astype(int) + 1
    if columns * rows > MAX_TERRAIN_NODES:
        raise TerrainError("La parcelle est trop allongée ou trop grande pour importer un relief.")
    x, y = np.meshgrid(np.arange(columns) * spacing, np.arange(rows) * spacing)
    nodes = fit.to_lambert93(np.column_stack((x.ravel(), y.ravel())) + origin)

    tiles = [read_asc(content) for content in files]
    around = 3 * SMOOTHING_M + 2 * tiles[0].cell_m
    tile = _assemble(tiles, nodes.min(0) - around, nodes.max(0) + around)
    heights = _interpolate(tile, _smooth(tile), nodes[:, 0], nodes[:, 1])
    if np.isnan(heights).any():
        raise TerrainError(
            f"Le relief ne couvre pas la parcelle et ses abords sur {MARGIN_M} m."
            " Vérifiez les points GPS ou ajoutez les dalles voisines."
        )
    relative = np.round(heights - heights.min(), 2).reshape(rows, columns)
    return Terrain(
        origin_m=tuple(origin.tolist()),
        spacing_m=spacing,
        heights_m=relative.tolist(),
        source=source,
        imported_on=datetime.now(UTC).date(),
        fit_error_m=round(fit.error_m, 2),
    )
