"""Relevés faits sur place : photos, mémo vocal et position, rangés à côté du jardin.

Un relevé est un constat. Il ne modifie ni le plan, ni l'inventaire, ni la révision du projet.
"""

import shutil
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime
from io import BytesIO
from math import cos, radians, sin
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

from PIL import Image, ImageOps
from pydantic import ValidationError

from app.models import (
    Audio,
    GeoPoint,
    Georeference,
    Identification,
    Observation,
    ObservationAim,
    ObservationInput,
    ObservationPosition,
    Photo,
    PlantLinkInput,
    Point,
    Project,
    SpeciesCorrection,
    SpeciesCorrectionInput,
    Transcript,
)
from app.photos import InvalidPhotoError, inspect_photo
from app.store import ConflictError, NotFoundError, Store
from app.terrain import locate

MAX_PHOTOS = 12
MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_SIDE_PX = 2560
AUDIO_SUFFIXES = {
    "audio/webm": ".webm",
    "audio/mp4": ".m4a",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
}


class InvalidAudioError(Exception):
    pass


def clean_photo(content: bytes) -> tuple[Photo, bytes]:
    """Réenregistre la photo sans métadonnées : la position GPS n'y reste jamais."""
    inspect_photo(content)
    try:
        with Image.open(BytesIO(content)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
    except (OSError, ValueError, SyntaxError) as error:
        raise InvalidPhotoError("Photo illisible ou incomplète.") from error
    image.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
    # Une image neuve : ni EXIF, ni XMP, ni commentaire ne suivent.
    clean = Image.new("RGB", image.size)
    clean.paste(image)
    buffer = BytesIO()
    clean.save(buffer, "JPEG", quality=90)
    photo = Photo(
        id=str(uuid4()), media_type="image/jpeg", width_px=clean.width, height_px=clean.height
    )
    return photo, buffer.getvalue()


def check_audio(content: bytes, media_type: str | None) -> Audio:
    # Le navigateur ajoute le codec : « audio/webm;codecs=opus ».
    kind = (media_type or "").partition(";")[0].strip().lower()
    if kind not in AUDIO_SUFFIXES:
        raise InvalidAudioError("Format du mémo vocal non reconnu.")
    if not content:
        raise InvalidAudioError("Le mémo vocal est vide.")
    if len(content) > MAX_AUDIO_BYTES:
        raise InvalidAudioError("Le mémo vocal dépasse 25 Mo.")
    return Audio(media_type=kind, size_bytes=len(content))


class ObservationStore:
    def __init__(self, store: Store, data_dir: Path) -> None:
        self._store = store
        self._dir = data_dir / "observations"
        self._identifying = Lock()
        with store.transaction() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS observations (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    observation_id TEXT NOT NULL UNIQUE,
                    project_id TEXT NOT NULL REFERENCES projects (id),
                    data TEXT NOT NULL
                )
                """
            )

    @staticmethod
    def _load(db, project_id: str, observation_id: str) -> Observation:
        row = db.execute(
            "SELECT data FROM observations WHERE observation_id = ? AND project_id = ?",
            (observation_id, project_id),
        ).fetchone()
        if row is None:
            raise NotFoundError("Relevé introuvable.")
        return Observation.model_validate_json(row["data"])

    @staticmethod
    def _save(db, observation: Observation) -> None:
        db.execute(
            "UPDATE observations SET data = ? WHERE observation_id = ?",
            (observation.model_dump_json(), observation.observation_id),
        )

    def list(self, project_id: str) -> list[Observation]:
        """Du plus récent au plus ancien, selon l'heure sur le terrain."""
        self._store.get(project_id)
        with self._store.transaction() as db:
            rows = db.execute(
                "SELECT data FROM observations WHERE project_id = ?", (project_id,)
            ).fetchall()
        found = [Observation.model_validate_json(row["data"]) for row in rows]
        return sorted(found, key=lambda item: item.captured_at, reverse=True)

    def get(self, project_id: str, observation_id: str) -> Observation:
        with self._store.transaction() as db:
            return self._load(db, project_id, observation_id)

    def add(
        self,
        project_id: str,
        observation_id: UUID,
        definition: ObservationInput,
        photos: Iterable[bytes],
        audio: tuple[Audio, bytes] | None,
    ) -> Observation:
        """Enregistre un relevé. Le renvoyer après une coupure ne crée pas de doublon."""
        self._store.get(project_id)
        key = str(observation_id)
        with self._store.transaction() as db:
            known = db.execute(
                "SELECT project_id FROM observations WHERE observation_id = ?", (key,)
            ).fetchone()
            if known:
                if known["project_id"] != project_id:
                    raise ConflictError("Ce relevé appartient à un autre jardin.")
                return self._load(db, project_id, key)

        cleaned = [clean_photo(content) for content in photos]
        if not cleaned and audio is None and not definition.note:
            raise ConflictError("Un relevé contient au moins une photo, un mémo ou une note.")
        observation = Observation(
            **definition.model_dump(),
            observation_id=key,
            project_id=project_id,
            received_at=datetime.now(UTC),
            photos=[photo for photo, _ in cleaned],
            audio=audio[0] if audio else None,
            transcript=Transcript(status="pending") if audio else None,
        )
        # Dossier propre à cet envoi : deux envois simultanés ne se mélangent pas.
        staging = self._dir / f".{uuid4()}"
        staging.mkdir(parents=True)
        try:
            for photo, content in cleaned:
                (staging / f"{photo.id}.jpg").write_bytes(content)
            if audio:
                (staging / f"audio{AUDIO_SUFFIXES[audio[0].media_type]}").write_bytes(audio[1])
            with self._store.transaction() as db:
                if db.execute(
                    "SELECT 1 FROM observations WHERE observation_id = ?", (key,)
                ).fetchone():
                    return self._load(db, project_id, key)
                db.execute(
                    "INSERT INTO observations (observation_id, project_id, data) VALUES (?, ?, ?)",
                    (key, project_id, observation.model_dump_json()),
                )
                # Sans ligne en base, ce dossier vient d'un envoi interrompu.
                shutil.rmtree(self._dir / key, ignore_errors=True)
                staging.rename(self._dir / key)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        return observation

    def photo_path(self, project_id: str, observation_id: str, photo_id: str) -> Path:
        observation = self.get(project_id, observation_id)
        if all(photo.id != photo_id for photo in observation.photos):
            raise NotFoundError("Photo introuvable.")
        return self._dir / observation.observation_id / f"{photo_id}.jpg"

    def identify(
        self,
        project_id: str,
        observation_id: str,
        photo_id: str,
        ask: Callable[[bytes], Identification],
    ) -> Observation:
        """Identifie la plante d'une photo. Une photo déjà identifiée n'est pas renvoyée."""
        # Une demande à la fois : deux appuis rapprochés ne comptent qu'une fois dans le quota.
        with self._identifying:
            path = self.photo_path(project_id, observation_id, photo_id)
            observation = self.get(project_id, observation_id)
            if photo_id in observation.identifications:
                return observation
            identification = ask(path.read_bytes())
            with self._store.transaction() as db:
                observation = self._load(db, project_id, observation_id)
                observation.identifications[photo_id] = identification
                self._save(db, observation)
            return observation

    def correct_species(
        self,
        project_id: str,
        observation_id: str,
        photo_id: str,
        correction: SpeciesCorrectionInput | None,
    ) -> Observation:
        """Enregistre l'espèce donnée par l'utilisateur ; `None` l'efface."""
        self.photo_path(project_id, observation_id, photo_id)
        with self._store.transaction() as db:
            observation = self._load(db, project_id, observation_id)
            if correction is None:
                observation.corrections.pop(photo_id, None)
            else:
                observation.corrections[photo_id] = SpeciesCorrection(
                    **correction.model_dump(), corrected_at=datetime.now(UTC)
                )
            observation.edited_at = datetime.now(UTC)
            self._save(db, observation)
        return observation

    def set_aim(self, project_id: str, observation_id: str, aim: ObservationAim) -> Observation:
        """Enregistre la direction et la distance ; `None` les efface."""
        with self._store.transaction() as db:
            observation = self._load(db, project_id, observation_id)
            if (observation.direction, observation.distance_m) != (aim.direction, aim.distance_m):
                observation.direction, observation.distance_m = aim.direction, aim.distance_m
                observation.edited_at = datetime.now(UTC)
                self._save(db, observation)
        return observation

    def set_plants(self, project_id: str, observation_id: str, link: PlantLinkInput) -> Observation:
        """Relie le relevé à des plantes du jardin, ou confirme qu'elles sont à jour."""
        known = {plant.id for plant in self._store.get(project_id).inventory.plants}
        if not known.issuperset(link.plant_ids):
            raise ConflictError("Cette plante n'est plus sur le plan. Choisissez-en une autre.")
        now = datetime.now(UTC)
        with self._store.transaction() as db:
            observation = self._load(db, project_id, observation_id)
            observation.plant_ids = list(dict.fromkeys(link.plant_ids))
            observation.linked_at = now if link.plant_ids else None
            observation.processed_at = (observation.processed_at or now) if link.processed else None
            self._save(db, observation)
        return observation

    def record_changes(
        self,
        project: Project,
        links: Mapping[str, Iterable[str]],
        processed_ids: Iterable[str],
        read_at: datetime,
    ) -> None:
        """Après la mise à jour du jardin, relie les relevés et marque ceux qui sont traités.

        `read_at` est l'heure où les relevés ont été lus : une correction faite ensuite n'est pas
        dans le jardin et reste à vérifier.
        """
        known = {plant.id for plant in project.inventory.plants}
        processed = set(processed_ids)
        with self._store.transaction() as db:
            for key in processed | links.keys():
                try:
                    observation = self._load(db, project.id, key)
                except NotFoundError:
                    # Supprimé depuis la proposition.
                    continue
                kept = [plant_id for plant_id in observation.plant_ids if plant_id in known]
                observation.plant_ids = list(dict.fromkeys([*kept, *links.get(key, [])]))
                observation.linked_at = read_at if observation.plant_ids else None
                if key in processed:
                    observation.processed_at = datetime.now(UTC)
                self._save(db, observation)

    def audio_path(self, observation: Observation) -> Path:
        if observation.audio is None:
            raise NotFoundError("Ce relevé n'a pas de mémo vocal.")
        suffix = AUDIO_SUFFIXES[observation.audio.media_type]
        return self._dir / observation.observation_id / f"audio{suffix}"

    def set_processed(
        self, project_id: str, observation_id: str, *, processed: bool
    ) -> Observation:
        with self._store.transaction() as db:
            observation = self._load(db, project_id, observation_id)
            observation.processed_at = datetime.now(UTC) if processed else None
            self._save(db, observation)
        return observation

    def delete(self, project_id: str, observation_id: str) -> None:
        with self._store.transaction() as db:
            observation = self._load(db, project_id, observation_id)
            db.execute(
                "DELETE FROM observations WHERE observation_id = ?", (observation.observation_id,)
            )
        shutil.rmtree(self._dir / observation.observation_id, ignore_errors=True)

    def next_untranscribed(self, skip: set[str]) -> Observation | None:
        with self._store.transaction() as db:
            rows = db.execute("SELECT data FROM observations ORDER BY sequence").fetchall()
        for row in rows:
            observation = Observation.model_validate_json(row["data"])
            transcript = observation.transcript
            if (
                transcript
                and transcript.status != "completed"
                and observation.observation_id not in skip
            ):
                return observation
        return None

    def set_transcript(self, observation: Observation, transcript: Transcript) -> None:
        with self._store.transaction() as db:
            try:
                current = self._load(db, observation.project_id, observation.observation_id)
            except NotFoundError:
                # Supprimé pendant la transcription.
                return
            current.transcript = transcript
            self._save(db, current)


def _place(
    position: ObservationPosition, georeference: Georeference | None
) -> tuple[Point | None, str]:
    """Place du téléphone sur le plan, si elle est connue, et sa description."""
    accuracy = f"à ± {position.accuracy_m:.0f} m"
    if georeference is None:
        reason = "mais jardin non calé : place inconnue sur le plan"
        return None, f"GPS enregistré, {accuracy}, {reason}"
    try:
        point = GeoPoint(latitude_deg=position.latitude_deg, longitude_deg=position.longitude_deg)
    except ValidationError:
        return None, "GPS hors de la zone couverte : place inconnue sur le plan"
    [(x, y)] = locate(georeference, [point])
    return (x, y), f"téléphone sur le plan : x = {x:.1f} m, y = {y:.1f} m, {accuracy}"


DIRECTION_SOURCES = {
    "photo": "lue dans la photo",
    "compass": "boussole du téléphone",
    "manual": "réglée à la main",
}


def _describe_aim(observation: Observation, origin: Point | None, project: Project) -> list[str]:
    lines = []
    direction, distance_m = observation.direction, observation.distance_m
    if direction:
        lines.append(
            f"  direction de la plante : {direction.azimuth_deg:.0f}° dans le sens horaire depuis"
            f" le nord ({DIRECTION_SOURCES[direction.source]})"
        )
    if distance_m:
        lines.append(f"  distance entre le téléphone et la plante : {distance_m:.1f} m")
    if direction and distance_m and origin and project.plan:
        # Même calcul que `aimAt` dans l'interface.
        angle = radians(project.plan.parcel.north_angle_deg + direction.azimuth_deg)
        x, y = origin[0] + distance_m * sin(angle), origin[1] + distance_m * cos(angle)
        lines.append(f"  place estimée de la plante : x = {x:.1f} m, y = {y:.1f} m")
    return lines


def _describe_links(observation: Observation, project: Project) -> str:
    names = {plant.id: plant.name for plant in project.inventory.plants}
    linked = ", ".join(
        f"{key} (« {names[key]} »)" if key in names else f"{key} (retirée du plan)"
        for key in observation.plant_ids
    )
    check = " · à vérifier : relevé corrigé depuis" if observation.outdated else ""
    return f"  déjà relié à : {linked}{check}"


def describe(
    observation: Observation,
    observations: "ObservationStore",
    georeference: Georeference | None,
    project: Project,
) -> str:
    """Résumé lisible par Claude. Position en mètres sur le plan, jamais en latitude/longitude."""
    key = observation.observation_id
    lines = [f"- {key} · {observation.captured_at.astimezone():%d/%m/%Y %H:%M}"]
    if observation.processed_at:
        lines[0] += " · traité"
    if observation.note:
        lines.append(f"  note : {observation.note}")
    if transcript := observation.transcript:
        status = {"pending": "(transcription en attente)", "failed": "(transcription en échec)"}
        lines.append(f"  mémo : {status.get(transcript.status) or transcript.text or '(silence)'}")
    for photo in observation.photos:
        lines.append(f"  photo : {observations.photo_path(project.id, key, photo.id)}")
        if correction := observation.corrections.get(photo.id):
            latin = f" ({correction.latin_name})" if correction.latin_name else ""
            lines.append(f"    espèce corrigée par l'utilisateur : {correction.name}{latin}")
        if identification := observation.identifications.get(photo.id):
            species = ", ".join(
                f"{item.name or 'sans nom français'} ({item.latin_name}) {item.score:.0%}"
                for item in identification.species
            )
            lines.append(f"    Pl@ntNet : {species or 'aucune espèce reconnue'}")
    origin = None
    if observation.position:
        origin, place = _place(observation.position, georeference)
        lines.append(f"  {place}")
    lines += _describe_aim(observation, origin, project)
    if observation.plant_ids:
        lines.append(_describe_links(observation, project))
    return "\n".join(lines)
