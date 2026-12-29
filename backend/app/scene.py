"""Transforme un RenderSpec en scène GLB (glTF 2.0 binaire). Fonction pure et déterministe.

Repère glTF : x vers la droite, y vers le haut, donc y de la parcelle devient -z.
Toute modification du résultat doit incrémenter `GENERATOR_VERSION`.
"""

import json
import struct
from functools import cache
from io import BytesIO
from itertools import pairwise
from math import cos, sin
from pathlib import Path

import numpy as np
from PIL import Image
from shapely import constrained_delaunay_triangles, union_all
from shapely.geometry import LineString, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient

from app.assets import ASSETS, Material, Vertex, revolve
from app.foliage import FOLIAGE, foliage_png
from app.ground import Ground, Surface
from app.grove import Stand, plant_groves, plant_thickets
from app.growth import Mesh, Youth
from app.litter import Carpet, Site, fruit_carpet, leaf_carpet, petal_carpet
from app.models import Parcel, PlantGrowth, RenderPlant, RenderSpec
from app.plants import DETAILED, GROWING, TREES, budgets, flowering_of, flowers_from_year
from app.seasons import EVERGREEN_GROWTH, GROWTH_CURVE, Months, growing_months
from app.sprouting import (
    form_weights,
    form_years,
    leaf_numbers,
    today,
    tree_forms,
    yearly_progress,
)

GENERATOR_VERSION = "0.12.0"

# Teintes moyennes des sols en herbe ; le viewer y ajoute les brins et les saisons.
GROUND_COLOR = "#8ba35f"
# Abords de la parcelle, visibles seulement s'il y a un relief.
SURROUNDINGS_COLOR = "#869a62"
WATER_COLOR = "#3f8fc4"
ZONE_COLORS = {
    "terrace": "#c98a5b",
    "bed": "#8a5a44",
    "lawn": "#74a24c",
    "pond": WATER_COLOR,
    "meadow": "#a0a858",
    "scrub": "#8f8557",
    "path": "#c9c4ae",
    "woodland": "#4d6b45",
}

# Rythme de la croissance animée.
SECONDS_PER_YEAR = 5

# Mélange les rangs des feuilles, sans lien avec l'ordre où elles naissent (`GOLDEN_RATIO`).
SEASON_RATIO = 0.7548776662

TEXTURES_DIR = Path(__file__).parent / "textures"
_MEDIA_TYPES = {".jpg": "image/jpeg", ".png": "image/png"}

_FLOAT, _UINT, _USHORT, _UBYTE = 5126, 5125, 5123, 5121
_ARRAY_BUFFER, _ELEMENT_BUFFER = 34962, 34963
_INSTANCING = "EXT_mesh_gpu_instancing"


class UnknownAssetError(Exception):
    pass


def _image(name: str) -> bytes:
    return foliage_png(name) if name in FOLIAGE else (TEXTURES_DIR / name).read_bytes()


