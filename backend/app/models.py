"""Contrats versionnés échangés entre les couches (voir docs/contrats.md)."""

from datetime import date, datetime
from math import dist
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    Field,
    FiniteFloat,
    StringConstraints,
    model_validator,
)
from shapely.geometry import Polygon

from app.catalog import SPECIES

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


MAX_PLANTS = 1000
ObjectId = Annotated[str, StringConstraints(min_length=1, max_length=64)]


def _check_unique(items: list) -> None:
    if len({item.id for item in items}) != len(items):
        raise ValueError("Deux objets ont le même identifiant.")


# Hauteur entre le sol voisin et la surface de l'eau, que le modèle de terrain ne montre pas. Sans
# valeur saisie, la scène 3D prend une valeur courante. Sans effet sur un jardin sans relief.
WaterDrop = Annotated[float, Field(ge=0, le=10)]
DEFAULT_POND_DROP_M = 0.5
DEFAULT_STREAM_DROP_M = 0.3

# Espèces qui forment des taches plutôt que des pieds isolés. Identifiants du catalogue.
ThicketSpecies = Literal[
    "rubus-fruticosus",
    "juncus-effusus",
    "pteridium-aquilinum",
    "cytisus-scoparius",
    "ulex-europaeus",
]


class Zone(BaseModel):
    id: ObjectId
    type: Literal["terrace", "bed", "lawn", "pond", "meadow", "scrub", "path", "woodland"]
    polygon: PolygonM
    water_drop_m: WaterDrop | None = None
    # Espèce dominante des broussailles. Sans hauteur saisie, la 3D prend celle du catalogue.
    species_id: ThicketSpecies | None = None
    height_m: Annotated[float, Field(ge=0.2, le=5)] | None = None

    @model_validator(mode="after")
    def _check_type(self) -> "Zone":
        if self.water_drop_m is not None and self.type != "pond":
            raise ValueError("Seule une mare a une hauteur d'eau.")
        if self.species_id is not None and self.type != "scrub":
            raise ValueError("Seules des broussailles ont une espèce dominante.")
        if self.height_m is not None and self.species_id is None:
            raise ValueError("Indiquez l'espèce des broussailles avant leur hauteur.")
        return self


class Watercourse(BaseModel):
    """Ruisseau : une ligne, de l'amont vers l'aval, et sa largeur."""

    id: ObjectId
    path: Annotated[list[Point], Field(min_length=2, max_length=500)]
    width_m: Annotated[float, Field(gt=0, le=100)]
    water_drop_m: WaterDrop | None = None

    @model_validator(mode="after")
    def _check_length(self) -> "Watercourse":
        if len(set(self.path)) < 2:
            raise ValueError("Un ruisseau a une longueur nulle.")
        return self


