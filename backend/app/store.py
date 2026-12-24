"""Persistance locale : SQLite pour les données, système de fichiers pour les photos."""

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.models import (
    MAX_PLANTS,
    Calibration,
    Inventory,
    Parcel,
    Photo,
    Plan,
    PlanInput,
    Plant,
    Project,
    ProjectSummary,
    Scenario,
    ScenarioInput,
    Simulation,
    SimulationParameters,
)
from app.simulation import simulate


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


def _recalibrate(plants: Iterable[Plant], old: Calibration, new: Calibration) -> None:
    """Garde chaque plante sur le même pixel de la photo quand l'échelle est corrigée.

    Les hauteurs et couronnes, saisies directement en mètres, ne changent pas.
    """
    old_scale, new_scale = old.meters_per_pixel, new.meters_per_pixel
    for plant in plants:
        x_px = old.origin_px[0] + plant.position_m[0] / old_scale
        y_px = old.origin_px[1] - plant.position_m[1] / old_scale
        plant.position_m = (
            round((x_px - new.origin_px[0]) * new_scale, 4),
            round((new.origin_px[1] - y_px) * new_scale, 4),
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


class Store:
    def __init__(self, data_dir: Path) -> None:
        self._db_path = data_dir / "garden.sqlite3"
        self._photos_dir = data_dir / "photos"
        self._photos_dir.mkdir(parents=True, exist_ok=True)
        with self._transaction() as db:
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

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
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
        with self._transaction() as db:
            db.execute(
                "INSERT INTO projects (id, name, created_at, updated_at, revision)"
                " VALUES (?, ?, ?, ?, ?)",
                (project.id, name, now.isoformat(), now.isoformat(), project.revision),
            )
        return project

    def list(self) -> list[ProjectSummary]:
        with self._transaction() as db:
            rows = db.execute(
                "SELECT id, name, created_at, updated_at, revision FROM projects"
                " ORDER BY updated_at DESC"
            ).fetchall()
        return [ProjectSummary(**dict(row)) for row in rows]

    def get(self, project_id: str) -> Project:
        with self._transaction() as db:
            return self._load(db, project_id)

    def photo_path(self, photo: Photo) -> Path:
        return self._photos_dir / photo.id

    def set_photo(self, project_id: str, photo: Photo, content: bytes) -> Project:
        path = self.photo_path(photo)
        try:
            with self._transaction() as db:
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
        with self._transaction() as db:
            project = self._load(db, project_id)
            if project.photo is None:
                raise ConflictError("Importez une photo avant d'enregistrer le plan.")
            # Une seule parcelle par projet dans le POC : son identifiant en découle.
            parcel = Parcel(parcel_id=f"parcel-{project.id}", **plan.parcel.model_dump())
            if project.plan and project.plan.calibration != plan.calibration:
                old, new = project.plan.calibration, plan.calibration
                _recalibrate(project.inventory.plants, old, new)
                # Les simulations déjà calculées, elles, ne changent pas.
                for scenario in self._load_scenarios(db, project_id):
                    _recalibrate([scenario.candidate], old, new)
                    self._save_scenario(db, scenario)
            project.plan = Plan(calibration=plan.calibration, parcel=parcel)
            self._touch(project)
            self._save(db, project)
        return project

    def set_inventory(self, project_id: str, inventory: Inventory) -> Project:
        with self._transaction() as db:
            project = self._load(db, project_id)
            if project.plan is None:
                raise ConflictError("Enregistrez le plan avant de placer des plantes.")
            project.inventory = inventory
            self._touch(project)
            self._save(db, project)
        return project

    def create_simulation(self, project_id: str, parameters: SimulationParameters) -> Simulation:
        # Le calcul se fait hors transaction, sur une copie du projet à une révision donnée.
        project = self.get(project_id)
        simulation = _simulate(project, project.inventory, parameters)
        with self._transaction() as db:
            db.execute(
                "INSERT INTO simulations (project_id, data) VALUES (?, ?)",
                (project.id, simulation.model_dump_json()),
            )
        return simulation

    def latest_simulation(self, project_id: str) -> Simulation | None:
        with self._transaction() as db:
            self._load(db, project_id)
            row = db.execute(
                "SELECT data FROM simulations WHERE project_id = ? ORDER BY sequence DESC LIMIT 1",
                (project_id,),
            ).fetchone()
        return Simulation.model_validate_json(row["data"]) if row else None

    @staticmethod
    def _load_scenarios(db: sqlite3.Connection, project_id: str) -> tuple[Scenario, ...]:
        rows = db.execute(
            "SELECT data FROM scenarios WHERE project_id = ? ORDER BY sequence", (project_id,)
        ).fetchall()
        return tuple(Scenario.model_validate_json(row["data"]) for row in rows)

    @staticmethod
    def _save_scenario(db: sqlite3.Connection, scenario: Scenario) -> None:
        db.execute(
            "UPDATE scenarios SET data = ? WHERE scenario_id = ?",
            (scenario.model_dump_json(), scenario.scenario_id),
        )

    def scenarios(self, project_id: str) -> tuple[Scenario, ...]:
        with self._transaction() as db:
            self._load(db, project_id)
            return self._load_scenarios(db, project_id)

    def create_scenario(self, project_id: str, definition: ScenarioInput) -> Scenario:
        with self._transaction() as db:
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
        with self._transaction() as db:
            project = self._load(db, project_id)
            for previous in self._load_scenarios(db, project_id):
                if previous.scenario_id == scenario_id:
                    break
            else:
                raise NotFoundError("Scénario introuvable.")
            scenario = previous.model_copy(
                update={**dict(definition), **_run_scenario(project, definition)}
            )
            self._save_scenario(db, scenario)
        return scenario
