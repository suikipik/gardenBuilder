"""Persistance locale : SQLite pour les données, système de fichiers pour les photos."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.models import Parcel, Photo, Plan, PlanInput, Project, ProjectSummary


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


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
                    plan TEXT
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
        photo, plan = data.pop("photo"), data.pop("plan")
        return Project(
            **data,
            photo=Photo.model_validate_json(photo) if photo else None,
            plan=Plan.model_validate_json(plan) if plan else None,
        )

    @staticmethod
    def _touch(project: Project) -> None:
        project.revision += 1
        project.updated_at = datetime.now(UTC)

    @staticmethod
    def _save(db: sqlite3.Connection, project: Project) -> None:
        db.execute(
            "UPDATE projects SET updated_at = ?, revision = ?, photo = ?, plan = ? WHERE id = ?",
            (
                project.updated_at.isoformat(),
                project.revision,
                project.photo.model_dump_json() if project.photo else None,
                project.plan.model_dump_json() if project.plan else None,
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
            project.plan = Plan(calibration=plan.calibration, parcel=parcel)
            self._touch(project)
            self._save(db, project)
        return project
