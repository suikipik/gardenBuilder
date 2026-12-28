"""Relevés du terrain, pour les traiter avec Claude Code.

    uv run python -m tools.observations              les relevés à traiter
    uv run python -m tools.observations --all        tous les relevés
    uv run python -m tools.observations --done ID…   les marque comme traités

Ce texte part dans la conversation avec Claude : la position y est en mètres sur le plan, jamais
en latitude et longitude.
"""

import argparse
import os
from pathlib import Path

from app.main import DEFAULT_DATA_DIR
from app.observations import ObservationStore, describe
from app.store import Store


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Relevés du terrain")
    parser.add_argument("--all", action="store_true", help="aussi les relevés déjà traités")
    parser.add_argument("--done", nargs="+", metavar="ID", help="marque ces relevés comme traités")
    options = parser.parse_args(arguments)

    data_dir = Path(os.environ.get("GARDEN_DATA_DIR") or DEFAULT_DATA_DIR)
    store = Store(data_dir)
    observations = ObservationStore(store, data_dir)
    found = [(project, item) for project in store.list() for item in observations.list(project.id)]

    if options.done:
        by_id = {item.observation_id: item for _, item in found}
        if unknown := [key for key in options.done if key not in by_id]:
            parser.error(f"relevé inconnu : {', '.join(unknown)}")
        for key in options.done:
            observations.set_processed(by_id[key].project_id, key, processed=True)
        print(f"{len(options.done)} relevé(s) marqué(s) comme traité(s).")
        return

    shown = [(project, item) for project, item in found if options.all or item.to_process]
    if not shown:
        print("Aucun relevé à traiter.")
    garden = georeference = None
    for project, item in shown:
        if garden is None or project.id != garden.id:
            garden = store.get(project.id)
            georeference = store.georeference(project.id)
            print(f"\n{project.name} ({project.id})")
        print(describe(item, observations, georeference, garden))


if __name__ == "__main__":
    main()
