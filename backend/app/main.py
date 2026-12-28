import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Json

from app.access import refusal
from app.assistant import (
    Assistant,
    AssistantState,
    MessageInput,
    find_claude,
)
from app.catalog import CATALOG, Species
from app.models import (
    ControlPoint,
    GeoreferenceInput,
    GeoreferenceState,
    Inventory,
    LocateInput,
    Name,
    Observation,
    ObservationAim,
    ObservationInput,
    Overview,
    PlanInput,
    PlantLinkInput,
    Point,
    Project,
    ProjectInput,
    ProjectListItem,
    Render,
    RenderInput,
    Scenario,
    ScenarioInput,
    Simulation,
    SimulationInput,
    SpeciesCorrectionInput,
)
from app.observations import (
    AUDIO_SUFFIXES,
    MAX_AUDIO_BYTES,
    MAX_PHOTOS,
    InvalidAudioError,
    ObservationStore,
    check_audio,
)
from app.overview import build_overview
from app.photos import MAX_PHOTO_BYTES, InvalidPhotoError, inspect_photo
from app.plantnet import PlantNet, PlantNetError
from app.store import ConflictError, NotFoundError, Store
from app.terrain import (
    DEFAULT_SOURCE,
    MAX_TERRAIN_BYTES,
    MAX_TERRAIN_FILES,
    TerrainError,
    build_terrain,
    check_georeference,
    describe_georeference,
    locate,
)
from app.transcription import TranscriptionWorker, available_loader
from app.worker import RenderWorker

API_VERSION = "0.17.0"
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"


class Dictation(BaseModel):
    text: str


class PlantNetKey(BaseModel):
    key: str


class PlantNetState(BaseModel):
    """La clé elle-même n'est jamais renvoyée."""

    configured: bool


class Health(BaseModel):
    status: Literal["ok"]
    version: str


