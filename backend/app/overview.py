"""Synthèse d'un projet : fraîcheur des résultats, liens entre objets et contrôle des fichiers."""

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from app.assets import ASSET_CATALOG_VERSION
from app.models import (
    Change,
    Overview,
    Render,
    RenderOverview,
    ResultOverview,
    ScenarioOverview,
    Simulation,
    Versions,
)
from app.scene import GENERATOR_VERSION
from app.simulation import ENGINE_VERSION
from app.store import Snapshot


def _changes(revision: int, input_revision: int, engine_version: str) -> list[Change]:
    changes: list[Change] = []
    if input_revision != revision:
        changes.append("GARDEN")
    if engine_version != ENGINE_VERSION:
        changes.append("ENGINE")
    return changes


def _result(revision: int, simulation: Simulation) -> ResultOverview:
    last = simulation.states[-1]
    return ResultOverview(
        simulation_id=simulation.simulation_id,
        created_at=simulation.created_at,
        input_revision=simulation.input_revision,
        engine_version=simulation.engine_version,
        changes=_changes(revision, simulation.input_revision, simulation.engine_version),
        horizon_years=last.horizon_years,
        metrics=last.metrics,
        alert_count=len(last.alerts),
    )


def _check_scene(render: Render, directory: Path) -> Literal["ok", "missing", "altered"] | None:
    """Compare les fichiers produits à ce qu'annonce le manifest."""
    if render.manifest is None or not render.manifest.artifacts:
        return None
    for artifact in render.manifest.artifacts:
        try:
            content = (directory / artifact.path).read_bytes()
        except OSError:
            return "missing"
        if hashlib.sha256(content).hexdigest() != artifact.sha256:
            return "altered"
    return "ok"


def build_overview(
    snapshot: Snapshot, render_dir: Callable[[str], Path], api_version: str
) -> Overview:
    revision = snapshot.project.revision
    current = {simulation.simulation_id for simulation in snapshot.simulations[-1:]}
    for scenario in snapshot.scenarios:
        current |= {scenario.reference.simulation_id, scenario.variant.simulation_id}
    known = {simulation.simulation_id for simulation in snapshot.simulations}
    for scenario in snapshot.past_scenarios:
        known |= {scenario.reference.simulation_id, scenario.variant.simulation_id}

    def render_overview(render: Render) -> RenderOverview:
        spec, manifest = render.spec, render.manifest
        source_id = spec.source_simulation_id
        changes = _changes(revision, spec.input_revision, spec.engine_version)
        if manifest and manifest.generator_version != GENERATOR_VERSION:
            changes.append("GENERATOR")
        if manifest and manifest.asset_catalog_version != ASSET_CATALOG_VERSION:
            changes.append("ASSETS")
        return RenderOverview(
            render_id=render.render_id,
            status=render.status,
            created_at=render.created_at,
            scenario_id=spec.scenario_id,
            scenario_name=spec.scenario_name,
            horizon_years=spec.horizon_years,
            animated=spec.growth is not None,
            input_revision=spec.input_revision,
            engine_version=spec.engine_version,
            generator_version=manifest.generator_version if manifest else None,
            asset_catalog_version=manifest.asset_catalog_version if manifest else None,
            changes=changes,
            source_simulation_id=source_id,
            source="current"
            if source_id in current
            else "superseded"
            if source_id in known
            else "missing",
            scene=_check_scene(render, render_dir(render.render_id)),
            error=manifest.error if manifest else None,
        )

    return Overview(
        project_id=snapshot.project.id,
        revision=revision,
        versions=Versions(
            api=api_version,
            engine=ENGINE_VERSION,
            generator=GENERATOR_VERSION,
            asset_catalog=ASSET_CATALOG_VERSION,
        ),
        simulations=[_result(revision, each) for each in reversed(snapshot.simulations)],
        scenarios=[
            ScenarioOverview(
                scenario_id=each.scenario_id,
                name=each.name,
                variant=_result(revision, each.variant),
            )
            for each in reversed(snapshot.scenarios)
        ],
        renders=[render_overview(each) for each in reversed(snapshot.renders)],
    )