class ParcelInput(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    units: Literal["m"] = "m"
    north_angle_deg: Annotated[float, Field(ge=0, lt=360)]
    boundary: PolygonM
    # Zones et ruisseaux peuvent dépasser de la parcelle : les abords comptent (ombre, eau).
    zones: Annotated[list[Zone], Field(max_length=100)] = []
    watercourses: Annotated[list[Watercourse], Field(max_length=20)] = []

    @model_validator(mode="after")
    def _check_ids(self) -> "ParcelInput":
        _check_unique([*self.zones, *self.watercourses])
        return self


MAX_TERRAIN_NODES = 40_000


class Terrain(BaseModel):
    """Relief de la parcelle et de ses abords, sans coordonnée géographique."""

    # Premier nœud de la grille, au coin inférieur gauche.
    origin_m: Point
    spacing_m: Annotated[FiniteFloat, Field(gt=0)]
    # Lignes de bas en haut du plan, hauteurs relatives au point le plus bas.
    heights_m: Annotated[
        list[Annotated[list[FiniteFloat], Field(min_length=2)]], Field(min_length=2)
    ]
    source: Name
    imported_on: date
    # Écart quadratique moyen entre les repères GPS et leur position sur le plan.
    fit_error_m: Annotated[FiniteFloat, Field(ge=0)]

    @model_validator(mode="after")
    def _check_grid(self) -> "Terrain":
        if len({len(row) for row in self.heights_m}) != 1:
            raise ValueError("Les lignes du relief n'ont pas la même longueur.")
        if len(self.heights_m) * len(self.heights_m[0]) > MAX_TERRAIN_NODES:
            raise ValueError("Le relief contient trop de points.")
        return self


class GeoPoint(BaseModel):
    """Lieu en France métropolitaine, seule zone couverte par le Lambert-93."""

    latitude_deg: Annotated[FiniteFloat, Field(ge=41, le=52)]
    longitude_deg: Annotated[FiniteFloat, Field(ge=-6, le=11)]


class ControlPoint(GeoPoint):
    """Même lieu vu par le GPS et sur le plan."""

    position_m: Point


class GeoreferenceInput(BaseModel):
    """Calage GPS du jardin. Reste dans la base locale, à part du projet."""

    schema_version: Literal["1.0"] = "1.0"
    control_points: Annotated[list[ControlPoint], Field(max_length=50)]


class Georeference(GeoreferenceInput):
    calibrated_at: datetime


class GeoreferenceState(BaseModel):
    """Résumé du calage, sans aucune coordonnée géographique."""

    schema_version: Literal["1.0"] = "1.0"
    calibrated_at: datetime
    point_count: int
    # Écart quadratique moyen entre les repères GPS et leur position sur le plan.
    fit_error_m: float


class LocateInput(BaseModel):
    points: Annotated[list[GeoPoint], Field(max_length=500)]


class Parcel(ParcelInput):
    parcel_id: str
    # Importé à part : enregistrer le plan ne l'efface pas. Sans relief, le jardin est plat.
    terrain: Terrain | None = None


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

    @property
    def meters_per_pixel(self) -> float:
        return self.distance_m / dist(self.point_a_px, self.point_b_px)


class PlanInput(BaseModel):
    calibration: Calibration
    parcel: ParcelInput


class Plan(BaseModel):
    calibration: Calibration
    parcel: Parcel


class Plant(BaseModel):
    id: ObjectId
    species_id: str
    name: Name
    position_m: Point
    height_m: Annotated[float, Field(gt=0, le=80)]
    crown_diameter_m: Annotated[float, Field(gt=0, le=60)]
    # Confiance dans l'identification de l'espèce, de 0 à 1.
    confidence: Annotated[float, Field(ge=0, le=1)]
    source: Literal["manual"] = "manual"

    @model_validator(mode="after")
    def _check_species(self) -> "Plant":
        if self.species_id not in SPECIES:
            raise ValueError("Espèce absente du catalogue.")
        return self


class Inventory(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    plants: Annotated[list[Plant], Field(max_length=MAX_PLANTS)] = []

    @model_validator(mode="after")
    def _check_ids(self) -> "Inventory":
        _check_unique(self.plants)
        return self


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


class ProjectListItem(ProjectSummary):
    has_plan: bool


class Project(ProjectSummary):
    schema_version: Literal["1.0"] = "1.0"
    photo: Photo | None = None
    plan: Plan | None = None
    inventory: Inventory = Inventory()


class SimulationParameters(BaseModel):
    """Soleil immobile et simplifié : une direction et une hauteur dans le ciel."""

    # Direction du soleil, dans le sens horaire depuis le nord (180 : plein sud).
    sun_azimuth_deg: Annotated[float, Field(ge=0, lt=360)] = 180
    # En dessous de 10°, les ombres deviennent trop longues pour être utiles.
    sun_elevation_deg: Annotated[float, Field(ge=10, le=90)] = 43


class SimulationInput(BaseModel):
    parameters: SimulationParameters = SimulationParameters()


class PlantState(BaseModel):
    plant_id: str
    height_m: float
    crown_diameter_m: float
    # L'ombre est la couronne au sol, étirée le long de ce vecteur.
    shadow_offset_m: Point


class Metrics(BaseModel):
    """Les surfaces sont limitées à la parcelle, sans compter deux fois les superpositions."""

    parcel_area_m2: float
    covered_area_m2: float
    shaded_area_m2: float
    mean_height_m: float
    max_height_m: float
    conflict_count: int


class Alert(BaseModel):
    code: Literal["CROWN_OVERLAP", "CROWNS_TOO_CLOSE", "OUT_OF_PARCEL"]
    severity: Literal["info", "warning"]
    plant_ids: list[str]
    # Profondeur du recouvrement, espace restant ou longueur du dépassement, selon le code.
    distance_m: float


class HorizonState(BaseModel):
    horizon_years: int
    plants: list[PlantState]
    metrics: Metrics
    alerts: list[Alert]


YearlySizes = Annotated[tuple[Annotated[float, Field(gt=0)], ...], Field(min_length=2)]


class PlantGrowth(BaseModel, frozen=True):
    """Une valeur par an, d'aujourd'hui au dernier horizon."""

    plant_id: str
    height_m: YearlySizes
    crown_diameter_m: YearlySizes

    @model_validator(mode="after")
    def _check_years(self) -> "PlantGrowth":
        if len(self.height_m) != len(self.crown_diameter_m):
            raise ValueError("Hauteurs et couronnes ne couvrent pas les mêmes années.")
        return self


class SimulationResult(BaseModel):
    engine_version: str
    states: list[HorizonState]
    # Absent des simulations faites avant le moteur 0.2.0.
    growth: list[PlantGrowth] | None = None


class Simulation(SimulationResult):
    """Résultat immuable, avec une copie des entrées qui l'ont produit."""

    schema_version: Literal["1.0"] = "1.0"
    simulation_id: str
    project_id: str
    input_revision: int
    created_at: datetime
    parameters: SimulationParameters
    parcel: Parcel
    inventory: Inventory


class ScenarioInput(BaseModel):
    """Une seule modification dans le POC : ajouter une plante candidate."""

    name: Name
    candidate: Plant
    parameters: SimulationParameters = SimulationParameters()


class Scenario(ScenarioInput):
    """Définition modifiable, et le résultat de son dernier calcul.

    Les deux simulations partagent la révision du projet, le soleil et le moteur : seule la
    candidate les distingue.
    """

    schema_version: Literal["1.0"] = "1.0"
    scenario_id: str
    project_id: str
    created_at: datetime
    reference: Simulation
    variant: Simulation


class RenderInput(BaseModel):
    source_simulation_id: ObjectId
    horizon_years: int
    # Croissance animée d'aujourd'hui à l'horizon, qui doit être le dernier.
    animated: bool = False


class RenderPlant(BaseModel, frozen=True):
    plant_id: str
    name: str
    asset_key: str
    position_m: Point
    height_m: Annotated[float, Field(gt=0)]
    crown_diameter_m: Annotated[float, Field(gt=0)]


class RenderSpec(BaseModel, frozen=True):
    """Demande de rendu immuable et autonome : le worker ne relit jamais le projet."""

    schema_version: Literal["1.0"] = "1.0"
    source_simulation_id: str
    # Renseignés si la source est la variante d'un scénario.
    scenario_id: str | None
    scenario_name: str | None
    engine_version: str
    input_revision: int
    horizon_years: int
    # Si présent, une croissance par plante, dans le même ordre : la scène est animée.
    growth: tuple[PlantGrowth, ...] | None = None
    coordinate_system: Literal["parcel-local-meters"] = "parcel-local-meters"
    sun: SimulationParameters
    parcel: Parcel
    plants: tuple[RenderPlant, ...]
    output_format: Literal["glb"] = "glb"


class RenderError(BaseModel):
    code: Literal["UNKNOWN_ASSET", "STORAGE_FAILED", "GENERATION_FAILED"]
    message: str


class Artifact(BaseModel):
    type: Literal["scene"]
    # Relatif au dossier du rendu.
    path: str
    media_type: str
    size_bytes: int
    sha256: str


class Manifest(BaseModel):
    """Référence de ce qui a réellement été produit."""

    schema_version: Literal["1.0"] = "1.0"
    render_id: str
    source_simulation_id: str
    status: Literal["completed", "failed"]
    artifacts: list[Artifact]
    error: RenderError | None
    generator_version: str
    asset_catalog_version: str


class Render(BaseModel):
    render_id: str
    project_id: str
    status: Literal["queued", "running", "completed", "failed"]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    spec: RenderSpec
    manifest: Manifest | None


# Ce qui a changé depuis un calcul : jardin, moteur, générateur 3D ou modèles 3D.
Change = Literal["GARDEN", "ENGINE", "GENERATOR", "ASSETS"]


class ResultOverview(BaseModel):
    """Résultat d'une simulation, réduit à son horizon le plus lointain."""

    simulation_id: str
    created_at: datetime
    input_revision: int
    engine_version: str
    # Vide si le résultat est à jour.
    changes: list[Change]
    horizon_years: int
    metrics: Metrics
    alert_count: int


class ScenarioOverview(BaseModel):
    scenario_id: str
    name: str
    variant: ResultOverview


class RenderOverview(BaseModel):
    render_id: str
    status: Literal["queued", "running", "completed", "failed"]
    created_at: datetime
    scenario_id: str | None
    scenario_name: str | None
    horizon_years: int
    animated: bool
    input_revision: int
    engine_version: str
    # Connus une fois le rendu terminé.
    generator_version: str | None
    asset_catalog_version: str | None
    changes: list[Change]
    source_simulation_id: str
    # `superseded` : la source existe toujours, mais un calcul plus récent l'a remplacée.
    source: Literal["current", "superseded", "missing"]
    # Contrôle du fichier par rapport au manifest ; absent si aucune scène n'a été produite.
    scene: Literal["ok", "missing", "altered"] | None
    error: RenderError | None


class Versions(BaseModel):
    api: str
    engine: str
    generator: str
    asset_catalog: str


class Overview(BaseModel):
    """Synthèse en lecture seule, calculée à chaque demande et jamais enregistrée."""

    schema_version: Literal["1.0"] = "1.0"
    project_id: str
    revision: int
    versions: Versions
    # Du plus récent au plus ancien.
    simulations: list[ResultOverview]
    scenarios: list[ScenarioOverview]
    renders: list[RenderOverview]


class ObservationPosition(BaseModel):
    """Position du téléphone, pas celle de ce qui est photographié."""

    latitude_deg: Annotated[FiniteFloat, Field(ge=-90, le=90)]
    longitude_deg: Annotated[FiniteFloat, Field(ge=-180, le=180)]
    # Rayon annoncé par le téléphone.
    accuracy_m: Annotated[FiniteFloat, Field(ge=0)]
    measured_at: AwareDatetime


class ObservationDirection(BaseModel):
    """Direction de la prise de vue : du téléphone vers la plante."""

    # Dans le sens horaire depuis le nord.
    azimuth_deg: Annotated[FiniteFloat, Field(ge=0, lt=360)]
    # Lue dans la photo, mesurée par la boussole du téléphone ou réglée à la main.
    source: Literal["photo", "compass", "manual"]


class ObservationAim(BaseModel):
    """Où se trouve la plante, vue du téléphone. Modifiable après l'envoi."""

    direction: ObservationDirection | None = None
    distance_m: Annotated[FiniteFloat, Field(gt=0, le=200)] | None = None


class PlantLinkInput(BaseModel):
    """Plantes du jardin tirées d'un relevé, choisies par l'utilisateur."""

    plant_ids: Annotated[list[ObjectId], Field(max_length=100)]
    # Faux : le relevé reste à traiter.
    processed: bool


class ObservationInput(ObservationAim):
    schema_version: Literal["1.0"] = "1.0"
    captured_at: AwareDatetime
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""
    position: ObservationPosition | None = None


class Audio(BaseModel):
    media_type: str
    size_bytes: int


class Transcript(BaseModel):
    status: Literal["pending", "completed", "failed"]
    text: str = ""
    error: str | None = None


class IdentifiedSpecies(BaseModel):
    # Nom français, si Pl@ntNet en connaît un.
    name: str | None
    latin_name: str
    # Entre 0 et 1.
    score: float


class Identification(BaseModel):
    """Propositions de Pl@ntNet pour une photo. Liste vide : aucune espèce reconnue."""

    identified_at: datetime
    # De la plus probable à la moins probable.
    species: list[IdentifiedSpecies]
    # Quota restant juste après cette demande, si Pl@ntNet l'a donné.
    remaining_requests: int | None = None


class SpeciesCorrectionInput(BaseModel):
    """Espèce choisie ou écrite par l'utilisateur pour une photo."""

    name: Name
    latin_name: Name | None = None


class SpeciesCorrection(SpeciesCorrectionInput):
    corrected_at: datetime


class Observation(ObservationInput):
    observation_id: str
    project_id: str
    received_at: datetime
    photos: list[Photo]
    audio: Audio | None
    transcript: Transcript | None
    # Par identifiant de photo.
    identifications: dict[str, Identification] = {}
    # Par identifiant de photo. L'emporte sur Pl@ntNet, dont la réponse reste intacte.
    corrections: dict[str, SpeciesCorrection] = {}
    # Renseigné quand le jardin a été mis à jour d'après ce relevé.
    processed_at: datetime | None = None
    # Plantes de l'inventaire tirées de ce relevé. L'une d'elles peut avoir été retirée depuis.
    plant_ids: list[str] = []
    # Moment où ces plantes correspondaient au relevé : une correction plus récente reste à voir.
    linked_at: datetime | None = None
    # Dernier changement d'espèce, de direction ou de distance après l'envoi.
    edited_at: datetime | None = None

    @property
    def outdated(self) -> bool:
        """Corrigé depuis que ses plantes ont été placées."""
        if not self.plant_ids or self.linked_at is None or self.edited_at is None:
            return False
        return self.edited_at > self.linked_at

    @property
    def to_process(self) -> bool:
        return self.processed_at is None or self.outdated
