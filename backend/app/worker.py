"""Worker de rendu : traite dans un fil dédié les demandes enregistrées en base."""

import hashlib
import logging
import shutil
from pathlib import Path
from threading import Event, Thread

from app.assets import ASSET_CATALOG_VERSION
from app.models import Artifact, Manifest, Render, RenderError
from app.scene import GENERATOR_VERSION, UnknownAssetError, build_scene
from app.store import Store

logger = logging.getLogger(__name__)
SCENE_FILE = "scene.glb"


def _diagnose(error: Exception) -> RenderError:
    if isinstance(error, UnknownAssetError):
        return RenderError(code="UNKNOWN_ASSET", message=str(error))
    if isinstance(error, OSError):
        return RenderError(
            code="STORAGE_FAILED", message=f"Écriture de la scène impossible : {error}"
        )
    return RenderError(
        code="GENERATION_FAILED",
        message=f"La génération a échoué ({type(error).__name__} : {error}).",
    )


class RenderWorker:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._wake = Event()
        self._stopping = False
        self._thread: Thread | None = None

    def start(self) -> None:
        # Un rendu « en cours » au démarrage vient d'un arrêt brutal : il est repris.
        self._store.requeue_interrupted_renders()
        self._stopping = False
        self._wake.set()
        self._thread = Thread(target=self._run, name="render-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        if self._thread:
            self._thread.join()

    def notify(self) -> None:
        self._wake.set()

    def _run(self) -> None:
        while True:
            self._wake.wait()
            self._wake.clear()
            if self._stopping:
                return
            try:
                self.run_pending()
            except Exception:
                logger.exception("Le worker de rendu n'a pas pu traiter la file.")

    def run_pending(self) -> None:
        while not self._stopping and (render := self._store.claim_render()):
            self._process(render)

    def _process(self, render: Render) -> None:
        directory = self._store.render_dir(render.render_id)
        error, artifacts = None, []
        try:
            artifacts = [self._write_scene(directory, render)]
        except Exception as cause:
            logger.exception("Rendu %s en échec.", render.render_id)
            error = _diagnose(cause)
        manifest = Manifest(
            render_id=render.render_id,
            source_simulation_id=render.spec.source_simulation_id,
            status="failed" if error else "completed",
            artifacts=artifacts,
            error=error,
            generator_version=GENERATOR_VERSION,
            asset_catalog_version=ASSET_CATALOG_VERSION,
        )
        try:
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "manifest.json").write_text(
                manifest.model_dump_json(indent=2), encoding="utf-8"
            )
        except OSError:
            # Le manifest est aussi en base : l'échec reste visible.
            logger.exception("Manifest du rendu %s non écrit sur disque.", render.render_id)
        self._store.finish_render(manifest)

    @staticmethod
    def _write_scene(directory: Path, render: Render) -> Artifact:
        content = build_scene(render.spec)
        shutil.rmtree(directory, ignore_errors=True)
        directory.mkdir(parents=True)
        (directory / SCENE_FILE).write_bytes(content)
        return Artifact(
            type="scene",
            path=SCENE_FILE,
            media_type="model/gltf-binary",
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
        )
