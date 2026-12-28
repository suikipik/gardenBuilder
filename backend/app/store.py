"""Persistance locale : SQLite pour les données, système de fichiers pour les photos."""

import sqlite3
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.models import (
    MAX_PLANTS,
    Calibration,
    Georeference,
    GeoreferenceInput,
    Inventory,
    Manifest,
    Parcel,
    Photo,
    Plan,
    PlanInput,
    Plant,
    Point,
    Project,
    ProjectListItem,
    Render,
    RenderPlant,
    RenderSpec,
    Scenario,
    ScenarioInput,
    Simulation,
    SimulationParameters,
    Terrain,
    Watercourse,
)
from app.plants import asset_key
from app.simulation import simulate


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


@dataclass(frozen=True)
class Snapshot:
    """Tout ce qui est enregistré pour un projet, lu dans une même transaction."""

    project: Project
    simulations: tuple[Simulation, ...]
    scenarios: tuple[Scenario, ...]
    # Résultats remplacés lors d'une relance de scénario.
    past_scenarios: tuple[Scenario, ...]
    renders: tuple[Render, ...]


def _same_pixel(position_m: Point, old: Calibration, new: Calibration) -> Point:
    """Position, avec la nouvelle échelle, du pixel de la photo où se trouvait un point."""
    old_scale, new_scale = old.meters_per_pixel, new.meters_per_pixel
    x_px = old.origin_px[0] + position_m[0] / old_scale
    y_px = old.origin_px[1] - position_m[1] / old_scale
    return (
        round((x_px - new.origin_px[0]) * new_scale, 4),
        round((new.origin_px[1] - y_px) * new_scale, 4),
    )


def _recalibrate(plants: Iterable[Plant], old: Calibration, new: Calibration) -> None:
    """Garde chaque plante sur le même pixel de la photo quand l'échelle est corrigée.

    Les hauteurs et couronnes, saisies directement en mètres, ne changent pas.
    """
    for plant in plants:
        plant.position_m = _same_pixel(plant.position_m, old, new)


def _recalibrate_terrain(terrain: Terrain, old: Calibration, new: Calibration) -> Terrain:
    """Le relief suit la photo, comme les plantes. Ses hauteurs ne changent pas."""
    ratio = new.meters_per_pixel / old.meters_per_pixel
    return terrain.model_copy(
        update={
            "origin_m": _same_pixel(terrain.origin_m, old, new),
            "spacing_m": terrain.spacing_m * ratio,
        }
    )


def _simulate(
    project: Project, inventory: Inventory, parameters: SimulationParameters
) -> Simulation:
    """Simule un inventaire sur la parcelle du projet, sans rien enregistrer."""
    if project.plan is None or not project.inventory.plants:
        raise ConflictError("Enregistrez au moins une plante avant de simuler.")
    parcel = project.plan.parcel
    return Simulation(
        simulation_id=str(uuid4()),
        project_id=project.id,
        input_revision=project.revision,
        created_at=datetime.now(UTC),
        parameters=parameters,
        parcel=parcel,
        inventory=inventory,
        **simulate(parcel, inventory, parameters).model_dump(),
    )


def _run_scenario(project: Project, scenario: ScenarioInput) -> dict[str, Simulation]:
    """Calcule la référence et la variante. L'inventaire du projet n'est que lu."""
    plants = project.inventory.plants
    if any(plant.id == scenario.candidate.id for plant in plants):
        raise ConflictError("La plante candidate est déjà dans l'inventaire.")
    if len(plants) >= MAX_PLANTS:
        raise ConflictError("L'inventaire est plein : impossible d'y ajouter une candidate.")
    variant = Inventory(plants=[*plants, scenario.candidate])
    return {
        "reference": _simulate(project, project.inventory, scenario.parameters),
        "variant": _simulate(project, variant, scenario.parameters),
    }


