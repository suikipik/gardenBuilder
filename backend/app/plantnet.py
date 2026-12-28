"""Identification d'une plante par Pl@ntNet, à la demande de l'utilisateur.

Seule l'image part : ni position, ni note, ni mémo, ni nom du jardin. Un appel fait une seule
demande, sans nouvel essai, car le quota est quotidien.
"""

import logging
import os
import re
from datetime import UTC, datetime
from pathlib import Path

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.models import Identification, IdentifiedSpecies
from app.store import ConflictError

API_URL = "https://my-api.plantnet.org/v2/identify/all"
MAX_SPECIES = 3
TIMEOUT_S = 60
KEY_FORMAT = re.compile(r"[A-Za-z0-9_-]{10,200}")

# La clé voyage dans l'adresse, que ces bibliothèques écrivent dans leurs journaux.
for name in ("httpx", "httpcore"):
    logging.getLogger(name).setLevel(logging.WARNING)


class PlantNetError(Exception):
    """Échec de Pl@ntNet, montré tel quel à l'utilisateur. Ne contient jamais la clé."""


class _Species(BaseModel):
    latin_name: str = Field(alias="scientificNameWithoutAuthor")
    common_names: list[str] = Field(alias="commonNames", default=[])


class _Result(BaseModel):
    score: float
    species: _Species


class _Response(BaseModel):
    results: list[_Result]
    remaining: int | None = Field(alias="remainingIdentificationRequests", default=None)


def _species_not_found(response: httpx.Response) -> bool:
    """Un 404 veut dire « aucune espèce reconnue », sauf si l'adresse elle-même a changé."""
    return response.status_code == 404 and "species not found" in response.text.lower()


class PlantNet:
    def __init__(self, data_dir: Path) -> None:
        self._path = data_dir / "plantnet.key"

    def _key(self) -> str | None:
        try:
            return self._path.read_text(encoding="utf-8").strip() or None
        except FileNotFoundError:
            return None

    @property
    def configured(self) -> bool:
        return self._key() is not None

    def set_key(self, key: str) -> None:
        key = key.strip()
        if not KEY_FORMAT.fullmatch(key):
            raise ConflictError("Cette clé n'a pas la forme attendue. Recopiez-la en entier.")
        temporary = self._path.with_name("plantnet.key.tmp")
        temporary.unlink(missing_ok=True)
        # Lisible par le seul compte du Mac, dès la création.
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(key)
        temporary.replace(self._path)

    def identify(self, photo: bytes) -> Identification:
        key = self._key()
        if key is None:
            raise ConflictError(
                "Il manque la clé Pl@ntNet : créez-la sur my.plantnet.org, puis collez-la dans"
                " « Clé Pl@ntNet », sur cette page."
            )
        try:
            response = httpx.post(
                API_URL,
                params={"api-key": key, "lang": "fr", "nb-results": MAX_SPECIES},
                data={"organs": "auto"},
                files={"images": ("photo.jpg", photo, "image/jpeg")},
                timeout=TIMEOUT_S,
            )
        except httpx.HTTPError:
            # Sans la cause : son texte pourrait citer l'adresse, donc la clé.
            raise PlantNetError(
                "Pl@ntNet n'a pas répondu. La demande a pu être comptée dans le quota."
            ) from None
        if _species_not_found(response):
            return Identification(identified_at=datetime.now(UTC), species=[])
        if response.status_code in (401, 403):
            raise PlantNetError(
                "Pl@ntNet refuse la clé. Vérifiez-la sur my.plantnet.org, avec les éventuelles"
                " restrictions d'accès, puis saisissez-la de nouveau."
            )
        if response.status_code == 429:
            raise PlantNetError("Quota Pl@ntNet atteint. Réessayez demain.")
        if response.status_code != 200:
            raise PlantNetError(f"Pl@ntNet a répondu par une erreur ({response.status_code}).")
        try:
            found = _Response.model_validate_json(response.content)
        except ValidationError:
            raise PlantNetError("Pl@ntNet a répondu dans un format inattendu.") from None
        return Identification(
            identified_at=datetime.now(UTC),
            species=[
                IdentifiedSpecies(
                    name=next(iter(result.species.common_names), None),
                    latin_name=result.species.latin_name,
                    score=result.score,
                )
                for result in found.results[:MAX_SPECIES]
            ],
            remaining_requests=found.remaining,
        )