def _linear(color: str) -> list[float]:
    """Convertit une couleur sRGB hexadécimale en couleur linéaire, comme l'attend glTF."""
    channels = (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return [
        *(round(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4, 5) for c in channels),
        1,
    ]


@cache
def _luminance(name: str) -> float:
    """Luminance linéaire moyenne des points visibles d'une image de feuillage."""
    with Image.open(BytesIO(_image(name))) as image:
        pixels = np.asarray(image.convert("RGBA"), dtype=float) / 255
    colors = pixels[pixels[..., 3] > 0.5][:, :3]
    linear = np.where(colors <= 0.04045, colors / 12.92, ((colors + 0.055) / 1.055) ** 2.4)
    return round(float((linear @ (0.2126, 0.7152, 0.0722)).mean()), 4)


class _Glb:
    """Assemble les maillages dans un seul tampon binaire."""

    def __init__(self) -> None:
        self._binary = bytearray()
        self._views: list[dict] = []
        self._accessors: list[dict] = []
        self._materials: dict[str | Material, int] = {}
        self._images: dict[str, int] = {}
        self._meshes: list[dict] = []
        self._nodes: list[dict] = []
        self._channels: list[dict] = []
        self._samplers: list[dict] = []
        self._times: dict[tuple[int, Months], int] = {}
        self._extensions: list[str] = []

    def _view(self, data: bytes, **view) -> int:
        self._views.append(
            {"buffer": 0, "byteOffset": len(self._binary), "byteLength": len(data), **view}
        )
        # Chaque bloc commence sur un multiple de 4 octets, comme l'exige glTF.
        self._binary += data + bytes(-len(data) % 4)
        return len(self._views) - 1

    def _accessor(self, values: list, code: str, target: int, **accessor) -> int:
        view = self._view(struct.pack(f"<{len(values)}{code}", *values), target=target)
        self._accessors.append({"bufferView": view, "byteOffset": 0, **accessor})
        return len(self._accessors) - 1

    def _positions(self, vertices: list[Vertex]) -> int:
        # Bornes calculées en simple précision, comme les sommets enregistrés.
        stored = [struct.unpack("<3f", struct.pack("<3f", *vertex)) for vertex in vertices]
        return self._accessor(
            [value for vertex in stored for value in vertex],
            "f",
            _ARRAY_BUFFER,
            componentType=_FLOAT,
            type="VEC3",
            count=len(stored),
            min=[min(axis) for axis in zip(*stored, strict=True)],
            max=[max(axis) for axis in zip(*stored, strict=True)],
        )

    def _indices(self, indices: list[int], *, short: bool = False) -> int:
        return self._accessor(
            indices,
            "H" if short else "I",
            _ELEMENT_BUFFER,
            componentType=_USHORT if short else _UINT,
            type="SCALAR",
            count=len(indices),
        )

    def _material(self, material: str | Material) -> int:
        return self._materials.setdefault(material, len(self._materials))

    def _grown(self, before: list[Vertex], later: list[list[Vertex]]) -> dict:
        """Cibles de déformation : ce qui sépare la forme d'aujourd'hui de chacune des suivantes."""
        targets = []
        for after in later:
            moves = np.array(after, dtype=float) - np.array(before, dtype=float)
            targets.append({"POSITION": self._positions(moves.tolist())})
        return {"targets": targets}

    def _add_primitives(self, name: str, primitives: list[dict]) -> int:
        targets = max(len(primitive.get("targets", ())) for primitive in primitives)
        weights = {"weights": [0] * targets} if targets else {}
        self._meshes.append({"name": name, "primitives": primitives, **weights})
        return len(self._meshes) - 1

    def add_mesh(
        self,
        name: str,
        parts: list[tuple[str, list[Vertex], list[int]]],
        grown: list[list[list[Vertex]]] | None = None,
    ) -> int:
        """`grown` : si la plante est animée, ses formes suivantes, chacune partie par partie."""
        primitives = []
        for index, (color, vertices, indices) in enumerate(parts):
            # Sans normales, glTF impose un rendu à facettes : l'aspect low-poly voulu.
            primitives.append(
                {
                    "attributes": {"POSITION": self._positions(vertices)},
                    "indices": self._indices(indices),
                    "material": self._material(color),
                    **(self._grown(vertices, [form[index] for form in grown]) if grown else {}),
                }
            )
        return self._add_primitives(name, primitives)

    def add_surface(self, name: str, color: str, surface: Surface) -> int:
        def vectors(values, **bounds) -> int:
            view = self._view(values.astype("<f4").tobytes(), target=_ARRAY_BUFFER)
            self._accessors.append(
                {
                    "bufferView": view,
                    "byteOffset": 0,
                    "componentType": _FLOAT,
                    "type": "VEC3",
                    "count": len(values),
                    **bounds,
                }
            )
            return len(self._accessors) - 1

        stored = surface.positions.astype("<f4")
        primitive = {
            "attributes": {
                "POSITION": vectors(stored, min=stored.min(0).tolist(), max=stored.max(0).tolist()),
                "NORMAL": vectors(surface.normals),
            },
            # Deux octets par indice suffisent presque toujours : le fichier s'allège d'un quart.
            "indices": self._indices(surface.indices.tolist(), short=len(stored) < 65_535),
            "material": self._material(color),
        }
        self._meshes.append({"name": name, "primitives": [primitive]})
        return len(self._meshes) - 1

    def add_textured_mesh(
        self,
        name: str,
        parts: list[Mesh],
        grown: list[list[list[Vertex]]] | None = None,
        years: list[float] | None = None,
    ) -> int:
        """`grown` : comme pour `add_mesh`. `years` : année de chaque sommet d'un tapis au sol."""
        primitives = []
        for index, part in enumerate(parts):
            count = len(part.positions)
            attributes = {
                "POSITION": self._positions(part.positions),
                "NORMAL": self._accessor(
                    [value for normal in part.normals for value in normal],
                    "f",
                    _ARRAY_BUFFER,
                    componentType=_FLOAT,
                    type="VEC3",
                    count=count,
                ),
                "TEXCOORD_0": self._accessor(
                    [value for uv in part.uvs for value in uv],
                    "f",
                    _ARRAY_BUFFER,
                    componentType=_FLOAT,
                    type="VEC2",
                    count=count,
                ),
                "COLOR_0": self._accessor(
                    [
                        value
                        for color in part.colors
                        for value in (*(round(c * 255) for c in color), 255)
                    ],
                    "B",
                    _ARRAY_BUFFER,
                    componentType=_UBYTE,
                    normalized=True,
                    type="VEC4",
                    count=count,
                ),
            }
            if part.material.seasons or part.material.blooming:
                # Rang de chaque feuille ou bouquet : le premier sorti est le premier tombé.
                ranks = leaf_numbers(np.array(part.anchors, dtype=float)) * SEASON_RATIO % 1
                attributes["_RANK"] = self._accessor(
                    ranks.tolist(),
                    "f",
                    _ARRAY_BUFFER,
                    componentType=_FLOAT,
                    type="SCALAR",
                    count=count,
                )
            if years is not None:
                attributes["_YEAR"] = self._accessor(
                    years,
                    "f",
                    _ARRAY_BUFFER,
                    componentType=_FLOAT,
                    type="SCALAR",
                    count=count,
                )
            primitives.append(
                {
                    "attributes": attributes,
                    "indices": self._indices(part.indices, short=count < 65_535),
                    "material": self._material(part.material),
                    **(
                        self._grown(part.positions, [form[index] for form in grown])
                        if grown
                        else {}
                    ),
                }
            )
        return self._add_primitives(name, primitives)

    def add_node(self, name: str, mesh: int, **properties) -> None:
        self._nodes.append({"name": name, "mesh": mesh, **properties})

    def add_instances(self, name: str, mesh: int, stands: list[Stand], **properties) -> None:
        """Répète un maillage : la carte graphique dessine toutes ses copies d'un coup."""
        turns = [stand.turn_rad / 2 for stand in stands]
        attributes = {
            "TRANSLATION": ("VEC3", [v for s in stands for v in s.foot]),
            "ROTATION": ("VEC4", [v for turn in turns for v in (0, sin(turn), 0, cos(turn))]),
            "SCALE": ("VEC3", [v for s in stands for v in (s.scale,) * 3]),
        }
        described = {
            key: self._keys(values, kind, len(stands)) for key, (kind, values) in attributes.items()
        }
        self._extensions = [_INSTANCING]
        extensions = {_INSTANCING: {"attributes": described}}
        self.add_node(name, mesh, extensions=extensions, **properties)

    def animate(self, path: str, yearly: list[list[float]], growing: Months) -> None:
        """Anime le dernier nœud ajouté : `scale` ou `weights` (un poids par forme), par an.

        Chaque année va de janvier à décembre, et la plante ne pousse que pendant `growing`, au
        rythme de `GROWTH_CURVE`.
        """
        years = len(yearly)
        if (years, growing) not in self._times:
            start, end = growing
            steps = len(GROWTH_CURVE) - 1
            months = [start + (end - start) * step / steps for step in range(steps + 1)]
            moments = [year + month / 12 for year in range(years - 1) for month in months]
            times = [float(moment * SECONDS_PER_YEAR) for moment in (0, *moments, years - 1)]
            self._times[years, growing] = self._keys(
                times, "SCALAR", len(times), min=[0], max=[times[-1]]
            )
        # La taille de l'année passée tient jusqu'au printemps, la nouvelle dès la fin de l'été.
        keys = [yearly[0]]
        for before, after in pairwise(yearly):
            keys += [
                [low + (high - low) * share for low, high in zip(before, after, strict=True)]
                for share in GROWTH_CURVE
            ]
        keys.append(yearly[-1])
        values = [value for key in keys for value in key]
        # glTF range les poids à la suite, un par un ; une échelle est un vecteur par clé.
        kind, count = ("SCALAR", len(values)) if path == "weights" else ("VEC3", len(keys))
        output = self._keys(values, kind, count)
        self._channels.append(
            {
                "sampler": len(self._samplers),
                "target": {"node": len(self._nodes) - 1, "path": path},
            }
        )
        self._samplers.append(
            {"input": self._times[years, growing], "output": output, "interpolation": "LINEAR"}
        )

    def _keys(self, values: list[float], kind: str, count: int, **bounds) -> int:
        view = self._view(struct.pack(f"<{len(values)}f", *values))
        self._accessors.append(
            {"bufferView": view, "componentType": _FLOAT, "type": kind, "count": count, **bounds}
        )
        return len(self._accessors) - 1

    def _texture(self, image: str) -> dict:
        return {"index": self._images.setdefault(image, len(self._images))}

    def _describe(self, material: str | Material) -> dict:
        if isinstance(material, str):
            return {
                "name": material,
                "pbrMetallicRoughness": {
                    "baseColorFactor": _linear(material),
                    "metallicFactor": 0,
                    "roughnessFactor": 1,
                },
            }
        surface = {
            "metallicFactor": 0,
            "roughnessFactor": material.roughness,
        }
        if material.color_image:
            surface["baseColorTexture"] = self._texture(material.color_image)
        if material.roughness_image:
            surface["metallicRoughnessTexture"] = self._texture(material.roughness_image)
        result = {"name": material.name, "pbrMetallicRoughness": surface}
        if material.normal_image:
            result["normalTexture"] = self._texture(material.normal_image)
        if material.alpha_cutoff is not None:
            result |= {"alphaMode": "MASK", "alphaCutoff": material.alpha_cutoff}
        if material.double_sided:
            result["doubleSided"] = True
        if material.seasons:
            seasons = material.seasons
            result["extras"] = {
                "seasons": {
                    "out_months": seasons.out,
                    "turn_months": seasons.turn,
                    "fall_months": seasons.fall,
                    "kept_share": seasons.kept,
                    "color_linear": _linear(seasons.color)[:3],
                    # Clarté moyenne de l'image : la couleur d'automne en garde les nuances.
                    "luminance": _luminance(material.color_image),
                }
            }
        if material.blooming:
            blooming = material.blooming
            described = {
                "kind": blooming.kind,
                "open_months": blooming.open,
                "fade_months": blooming.fade,
            }
            if ripening := blooming.ripening:
                described["ripening"] = {
                    "turn_months": ripening.turn,
                    # Sans grossissement, la taille est constante.
                    "swell_months": ripening.swell,
                    "color_linear": _linear(ripening.color)[:3],
                    "luminance": _luminance(material.color_image),
                }
            result["extras"] = {"blooming": described}
        if material.falling:
            result["extras"]["falling"] = material.falling._asdict()
        return result

    def to_bytes(self) -> bytes:
        materials = [self._describe(material) for material in self._materials]
        images = [
            {
                "name": name,
                "mimeType": _MEDIA_TYPES[Path(name).suffix],
                "bufferView": self._view(_image(name)),
            }
            for name in self._images
        ]
        document = {
            "asset": {"version": "2.0", "generator": f"garden-builder {GENERATOR_VERSION}"},
            "scene": 0,
            "scenes": [{"nodes": list(range(len(self._nodes)))}],
            "nodes": self._nodes,
            "meshes": self._meshes,
            "materials": materials,
            "accessors": self._accessors,
            "bufferViews": self._views,
            "buffers": [{"byteLength": len(self._binary)}],
        }
        if self._extensions:
            document |= {
                "extensionsUsed": self._extensions,
                "extensionsRequired": self._extensions,
            }
        if self._channels:
            document["animations"] = [
                {"name": "growth", "channels": self._channels, "samplers": self._samplers}
            ]
        if images:
            # Sans échantillonneur, glTF répète l'image et laisse le viewer choisir le filtrage.
            document |= {
                "images": images,
                "textures": [{"source": index} for index in range(len(images))],
            }
        text = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        length = 12 + 8 + len(text) + 8 + len(self._binary)
        return b"".join(
            (
                struct.pack("<4sII", b"glTF", 2, length),
                struct.pack("<I4s", len(text), b"JSON"),
                text,
                struct.pack("<I4s", len(self._binary), b"BIN\0"),
                bytes(self._binary),
            )
        )


def _flat(geometry: BaseGeometry) -> tuple[list[Vertex], list[int]]:
    """Triangule une surface au sol, faces vers le haut."""
    vertices: dict[Vertex, int] = {}
    indices = []
    for triangle in constrained_delaunay_triangles(geometry).geoms:
        for x, y in orient(triangle).exterior.coords[:3]:
            indices.append(vertices.setdefault((x, 0.0, -y), len(vertices)))
    return list(vertices), indices


def _polygons(geometry: BaseGeometry) -> BaseGeometry:
    """Écarte les lignes et points laissés par une découpe."""
    return union_all([part for part in getattr(geometry, "geoms", [geometry]) if part.area > 1e-6])


def _add_ground(glb: _Glb, spec: RenderSpec, ground: Ground | None) -> None:
    # Du dessus vers le dessous. Chaque surface est découpée par les précédentes : tout reste au
    # niveau du sol, sans superposition qui scintillerait à l'écran.
    parcel = spec.parcel
    layers = [
        *(
            (stream.id, "stream", WATER_COLOR, LineString(stream.path).buffer(stream.width_m / 2))
            for stream in parcel.watercourses
        ),
        *(
            (zone.id, zone.type, ZONE_COLORS[zone.type], Polygon(zone.polygon))
            for zone in reversed(parcel.zones)
        ),
        (parcel.parcel_id, "ground", GROUND_COLOR, Polygon(parcel.boundary)),
    ]
    if ground:
        layers.append((parcel.parcel_id, "surroundings", SURROUNDINGS_COLOR, ground.extent))
    covered = Polygon()
    for object_id, kind, color, surface in layers:
        visible = _polygons(surface.difference(covered))
        covered = covered.union(surface)
        if visible.is_empty:
            continue
        if ground:
            relief = ground.surface(visible, water=kind in ("pond", "stream"))
            # Une zone des abords peut se trouver hors du relief.
            if relief is None:
                continue
            mesh = glb.add_surface(kind, color, relief)
        else:
            mesh = glb.add_mesh(kind, [(color, *_flat(visible))])
        glb.add_node(kind, mesh, extras={"object_id": object_id, "kind": kind})


def _dry_land(parcel: Parcel, ground: Ground | None) -> BaseGeometry:
    """Sol affiché, sans les mares ni les ruisseaux."""
    zones = [(zone.type, Polygon(zone.polygon)) for zone in parcel.zones]
    water = [shape for kind, shape in zones if kind == "pond"]
    water += [LineString(s.path).buffer(s.width_m / 2) for s in parcel.watercourses]
    shown = [Polygon(parcel.boundary), *(shape for _, shape in zones)]
    land = ground.extent if ground else union_all(shown)
    return land.difference(union_all(water))


def _add_plant(
    glb: _Glb,
    plant: RenderPlant,
    growth: PlantGrowth | None,
    ground: Ground | None,
    dry: BaseGeometry,
    shared: dict[str, int],
    budget: int,
) -> None:
    """Pose une plante à sa taille, ou à celle d'aujourd'hui suivie de sa croissance.

    `budget` : triangles visés si elle est détaillée.
    """
    key, name = plant.asset_key, plant.name
    x, y = plant.position_m
    foot = ground.height(x, y) if ground else 0
    extras = {"plant_id": plant.plant_id}
    placement = {"translation": [x, foot, -y], "extras": extras}
    progress = yearly_progress(growth) if growth else None
    if progress and (year := flowers_from_year(key, growth.height_m)):
        extras["flowers_from_year"] = year
    height, crown = plant.height_m, plant.crown_diameter_m

    def settle(points: list[Vertex]) -> list[Vertex]:
        # Un tronc reste vertical ; un arbuste ou un couvert épouse la pente.
        return points if ground is None or key in TREES else ground.drape(points, x, y)

    def deciduous(parts: list[Mesh]) -> Material | None:
        return next((part.material for part in parts if part.material.seasons), None)

    def growing(parts: list[Mesh]) -> Months:
        leaves = deciduous(parts)
        return growing_months(leaves.seasons if leaves else None)

    def add_litter(parts: list[Mesh]) -> None:
        """Ce qui est tombé, dans des nœuds à part : le sol ne suit pas la croissance."""

        def heights(points: np.ndarray) -> np.ndarray:
            return ground.heights(points) - foot if ground else np.zeros(len(points))

        site = Site((x, y), dry, heights)
        crowns = growth.crown_diameter_m if progress else [crown]

        def lay(kind: str, carpet: Carpet | None, **more) -> None:
            if carpet:
                mesh = glb.add_textured_mesh(kind, [carpet.mesh], years=carpet.years)
                about = {"litter_of": plant.plant_id, **more}
                glb.add_node(kind, mesh, translation=[x, foot, -y], extras=about)

        lay("fallen-leaves", leaf_carpet(deciduous(parts), plant.plant_id, crowns, budget, site))
        # Une plante trop jeune pour fleurir ne perd ni pétales ni fruits.
        young = {name: extras[name] for name in ("flowers_from_year",) if name in extras}
        about = flowering_of(key), height, plant.plant_id, crowns, budget, site
        lay("fallen-petals", petal_carpet(*about), **young)
        lay("fallen-fruits", fruit_carpet(*about), **young)

    def add(mesh: int, months: Months) -> None:
        glb.add_node(name, mesh, **placement)
        if progress:
            glb.animate("weights", [[share] for share in progress], months)

    if key in GROWING and progress:
        heights, crowns = growth.height_m, growth.crown_diameter_m
        young = Youth(heights[0] / heights[-1], crowns[0] / crowns[-1])
        tree = GROWING[key](plant.plant_id, height, crown, budget, young)
        years = form_years(growth)
        first, *later = tree_forms(tree, [(heights[year], crowns[year]) for year in years])
        shown = [part._replace(positions=p) for part, p in zip(tree.meshes, first, strict=True)]
        glb.add_node(name, glb.add_textured_mesh(key, shown, later), **placement)
        glb.animate("weights", form_weights(progress, years), growing(tree.meshes))
        add_litter(tree.meshes)
        return
    if key in DETAILED:
        # Construite à sa taille : ni les feuilles ni l'écorce ne sont étirées.
        parts = DETAILED[key](plant.plant_id, height, crown, budget)
        last = [settle(part.positions) for part in parts]
        first = last
        if progress:
            young = today(key, parts, growth.height_m[0], growth.crown_diameter_m[0])
            first = [settle(points) for points in young]
        shown = [part._replace(positions=p) for part, p in zip(parts, first, strict=True)]
        add(glb.add_textured_mesh(key, shown, [last] if progress else None), growing(parts))
        add_litter(parts)
        return
    if key not in ASSETS:
        raise UnknownAssetError(f"Modèle 3D absent du catalogue : {key}.")
    shapes = [(part.color, *revolve(part.profile)) for part in ASSETS[key]]
    if ground and key not in TREES:

        def sized(tall: float, wide: float) -> list[list[Vertex]]:
            return [
                settle([(vx * wide, vy * tall, vz * wide) for vx, vy, vz in vertices])
                for _, vertices, _ in shapes
            ]

        last = sized(height, crown)
        first = sized(growth.height_m[0], growth.crown_diameter_m[0]) if progress else last
        shown = [(c, points, i) for (c, _, i), points in zip(shapes, first, strict=True)]
        add(glb.add_mesh(key, shown, [last] if progress else None), EVERGREEN_GROWTH)
        return
    if key not in shared:
        shared[key] = glb.add_mesh(key, shapes)
    if not progress:
        glb.add_node(name, shared[key], scale=[crown, height, crown], **placement)
        return
    scales = [[w, h, w] for h, w in zip(growth.height_m, growth.crown_diameter_m, strict=True)]
    glb.add_node(name, shared[key], scale=scales[0], **placement)
    glb.animate("scale", scales, EVERGREEN_GROWTH)


def _add_decor(glb: _Glb, spec: RenderSpec, ground: Ground | None, dry: BaseGeometry) -> None:
    """Bosquets et broussailles. Sans `plant_id` : ils ne sont pas dans l'inventaire."""

    def height(x: float, y: float) -> float:
        return ground.height(x, y) if ground else 0

    for decor, plant in (("woodland", plant_groves), ("scrub", plant_thickets)):
        for copies in plant(spec.parcel, spec.plants, dry, height):
            mesh = glb.add_textured_mesh(copies.name, copies.meshes)
            glb.add_instances(copies.name, mesh, copies.stands, extras={"decor": decor})


def build_scene(spec: RenderSpec) -> bytes:
    glb = _Glb()
    terrain = spec.parcel.terrain
    ground = Ground(spec.parcel, terrain) if terrain else None
    _add_ground(glb, spec, ground)
    dry = _dry_land(spec.parcel, ground)
    shared: dict[str, int] = {}
    growths = spec.growth or (None,) * len(spec.plants)
    for plant, growth, budget in zip(spec.plants, growths, budgets(spec.plants), strict=True):
        _add_plant(glb, plant, growth, ground, dry, shared, budget)
    _add_decor(glb, spec, ground, dry)
    return glb.to_bytes()