def _render_spec(
    simulation: Simulation, horizon_years: int, scenario: Scenario | None, *, animated: bool
) -> RenderSpec:
    for state in simulation.states:
        if state.horizon_years == horizon_years:
            break
    else:
        raise ConflictError("Cet horizon n'a pas été simulé.")
    if animated:
        if simulation.growth is None:
            raise ConflictError("Ce calcul est trop ancien pour être animé : relancez-le.")
        if state is not simulation.states[-1]:
            raise ConflictError("L'animation va toujours jusqu'au dernier horizon.")
    return RenderSpec(
        source_simulation_id=simulation.simulation_id,
        scenario_id=scenario.scenario_id if scenario else None,
        scenario_name=scenario.name if scenario else None,
        engine_version=simulation.engine_version,
        input_revision=simulation.input_revision,
        horizon_years=horizon_years,
        growth=tuple(simulation.growth) if animated else None,
        sun=simulation.parameters,
        parcel=simulation.parcel,
        plants=tuple(
            RenderPlant(
                plant_id=plant.id,
                name=plant.name,
                asset_key=asset_key(plant.species_id),
                position_m=plant.position_m,
                height_m=grown.height_m,
                crown_diameter_m=grown.crown_diameter_m,
            )
            for plant, grown in zip(simulation.inventory.plants, state.plants, strict=True)
        ),
    )


