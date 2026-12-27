"""Moteur de simulation déterministe. Résultats indicatifs, pas une prédiction botanique.

Fonction pure : ni horloge, ni hasard, ni base de données. Toute modification d'une formule,
d'un seuil ou d'une croissance du catalogue doit incrémenter `ENGINE_VERSION`.
"""

from itertools import combinations
from math import cos, dist, radians, sin, tan

from shapely import union_all
from shapely.geometry import LineString, Polygon
from shapely.geometry import Point as Disc

from app.catalog import SPECIES
from app.models import (
    Alert,
    HorizonState,
    Inventory,
    Metrics,
    ParcelInput,
    Plant,
    PlantGrowth,
    PlantState,
    Point,
    SimulationParameters,
    SimulationResult,
)

ENGINE_VERSION = "0.2.0"
# 0 est l'état actuel, qui sert de point de comparaison.
HORIZONS_YEARS = (0, 1, 5, 10)
GROWTH_YEARS = range(HORIZONS_YEARS[-1] + 1)
MIN_GAP_M = 0.5


def grow(current_m: float, mature_m: float, rate_per_year: float, years: int) -> float:
    """Comble chaque année une part fixe de l'écart avec la taille adulte.

    Une plante déjà plus grande que la taille adulte du catalogue garde sa taille mesurée.
    """
    if current_m >= mature_m:
        return current_m
    return round(mature_m - (mature_m - current_m) * (1 - rate_per_year) ** years, 4)


def _growth(plant: Plant) -> PlantGrowth:
    """Dimensions année par année, pour animer la pousse. Mêmes formules que les horizons."""
    species = SPECIES[plant.species_id]
    rate = species.growth_rate_per_year
    crown, mature_crown = plant.crown_diameter_m, species.mature_crown_diameter_m
    return PlantGrowth(
        plant_id=plant.id,
        height_m=[
            grow(plant.height_m, species.mature_height_m, rate, year) for year in GROWTH_YEARS
        ],
        crown_diameter_m=[grow(crown, mature_crown, rate, year) for year in GROWTH_YEARS],
    )


def shadow_offset(height_m: float, north_angle_deg: float, sun: SimulationParameters) -> Point:
    """Vecteur, dans le repère de la parcelle, du pied de la plante au bout de son ombre."""
    length = height_m / tan(radians(sun.sun_elevation_deg))
    # Angle horaire depuis l'axe y ; l'ombre est à l'opposé du soleil.
    angle = radians(north_angle_deg + sun.sun_azimuth_deg + 180)
    # « + 0.0 » évite un -0.0 dans les résultats.
    return round(length * sin(angle), 4) + 0.0, round(length * cos(angle), 4) + 0.0


def _alerts(plants: list[Plant], states: list[PlantState], boundary: Polygon) -> list[Alert]:
    alerts = []
    items = list(zip(plants, states, strict=True))
    for (a, state_a), (b, state_b) in combinations(items, 2):
        radii = (state_a.crown_diameter_m + state_b.crown_diameter_m) / 2
        gap = round(dist(a.position_m, b.position_m) - radii, 4)
        if gap >= MIN_GAP_M:
            continue
        # Un couvert au pied d'un arbre est normal : simple information.
        layered = "groundcover" in (SPECIES[a.species_id].kind, SPECIES[b.species_id].kind)
        if gap < 0:
            code, severity = "CROWN_OVERLAP", "info" if layered else "warning"
        elif layered:
            continue
        else:
            code, severity = "CROWNS_TOO_CLOSE", "info"
        alerts.append(
            Alert(code=code, severity=severity, plant_ids=[a.id, b.id], distance_m=abs(gap))
        )
    for plant, state in items:
        # Les plantes des abords, déjà hors de la parcelle, ne sont pas signalées.
        foot = Disc(plant.position_m)
        excess = round(state.crown_diameter_m / 2 - boundary.exterior.distance(foot), 4)
        if excess > 0 and boundary.covers(foot):
            alerts.append(
                Alert(
                    code="OUT_OF_PARCEL", severity="info", plant_ids=[plant.id], distance_m=excess
                )
            )
    return alerts


def _state(
    years: int, parcel: ParcelInput, plants: list[Plant], sun: SimulationParameters
) -> HorizonState:
    boundary = Polygon(parcel.boundary)
    states, crowns, shadows = [], [], []
    for plant in plants:
        species = SPECIES[plant.species_id]
        rate = species.growth_rate_per_year
        height = grow(plant.height_m, species.mature_height_m, rate, years)
        crown = grow(plant.crown_diameter_m, species.mature_crown_diameter_m, rate, years)
        offset = shadow_offset(height, parcel.north_angle_deg, sun)
        states.append(
            PlantState(
                plant_id=plant.id, height_m=height, crown_diameter_m=crown, shadow_offset_m=offset
            )
        )
        x, y = plant.position_m
        crowns.append(Disc(x, y).buffer(crown / 2))
        tip = (x + offset[0], y + offset[1])
        shadows.append(LineString([(x, y), tip]).buffer(crown / 2) if any(offset) else crowns[-1])

    alerts = _alerts(plants, states, boundary)
    heights = [state.height_m for state in states]
    return HorizonState(
        horizon_years=years,
        plants=states,
        metrics=Metrics(
            parcel_area_m2=round(boundary.area, 2),
            covered_area_m2=round(union_all(crowns).intersection(boundary).area, 2),
            shaded_area_m2=round(union_all(shadows).intersection(boundary).area, 2),
            mean_height_m=round(sum(heights) / len(heights), 2),
            max_height_m=round(max(heights), 2),
            conflict_count=sum(alert.code == "CROWN_OVERLAP" for alert in alerts),
        ),
        alerts=alerts,
    )


def simulate(
    parcel: ParcelInput, inventory: Inventory, parameters: SimulationParameters
) -> SimulationResult:
    """Calcule un état par horizon. L'inventaire doit contenir au moins une plante."""
    return SimulationResult(
        engine_version=ENGINE_VERSION,
        states=[_state(years, parcel, inventory.plants, parameters) for years in HORIZONS_YEARS],
        growth=[_growth(plant) for plant in inventory.plants],
    )
