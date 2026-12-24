"""Contrats versionnés échangés entre les couches (voir docs/contrats.md)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    FiniteFloat,
    StringConstraints,
    model_validator,
)
from shapely.geometry import Polygon

Point = tuple[FiniteFloat, FiniteFloat]


def _check_polygon(points: list[Point]) -> list[Point]:
    polygon = Polygon(points)
    if not polygon.is_valid:
        raise ValueError("Le contour se croise ou contient des points confondus.")
    if polygon.area <= 0:
        raise ValueError("Le contour a une surface nulle.")
    return points


PolygonM = Annotated[
    list[Point], Field(min_length=3, max_length=500), AfterValidator(_check_polygon)
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Zone(BaseModel):
    id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    type: Literal["terrace", "bed", "lawn"]
    polygon: PolygonM


class ParcelInput(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    units: Literal["m"] = "m"
    north_angle_deg: Annotated[float, Field(ge=0, lt=360)]
    boundary: PolygonM
    zones: Annotated[list[Zone], Field(max_length=100)] = []

    @model_validator(mode="after")
    def _check_zones(self) -> "ParcelInput":
        if len({zone.id for zone in self.zones}) != len(self.zones):
            raise ValueError("Deux zones ont le même identifiant.")
        parcel = Polygon(self.boundary)
        for zone in self.zones:
            if parcel.intersection(Polygon(zone.polygon)).area <= 0:
                raise ValueError("Une zone est entièrement hors de la parcelle.")
        return self


class Parcel(ParcelInput):
    parcel_id: str


class Calibration(BaseModel):
    """Lien entre les pixels de la photo et le repère métrique de la parcelle."""

    point_a_px: Point
    point_b_px: Point
    distance_m: Annotated[float, Field(gt=0, le=10_000)]
    origin_px: Point

    @model_validator(mode="after")
    def _check_points(self) -> "Calibration":
        if self.point_a_px == self.point_b_px:
            raise ValueError("Les deux points de l'échelle sont confondus.")
        return self


class PlanInput(BaseModel):
    calibration: Calibration
    parcel: ParcelInput


class Plan(BaseModel):
    calibration: Calibration
    parcel: Parcel


class Photo(BaseModel):
    id: str
    media_type: str
    width_px: int
    height_px: int


class ProjectInput(BaseModel):
    name: Name


class ProjectSummary(BaseModel):
    id: str
    name: str
    created_at: datetime
    updated_at: datetime
    revision: int


class Project(ProjectSummary):
    schema_version: Literal["1.0"] = "1.0"
    photo: Photo | None = None
    plan: Plan | None = None