class Store:
    def __init__(self, data_dir: Path) -> None:
        self._db_path = data_dir / "garden.sqlite3"
        self._photos_dir = data_dir / "photos"
        self._renders_dir = data_dir / "renders"
        self._photos_dir.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    revision INTEGER NOT NULL,
                    photo TEXT,
                    plan TEXT,
                    inventory TEXT
                )
                """
            )
            # Bases créées avant l'inventaire (jalon 1).
            columns = {row["name"] for row in db.execute("PRAGMA table_info(projects)")}
            if "inventory" not in columns:
                db.execute("ALTER TABLE projects ADD COLUMN inventory TEXT")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS simulations (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL REFERENCES projects (id),
                    data TEXT NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS scenarios (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    scenario_id TEXT NOT NULL UNIQUE,
                    project_id TEXT NOT NULL REFERENCES projects (id),
                    data TEXT NOT NULL
                )
                """
            )
            # Un scénario relancé garde ici ses anciens résultats : des rendus peuvent en venir.
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS past_scenarios (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    scenario_id TEXT NOT NULL REFERENCES scenarios (scenario_id),
                    project_id TEXT NOT NULL REFERENCES projects (id),
                    data TEXT NOT NULL
                )
                """
            )
            # Table de résultats et file de tâches du worker. `spec` n'est jamais modifié.
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS renders (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    render_id TEXT NOT NULL UNIQUE,
                    project_id TEXT NOT NULL REFERENCES projects (id),
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    spec TEXT NOT NULL,
                    manifest TEXT
                )
                """
            )
            # À part du projet : ces coordonnées GPS ne figurent dans aucune de ses copies.
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS georeferences (
                    project_id TEXT PRIMARY KEY REFERENCES projects (id),
                    data TEXT NOT NULL
                )
                """
            )

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._db_path, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    @staticmethod
    def _load(db: sqlite3.Connection, project_id: str) -> Project:
        row = db.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            raise NotFoundError("Projet introuvable.")
        data = dict(row)
        photo, plan, inventory = (data.pop(key) for key in ("photo", "plan", "inventory"))
        return Project(
            **data,
            photo=Photo.model_validate_json(photo) if photo else None,
            plan=Plan.model_validate_json(plan) if plan else None,
            inventory=Inventory.model_validate_json(inventory) if inventory else Inventory(),
        )

    @staticmethod
    def _touch(project: Project) -> None:
        project.revision += 1
        project.updated_at = datetime.now(UTC)

    @staticmethod
    def _save(db: sqlite3.Connection, project: Project) -> None:
        db.execute(
            "UPDATE projects SET updated_at = ?, revision = ?, photo = ?, plan = ?, inventory = ?"
            " WHERE id = ?",
            (
                project.updated_at.isoformat(),
                project.revision,
                project.photo.model_dump_json() if project.photo else None,
                project.plan.model_dump_json() if project.plan else None,
                project.inventory.model_dump_json(),
                project.id,
            ),
        )

    def create(self, name: str) -> Project:
        now = datetime.now(UTC)
        project = Project(id=str(uuid4()), name=name, created_at=now, updated_at=now, revision=1)
        with self.transaction() as db:
            db.execute(
                "INSERT INTO projects (id, name, created_at, updated_at, revision)"
                " VALUES (?, ?, ?, ?, ?)",
                (project.id, name, now.isoformat(), now.isoformat(), project.revision),
            )
        return project

    def list(self) -> list[ProjectListItem]:
        with self.transaction() as db:
            rows = db.execute(
                "SELECT id, name, created_at, updated_at, revision, plan IS NOT NULL AS has_plan"
                " FROM projects"
                " ORDER BY updated_at DESC"
            ).fetchall()
        return [ProjectListItem(**dict(row)) for row in rows]

    def get(self, project_id: str) -> Project:
        with self.transaction() as db:
            return self._load(db, project_id)

    def photo_path(self, photo: Photo) -> Path:
        return self._photos_dir / photo.id

    def set_photo(self, project_id: str, photo: Photo, content: bytes) -> Project:
        path = self.photo_path(photo)
        try:
            with self.transaction() as db:
                project = self._load(db, project_id)
                if project.plan:
                    # Le plan est calibré sur les pixels de cette photo.
                    raise ConflictError("La photo ne peut plus être remplacée : un plan l'utilise.")
                previous, project.photo = project.photo, photo
                path.write_bytes(content)
                self._touch(project)
                self._save(db, project)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        if previous:
            self.photo_path(previous).unlink(missing_ok=True)
        return project

    def set_plan(self, project_id: str, plan: PlanInput) -> Project:
        with self.transaction() as db:
            project = self._load(db, project_id)
            if project.photo is None:
                raise ConflictError("Importez une photo avant d'enregistrer le plan.")
            # Une seule parcelle par projet dans le POC : son identifiant en découle.
            parcel = Parcel(
                parcel_id=f"parcel-{project.id}",
                terrain=project.plan.parcel.terrain if project.plan else None,
                **plan.parcel.model_dump(),
            )
            if project.plan and project.plan.calibration != plan.calibration:
                old, new = project.plan.calibration, plan.calibration
                _recalibrate(project.inventory.plants, old, new)
                if parcel.terrain:
                    parcel.terrain = _recalibrate_terrain(parcel.terrain, old, new)
                if georeference := self._load_georeference(db, project_id):
                    for point in georeference.control_points:
                        point.position_m = _same_pixel(point.position_m, old, new)
                    self._save_georeference(db, project_id, georeference)
                # Les simulations déjà calculées, elles, ne changent pas.
                for scenario in self._load_scenarios(db, project_id):
                    _recalibrate([scenario.candidate], old, new)
                    self._save_scenario(db, scenario)
            project.plan = Plan(calibration=plan.calibration, parcel=parcel)
            self._touch(project)
            self._save(db, project)
        return project

    def set_terrain(self, project_id: str, build: Callable[[Parcel], Terrain] | None) -> Project:
        """Importe le relief calculé par `build` pour la parcelle, ou l'efface."""
        # Le calcul, long, se fait hors transaction.
        plan = self.get(project_id).plan
        if plan is None:
            raise ConflictError("Enregistrez le plan avant d'importer le relief.")
        terrain = build(plan.parcel) if build else None
        with self.transaction() as db:
            project = self._load(db, project_id)
            if project.plan != plan:
                raise ConflictError("Le plan a changé pendant l'import : recommencez.")
            project.plan.parcel.terrain = terrain
            self._touch(project)
            self._save(db, project)
        return project

    @staticmethod
    def _load_georeference(db: sqlite3.Connection, project_id: str) -> Georeference | None:
        row = db.execute(
            "SELECT data FROM georeferences WHERE project_id = ?", (project_id,)
        ).fetchone()
        return Georeference.model_validate_json(row["data"]) if row else None

    @staticmethod
    def _save_georeference(
        db: sqlite3.Connection, project_id: str, georeference: Georeference
    ) -> None:
        db.execute(
            "INSERT OR REPLACE INTO georeferences (project_id, data) VALUES (?, ?)",
            (project_id, georeference.model_dump_json()),
        )

    def georeference(self, project_id: str) -> Georeference | None:
        with self.transaction() as db:
            self._load(db, project_id)
            return self._load_georeference(db, project_id)

    def set_georeference(self, project_id: str, definition: GeoreferenceInput) -> Georeference:
        """Le jardin ne change pas : sa révision non plus."""
        georeference = Georeference(**dict(definition), calibrated_at=datetime.now(UTC))
        with self.transaction() as db:
            if self._load(db, project_id).plan is None:
                raise ConflictError("Enregistrez le plan avant de le caler sur le GPS.")
            self._save_georeference(db, project_id, georeference)
        return georeference

    def set_inventory(
        self,
        project_id: str,
        inventory: Inventory,
        *,
        watercourses: Iterable[Watercourse] | None = None,
        expected_revision: int | None = None,
    ) -> Project:
        """Remplace l'inventaire et, s'ils sont donnés, les ruisseaux, en une seule révision."""
        with self.transaction() as db:
            project = self._load(db, project_id)
            if expected_revision not in (None, project.revision):
                raise ConflictError("Le jardin a changé depuis cette proposition. Redemandez-la.")
            if project.plan is None:
                raise ConflictError("Enregistrez le plan avant de placer des plantes.")
            project.inventory = inventory
            if watercourses is not None:
                project.plan.parcel.watercourses = list(watercourses)
            self._touch(project)
            self._save(db, project)
        return project

    def create_simulation(self, project_id: str, parameters: SimulationParameters) -> Simulation:
        # Le calcul se fait hors transaction, sur une copie du projet à une révision donnée.
        project = self.get(project_id)
        simulation = _simulate(project, project.inventory, parameters)
        with self.transaction() as db:
            self._insert_simulation(db, simulation)
        return simulation

    @staticmethod
    def _insert_simulation(db: sqlite3.Connection, simulation: Simulation) -> None:
        db.execute(
            "INSERT INTO simulations (project_id, data) VALUES (?, ?)",
            (simulation.project_id, simulation.model_dump_json()),
        )

    def latest_simulation(self, project_id: str) -> Simulation | None:
        with self.transaction() as db:
            self._load(db, project_id)
            row = db.execute(
                "SELECT data FROM simulations WHERE project_id = ? ORDER BY sequence DESC LIMIT 1",
                (project_id,),
            ).fetchone()
        return Simulation.model_validate_json(row["data"]) if row else None

    @staticmethod
    def _load_scenarios(
        db: sqlite3.Connection, project_id: str, *, past: bool = False
    ) -> tuple[Scenario, ...]:
        table = "past_scenarios" if past else "scenarios"
        rows = db.execute(
            f"SELECT data FROM {table} WHERE project_id = ? ORDER BY sequence", (project_id,)
        ).fetchall()
        return tuple(Scenario.model_validate_json(row["data"]) for row in rows)

    @staticmethod
    def _save_scenario(db: sqlite3.Connection, scenario: Scenario) -> None:
        db.execute(
            "UPDATE scenarios SET data = ? WHERE scenario_id = ?",
            (scenario.model_dump_json(), scenario.scenario_id),
        )

    def scenarios(self, project_id: str) -> tuple[Scenario, ...]:
        with self.transaction() as db:
            self._load(db, project_id)
            return self._load_scenarios(db, project_id)

    def create_scenario(self, project_id: str, definition: ScenarioInput) -> Scenario:
        with self.transaction() as db:
            project = self._load(db, project_id)
            scenario = Scenario(
                **dict(definition),
                scenario_id=str(uuid4()),
                project_id=project.id,
                created_at=datetime.now(UTC),
                **_run_scenario(project, definition),
            )
            db.execute(
                "INSERT INTO scenarios (scenario_id, project_id, data) VALUES (?, ?, ?)",
                (scenario.scenario_id, project.id, scenario.model_dump_json()),
            )
        return scenario

    def update_scenario(
        self, project_id: str, scenario_id: str, definition: ScenarioInput
    ) -> Scenario:
        """Relance un scénario, modifié ou non, sur l'état actuel du jardin."""
        with self.transaction() as db:
            project = self._load(db, project_id)
            for previous in self._load_scenarios(db, project_id):
                if previous.scenario_id == scenario_id:
                    break
            else:
                raise NotFoundError("Scénario introuvable.")
            return self._rerun_scenario(db, project, previous, definition)

    def _rerun_scenario(
        self,
        db: sqlite3.Connection,
        project: Project,
        previous: Scenario,
        definition: ScenarioInput,
    ) -> Scenario:
        scenario = previous.model_copy(
            update={**dict(definition), **_run_scenario(project, definition)}
        )
        db.execute(
            "INSERT INTO past_scenarios (scenario_id, project_id, data) VALUES (?, ?, ?)",
            (previous.scenario_id, project.id, previous.model_dump_json()),
        )
        self._save_scenario(db, scenario)
        return scenario

    def render_dir(self, render_id: str) -> Path:
        return self._renders_dir / render_id

    @staticmethod
    def _to_render(row: sqlite3.Row) -> Render:
        data = dict(row)
        del data["sequence"]
        spec, manifest = data.pop("spec"), data.pop("manifest")
        return Render(
            **data,
            spec=RenderSpec.model_validate_json(spec),
            manifest=Manifest.model_validate_json(manifest) if manifest else None,
        )

    def _load_render(self, db: sqlite3.Connection, project_id: str, render_id: str) -> Render:
        row = db.execute(
            "SELECT * FROM renders WHERE render_id = ? AND project_id = ?", (render_id, project_id)
        ).fetchone()
        if row is None:
            raise NotFoundError("Rendu introuvable.")
        return self._to_render(row)

    def _queue_render(self, db: sqlite3.Connection, project_id: str, spec: RenderSpec) -> Render:
        render_id = str(uuid4())
        db.execute(
            "INSERT INTO renders (render_id, project_id, status, created_at, spec)"
            " VALUES (?, ?, 'queued', ?, ?)",
            (render_id, project_id, datetime.now(UTC).isoformat(), spec.model_dump_json()),
        )
        return self._load_render(db, project_id, render_id)

    def _find_simulation(
        self, db: sqlite3.Connection, project_id: str, simulation_id: str
    ) -> tuple[Simulation, Scenario | None]:
        row = db.execute(
            "SELECT data FROM simulations"
            " WHERE project_id = ? AND json_extract(data, '$.simulation_id') = ?",
            (project_id, simulation_id),
        ).fetchone()
        if row:
            return Simulation.model_validate_json(row["data"]), None
        for scenario in (
            *self._load_scenarios(db, project_id),
            *self._load_scenarios(db, project_id, past=True),
        ):
            if scenario.variant.simulation_id == simulation_id:
                return scenario.variant, scenario
            if scenario.reference.simulation_id == simulation_id:
                return scenario.reference, None
        raise NotFoundError("Simulation introuvable.")

    def create_render(
        self, project_id: str, simulation_id: str, horizon_years: int, *, animated: bool = False
    ) -> Render:
        with self.transaction() as db:
            self._load(db, project_id)
            simulation, scenario = self._find_simulation(db, project_id, simulation_id)
            spec = _render_spec(simulation, horizon_years, scenario, animated=animated)
            return self._queue_render(db, project_id, spec)

    def retry_render(self, project_id: str, render_id: str) -> Render:
        """Refait la même demande sous un nouvel identifiant ; l'échec reste consultable."""
        with self.transaction() as db:
            failed = self._load_render(db, project_id, render_id)
            if failed.status != "failed":
                raise ConflictError("Seul un rendu en erreur peut être relancé.")
            return self._queue_render(db, project_id, failed.spec)

    def renders(self, project_id: str) -> tuple[Render, ...]:
        with self.transaction() as db:
            self._load(db, project_id)
            return self._load_renders(db, project_id)

    def _load_renders(self, db: sqlite3.Connection, project_id: str) -> tuple[Render, ...]:
        rows = db.execute(
            "SELECT * FROM renders WHERE project_id = ? ORDER BY sequence", (project_id,)
        ).fetchall()
        return tuple(self._to_render(row) for row in rows)

    def _snapshot(self, db: sqlite3.Connection, project_id: str) -> Snapshot:
        project = self._load(db, project_id)
        rows = db.execute(
            "SELECT data FROM simulations WHERE project_id = ? ORDER BY sequence", (project_id,)
        ).fetchall()
        return Snapshot(
            project=project,
            simulations=tuple(Simulation.model_validate_json(row["data"]) for row in rows),
            scenarios=self._load_scenarios(db, project_id),
            past_scenarios=self._load_scenarios(db, project_id, past=True),
            renders=self._load_renders(db, project_id),
        )

    def snapshot(self, project_id: str) -> Snapshot:
        with self.transaction() as db:
            return self._snapshot(db, project_id)

    def replay(self, project_id: str) -> None:
        """Refait simulation, scénarios et rendus sur le jardin actuel : tout, ou rien.

        Les réglages sont repris de la dernière simulation et de chaque scénario. Chaque couple
        (futur, horizon) déjà rendu, fixe ou animé, est redemandé une fois. Les anciens résultats
        sont conservés.
        """
        with self.transaction() as db:
            before = self._snapshot(db, project_id)
            if not before.simulations and not before.scenarios:
                raise ConflictError("Lancez d'abord une simulation ou un scénario.")
            # Source des nouveaux rendus, par scénario ; None pour le jardin actuel.
            sources: dict[str | None, tuple[Simulation, Scenario | None]] = {}
            if before.simulations:
                simulation = _simulate(
                    before.project, before.project.inventory, before.simulations[-1].parameters
                )
                self._insert_simulation(db, simulation)
                sources[None] = simulation, None
            for previous in before.scenarios:
                scenario = self._rerun_scenario(db, before.project, previous, previous)
                sources[scenario.scenario_id] = scenario.variant, scenario
            for scenario_id, horizon_years, animated in dict.fromkeys(
                (spec.scenario_id, spec.horizon_years, spec.growth is not None)
                for spec in (render.spec for render in before.renders)
            ):
                if scenario_id in sources:
                    simulation, scenario = sources[scenario_id]
                    spec = _render_spec(simulation, horizon_years, scenario, animated=animated)
                    self._queue_render(db, project_id, spec)

    def render(self, project_id: str, render_id: str) -> Render:
        with self.transaction() as db:
            return self._load_render(db, project_id, render_id)

    def scene_path(self, project_id: str, render_id: str) -> Path:
        manifest = self.render(project_id, render_id).manifest
        for artifact in manifest.artifacts if manifest else []:
            path = self.render_dir(render_id) / artifact.path
            if artifact.type == "scene" and path.is_file():
                return path
        raise NotFoundError("Ce rendu n'a pas de scène.")

    def claim_render(self) -> Render | None:
        """Passe la plus ancienne demande en attente à « en cours » et la renvoie."""
        with self.transaction() as db:
            row = db.execute(
                "UPDATE renders SET status = 'running', started_at = ? WHERE sequence ="
                " (SELECT MIN(sequence) FROM renders WHERE status = 'queued') RETURNING *",
                (datetime.now(UTC).isoformat(),),
            ).fetchone()
        return self._to_render(row) if row else None

    def finish_render(self, manifest: Manifest) -> None:
        with self.transaction() as db:
            db.execute(
                "UPDATE renders SET status = ?, finished_at = ?, manifest = ? WHERE render_id = ?",
                (
                    manifest.status,
                    datetime.now(UTC).isoformat(),
                    manifest.model_dump_json(),
                    manifest.render_id,
                ),
            )

    def requeue_interrupted_renders(self) -> None:
        with self.transaction() as db:
            db.execute(
                "UPDATE renders SET status = 'queued', started_at = NULL WHERE status = 'running'"
            )