def create_app(data_dir: Path | None = None) -> FastAPI:
    data_dir = data_dir or Path(os.environ.get("GARDEN_DATA_DIR") or DEFAULT_DATA_DIR)
    store = Store(data_dir)
    worker = RenderWorker(store)
    observations = ObservationStore(store, data_dir)
    plantnet = PlantNet(data_dir)
    transcriber = TranscriptionWorker(observations, available_loader())
    assistant = Assistant(
        store,
        observations,
        data_dir,
        enabled=os.environ.get("GARDEN_ASSISTANT") == "on",
        claude=find_claude(),
    )
    remote_user = os.environ.get("GARDEN_TAILSCALE_USER")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        worker.start()
        transcriber.start()
        yield
        transcriber.stop()
        worker.stop()

    app = FastAPI(title="Garden Builder API", version=API_VERSION, lifespan=lifespan)
    app.state.worker = worker
    app.state.observations = observations
    app.state.transcriber = transcriber

    @app.middleware("http")
    async def check_access(request: Request, call_next):
        reason = refusal(request.method, request.headers, remote_user)
        return JSONResponse({"detail": reason}, 403) if reason else await call_next(request)

    def error_handler(status_code: int):
        def handle(_: Request, error: Exception) -> JSONResponse:
            return JSONResponse({"detail": str(error)}, status_code=status_code)

        return handle

    app.add_exception_handler(NotFoundError, error_handler(404))
    app.add_exception_handler(ConflictError, error_handler(409))
    app.add_exception_handler(InvalidPhotoError, error_handler(422))
    app.add_exception_handler(TerrainError, error_handler(422))
    app.add_exception_handler(InvalidAudioError, error_handler(422))
    app.add_exception_handler(PlantNetError, error_handler(502))

    @app.get("/api/health")
    def health() -> Health:
        return Health(status="ok", version=API_VERSION)

    @app.post("/api/projects", status_code=201)
    def create_project(project: ProjectInput) -> Project:
        return store.create(project.name)

    @app.get("/api/projects")
    def list_projects() -> list[ProjectListItem]:
        return store.list()

    @app.get("/api/projects/{project_id}")
    def get_project(project_id: str) -> Project:
        return store.get(project_id)

    @app.put("/api/projects/{project_id}/photo")
    def put_photo(project_id: str, file: UploadFile) -> Project:
        content = file.file.read(MAX_PHOTO_BYTES + 1)
        return store.set_photo(project_id, inspect_photo(content), content)

    @app.get("/api/projects/{project_id}/photo")
    def get_photo(project_id: str) -> FileResponse:
        photo = store.get(project_id).photo
        if photo is None:
            raise HTTPException(404, "Ce projet n'a pas de photo.")
        return FileResponse(store.photo_path(photo), media_type=photo.media_type)

    @app.put("/api/projects/{project_id}/plan")
    def put_plan(project_id: str, plan: PlanInput) -> Project:
        return store.set_plan(project_id, plan)

    @app.put("/api/projects/{project_id}/terrain")
    def put_terrain(
        project_id: str,
        files: list[UploadFile],
        # Liste JSON de `ControlPoint`, dans un champ de formulaire à côté des fichiers.
        control_points: Annotated[Json[list[ControlPoint]], Form()],
        source: Annotated[Name, Form()] = DEFAULT_SOURCE,
    ) -> Project:
        if len(files) > MAX_TERRAIN_FILES:
            raise TerrainError(f"Importez au plus {MAX_TERRAIN_FILES} fichiers à la fois.")
        contents = [file.file.read(MAX_TERRAIN_BYTES + 1) for file in files]
        return store.set_terrain(
            project_id,
            lambda parcel: build_terrain(contents, control_points, parcel.boundary, source),
        )

    @app.delete("/api/projects/{project_id}/terrain")
    def delete_terrain(project_id: str) -> Project:
        return store.set_terrain(project_id, None)

    @app.get("/api/projects/{project_id}/georeference")
    def get_georeference(project_id: str) -> GeoreferenceState | None:
        georeference = store.georeference(project_id)
        return describe_georeference(georeference) if georeference else None

    @app.put("/api/projects/{project_id}/georeference")
    def put_georeference(project_id: str, georeference: GeoreferenceInput) -> GeoreferenceState:
        check_georeference(georeference.control_points)
        return describe_georeference(store.set_georeference(project_id, georeference))

    @app.post("/api/projects/{project_id}/georeference/locate")
    def locate_points(project_id: str, body: LocateInput) -> list[Point]:
        """Convertit sans rien enregistrer. En POST : aucune position dans une adresse."""
        georeference = store.georeference(project_id)
        if georeference is None:
            raise ConflictError("Calez d'abord le jardin sur le GPS.")
        return locate(georeference, body.points)

    @app.put("/api/projects/{project_id}/inventory")
    def put_inventory(project_id: str, inventory: Inventory) -> Project:
        return store.set_inventory(project_id, inventory)

    @app.post("/api/projects/{project_id}/simulations", status_code=201)
    def create_simulation(project_id: str, simulation: SimulationInput) -> Simulation:
        return store.create_simulation(project_id, simulation.parameters)

    @app.get("/api/projects/{project_id}/simulations/latest")
    def get_latest_simulation(project_id: str) -> Simulation | None:
        return store.latest_simulation(project_id)

    @app.get("/api/projects/{project_id}/scenarios")
    def list_scenarios(project_id: str) -> list[Scenario]:
        return list(store.scenarios(project_id))

    @app.post("/api/projects/{project_id}/scenarios", status_code=201)
    def create_scenario(project_id: str, scenario: ScenarioInput) -> Scenario:
        return store.create_scenario(project_id, scenario)

    @app.put("/api/projects/{project_id}/scenarios/{scenario_id}")
    def put_scenario(project_id: str, scenario_id: str, scenario: ScenarioInput) -> Scenario:
        return store.update_scenario(project_id, scenario_id, scenario)

    @app.post("/api/projects/{project_id}/renders", status_code=202)
    def create_render(project_id: str, render: RenderInput) -> Render:
        queued = store.create_render(
            project_id,
            render.source_simulation_id,
            render.horizon_years,
            animated=render.animated,
        )
        worker.notify()
        return queued

    @app.get("/api/projects/{project_id}/renders")
    def list_renders(project_id: str) -> list[Render]:
        return list(store.renders(project_id))

    @app.get("/api/projects/{project_id}/renders/{render_id}")
    def get_render(project_id: str, render_id: str) -> Render:
        return store.render(project_id, render_id)

    @app.post("/api/projects/{project_id}/renders/{render_id}/retry", status_code=202)
    def retry_render(project_id: str, render_id: str) -> Render:
        queued = store.retry_render(project_id, render_id)
        worker.notify()
        return queued

    @app.get("/api/projects/{project_id}/renders/{render_id}/scene")
    def get_scene(project_id: str, render_id: str) -> FileResponse:
        path = store.scene_path(project_id, render_id)
        return FileResponse(path, media_type="model/gltf-binary")

    @app.get("/api/projects/{project_id}/overview")
    def get_overview(project_id: str) -> Overview:
        return build_overview(store.snapshot(project_id), store.render_dir, API_VERSION)

    @app.post("/api/projects/{project_id}/replay", status_code=202)
    def replay(project_id: str) -> Overview:
        store.replay(project_id)
        worker.notify()
        return get_overview(project_id)

    @app.get("/api/projects/{project_id}/observations")
    def list_observations(project_id: str) -> list[Observation]:
        return observations.list(project_id)

    @app.put("/api/projects/{project_id}/observations/{observation_id}")
    def put_observation(
        project_id: str,
        # Choisi par le téléphone : un envoi répété après une coupure reste le même relevé.
        observation_id: UUID,
        observation: Annotated[Json[ObservationInput], Form()],
        photos: list[UploadFile] | None = None,
        audio: UploadFile | None = None,
    ) -> Observation:
        photos = photos or []
        if len(photos) > MAX_PHOTOS:
            raise InvalidPhotoError(f"Un relevé contient au plus {MAX_PHOTOS} photos.")
        memo = None
        if audio:
            content = audio.file.read(MAX_AUDIO_BYTES + 1)
            memo = check_audio(content, audio.content_type), content
        saved = observations.add(
            project_id,
            observation_id,
            observation,
            (photo.file.read(MAX_PHOTO_BYTES + 1) for photo in photos),
            memo,
        )
        transcriber.notify()
        return saved

    @app.delete("/api/projects/{project_id}/observations/{observation_id}", status_code=204)
    def delete_observation(project_id: str, observation_id: str) -> None:
        observations.delete(project_id, observation_id)

    @app.put("/api/projects/{project_id}/observations/{observation_id}/aim")
    def put_observation_aim(
        project_id: str, observation_id: str, aim: ObservationAim
    ) -> Observation:
        return observations.set_aim(project_id, observation_id, aim)

    @app.put("/api/projects/{project_id}/observations/{observation_id}/plants")
    def put_observation_plants(
        project_id: str, observation_id: str, link: PlantLinkInput
    ) -> Observation:
        return observations.set_plants(project_id, observation_id, link)

    @app.get("/api/projects/{project_id}/observations/{observation_id}/photos/{photo_id}")
    def get_observation_photo(project_id: str, observation_id: str, photo_id: str) -> FileResponse:
        path = observations.photo_path(project_id, observation_id, photo_id)
        return FileResponse(path, media_type="image/jpeg")

    @app.post("/api/projects/{project_id}/observations/{observation_id}/photos/{photo_id}/identify")
    def identify_photo(project_id: str, observation_id: str, photo_id: str) -> Observation:
        """Envoie cette seule image à Pl@ntNet, sauf si elle est déjà identifiée."""
        return observations.identify(project_id, observation_id, photo_id, plantnet.identify)

    @app.put("/api/projects/{project_id}/observations/{observation_id}/photos/{photo_id}/species")
    def put_photo_species(
        project_id: str, observation_id: str, photo_id: str, correction: SpeciesCorrectionInput
    ) -> Observation:
        return observations.correct_species(project_id, observation_id, photo_id, correction)

    @app.delete(
        "/api/projects/{project_id}/observations/{observation_id}/photos/{photo_id}/species"
    )
    def delete_photo_species(project_id: str, observation_id: str, photo_id: str) -> Observation:
        return observations.correct_species(project_id, observation_id, photo_id, None)

    @app.get("/api/plantnet")
    def get_plantnet() -> PlantNetState:
        return PlantNetState(configured=plantnet.configured)

    @app.put("/api/plantnet")
    def put_plantnet_key(body: PlantNetKey) -> PlantNetState:
        plantnet.set_key(body.key)
        return get_plantnet()

    @app.get("/api/projects/{project_id}/observations/{observation_id}/audio")
    def get_observation_audio(project_id: str, observation_id: str) -> FileResponse:
        observation = observations.get(project_id, observation_id)
        path = observations.audio_path(observation)
        return FileResponse(path, media_type=observation.audio.media_type)

    @app.get("/api/assistant")
    def get_assistant() -> AssistantState:
        return assistant.state()

    @app.post("/api/assistant/messages", status_code=202)
    def send_message(message: MessageInput) -> AssistantState:
        return assistant.send(message)

    @app.delete("/api/assistant/messages")
    def reset_conversation() -> AssistantState:
        return assistant.reset()

    @app.post("/api/assistant/stop")
    def stop_assistant() -> AssistantState:
        return assistant.stop()

    @app.post("/api/assistant/garden")
    def apply_garden_proposal() -> AssistantState:
        return assistant.apply_garden()

    @app.delete("/api/assistant/garden")
    def reject_garden_proposal() -> AssistantState:
        return assistant.reject_garden()

    @app.post("/api/assistant/code", status_code=202)
    def implement_plan() -> AssistantState:
        return assistant.implement()

    @app.delete("/api/assistant/code")
    def abandon_change() -> AssistantState:
        return assistant.abandon()

    @app.post("/api/assistant/code/deploy", status_code=202)
    def deploy_change() -> AssistantState:
        return assistant.deploy()

    @app.post("/api/assistant/dictation")
    def dictate(audio: UploadFile) -> Dictation:
        """Transcrit une demande dictée. Le son n'est pas conservé."""
        if not transcriber.available:
            raise ConflictError("La dictée n'est pas installée sur ce serveur.")
        content = audio.file.read(MAX_AUDIO_BYTES + 1)
        suffix = AUDIO_SUFFIXES[check_audio(content, audio.content_type).media_type]
        with tempfile.NamedTemporaryFile(suffix=suffix) as file:
            file.write(content)
            file.flush()
            return Dictation(text=transcriber.transcribe(Path(file.name)))

    @app.get("/api/species")
    def list_species() -> list[Species]:
        return CATALOG

    # Interface compilée, pour le service du téléphone. En développement, Vite s'en charge.
    if web_dir := os.environ.get("GARDEN_WEB_DIR"):
        app.mount("/", StaticFiles(directory=web_dir, html=True))

    return app
