"""Transcription des mémos vocaux sur cette machine : aucun son n'est envoyé ailleurs."""

import logging
import os
import re
from collections.abc import Callable
from importlib.util import find_spec
from pathlib import Path
from threading import Event, Lock, Thread

from app.catalog import CATALOG
from app.models import Transcript
from app.observations import ObservationStore

logger = logging.getLogger(__name__)
MODEL = "large-v3-turbo"
# Whisper invente ces génériques de sous-titres sur du vent ou un silence.
_CREDITS = re.compile(
    r"\W*sous-?\s?titr\w*[^.]{0,40}(amara\.org|st\W?\s?\d+|radio-canada)\W*", re.IGNORECASE
)

Transcribe = Callable[[Path], str]


def clean_text(text: str) -> str:
    text = " ".join(text.split())
    return "" if _CREDITS.fullmatch(text) else text


def load_whisper() -> Transcribe:
    from faster_whisper import WhisperModel

    try:
        model = WhisperModel(MODEL, device="mps", compute_type="float16")
    except (ValueError, RuntimeError) as error:
        logger.warning("Whisper sans carte graphique (%s) : calcul sur le processeur.", error)
        model = WhisperModel(MODEL, device="cpu", compute_type="int8")
    # Une liste de mots, pas une phrase : Whisper la recopierait.
    hint = ", ".join(species.name for species in CATALOG)

    def transcribe(path: Path) -> str:
        segments, _ = model.transcribe(
            str(path), language="fr", beam_size=5, vad_filter=True, initial_prompt=hint
        )
        return clean_text(" ".join(segment.text for segment in segments))

    return transcribe


def available_loader() -> Callable[[], Transcribe] | None:
    """None sans le groupe `voice` ou si elle est désactivée : les mémos restent en attente."""
    if os.environ.get("GARDEN_TRANSCRIPTION") == "off" or not find_spec("faster_whisper"):
        return None
    return load_whisper


class TranscriptionWorker:
    """Un fil, un mémo à la fois. Le modèle n'est chargé qu'au premier mémo."""

    def __init__(
        self, observations: ObservationStore, loader: Callable[[], Transcribe] | None
    ) -> None:
        self._observations = observations
        self._loader = loader
        self._transcribe: Transcribe | None = None
        self._lock = Lock()
        # Un mémo en échec est retenté au prochain démarrage, pas en boucle.
        self._failed: set[str] = set()
        self._wake = Event()
        self._stopping = False
        self._thread: Thread | None = None

    def start(self) -> None:
        if self._loader is None:
            return
        self._stopping = False
        self._wake.set()
        self._thread = Thread(target=self._run, name="transcription-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        if self._thread:
            self._thread.join()

    @property
    def available(self) -> bool:
        return self._loader is not None

    def transcribe(self, path: Path) -> str:
        """Une transcription à la fois, dictée ou mémo, avec un seul modèle en mémoire."""
        with self._lock:
            self._transcribe = self._transcribe or self._loader()
            return self._transcribe(path)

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
                logger.exception("La file des transcriptions n'a pas pu être traitée.")

    def run_pending(self) -> None:
        while (
            not self._stopping
            and self._loader
            and (observation := self._observations.next_untranscribed(self._failed))
        ):
            try:
                text = self.transcribe(self._observations.audio_path(observation))
                transcript = Transcript(status="completed", text=text)
            except Exception as error:
                logger.exception("Mémo %s non transcrit.", observation.observation_id)
                self._failed.add(observation.observation_id)
                transcript = Transcript(status="failed", error=f"{type(error).__name__} : {error}")
            self._observations.set_transcript(observation, transcript)
