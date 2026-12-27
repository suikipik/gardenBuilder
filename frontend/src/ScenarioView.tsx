import { useEffect, useState } from "react";
import {
  listScenarios,
  listSpecies,
  photoUrl,
  type Project,
  saveScenario,
  type Scenario,
  type Species,
} from "./api";
import { Drawing } from "./Drawing";
import { metersPerPixel, type Point, toMeters, toPixels } from "./geometry";
import { within } from "./InventoryEditor";
import { describeAlert, horizonLabel, SUNS } from "./labels";
import { EditPanel, showResults, StepHead } from "./layout";
import { PhotoCanvas } from "./PhotoCanvas";
import { crownBounds, PlanView } from "./PlanView";
import { FlatShadowHint, HorizonPicker, SunSelect } from "./simulationControls";
import {
  formatDifference,
  formatMetric,
  METRICS,
  newAlerts,
  plantingSize,
  plantNamer,
  plantsAt,
  sunIndex,
} from "./simulationData";
import { SpeciesOptions } from "./SpeciesOptions";

/** Scénario en cours d'édition. Placé en pixels : il suit la photo si l'échelle est corrigée. */
interface Draft {
  /** Absent tant que le scénario n'a pas été calculé une première fois. */
  scenarioId?: string;
  candidateId: string;
  name: string;
  speciesId: string;
  point?: Point;
  height: string;
  crown: string;
  sun: number;
}

function sizeOf(species: Species) {
  const { height, crown } = plantingSize(species);
  return { speciesId: species.id, height: String(height), crown: String(crown) };
}

const blankDraft = (species: Species, rank: number): Draft => ({
  candidateId: `candidate-${crypto.randomUUID()}`,
  name: `Scénario ${rank}`,
  ...sizeOf(species),
  sun: 0,
});

const toDraft = (
  { scenario_id, name, candidate, parameters }: Scenario,
  project: Project,
): Draft => ({
  scenarioId: scenario_id,
  candidateId: candidate.id,
  name,
  speciesId: candidate.species_id,
  point: toPixels(candidate.position_m, project.plan!.calibration),
  height: String(candidate.height_m),
  crown: String(candidate.crown_diameter_m),
  sun: sunIndex(parameters),
});

/** Renvoie ce qui manque au scénario, ou une chaîne vide s'il peut être calculé. */
function problem(draft: Draft): string {
  if (!draft.name.trim()) return "Donnez un nom au scénario.";
  if (!draft.point) return "Cliquez sur la photo pour placer la plante candidate.";
  if (!within(draft.height, 80)) return "Indiquez une hauteur entre 0 et 80 m.";
  if (!within(draft.crown, 60)) return "Indiquez une couronne entre 0 et 60 m.";
  return "";
}

interface Props {
  project: Project;
  /** Reste monté hors de son étape, sans rien afficher : la saisie en cours est conservée. */
  active: boolean;
}

export function ScenarioView({ project, active }: Props) {
  const [catalog, setCatalog] = useState<Species[]>([]);
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [draft, setDraft] = useState<Draft>();
  const [dirty, setDirty] = useState(false);
  const [horizon, setHorizon] = useState(5);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  /** Choix de l'utilisateur ; sinon la saisie est ouverte pour un scénario jamais calculé. */
  const [editing, setEditing] = useState<boolean>();

  const hasPlants = project.inventory.plants.length > 0;

  // Relit les scénarios quand le jardin change : un recalibrage déplace les candidates.
  useEffect(() => {
    if (!active || !hasPlants) return;
    const controller = new AbortController();
    setBusy(true);
    setError("");
    Promise.all([listSpecies(controller.signal), listScenarios(project.id, controller.signal)])
      .then(([species, saved]) => {
        const last = saved.at(-1);
        setCatalog(species);
        setScenarios(saved);
        setDraft(
          (current) => current ?? (last ? toDraft(last, project) : blankDraft(species[0]!, 1)),
        );
        setBusy(false);
      })
      .catch((cause: Error) => {
        if (controller.signal.aborted) return;
        setError(cause.message);
        setBusy(false);
      });
    return () => controller.abort();
    // `project` ne change qu'avec sa révision.
  }, [active, hasPlants, project.id, project.revision]);

  if (!active) return null;
  if (!hasPlants) {
    return (
      <section>
        <h2>Scénarios</h2>
        <p className="next-step">
          <a href={`#/projects/${project.id}/plants`}>Placez puis enregistrez au moins une plante</a>{" "}
          pour avoir un jardin de référence.
        </p>
      </section>
    );
  }

  const scenario = scenarios.find(({ scenario_id }) => scenario_id === draft?.scenarioId);
  const outdated = scenario !== undefined && scenario.reference.input_revision !== project.revision;
  const issue = draft ? problem(draft) : "";

  function open(next: Draft) {
    setDraft(next);
    setDirty(false);
    setEditing(undefined);
    setError("");
  }

  function update(change: Partial<Draft>) {
    setDraft((current) => current && { ...current, ...change });
    setDirty(true);
    setError("");
  }

  function cancel() {
    const saved = scenario ?? scenarios.at(-1);
    open(saved ? toDraft(saved, project) : blankDraft(catalog[0]!, 1));
  }

  async function run() {
    if (!draft?.point) return;
    setBusy(true);
    setError("");
    const { sun_azimuth_deg, sun_elevation_deg } = SUNS[draft.sun]!;
    try {
      const saved = await saveScenario(
        project.id,
        {
          name: draft.name.trim(),
          candidate: {
            id: draft.candidateId,
            species_id: draft.speciesId,
            name: `Candidate : ${catalog.find(({ id }) => id === draft.speciesId)!.name}`,
            position_m: toMeters(draft.point, project.plan!.calibration),
            height_m: Number(draft.height),
            crown_diameter_m: Number(draft.crown),
            // L'espèce est choisie, pas identifiée.
            confidence: 1,
            source: "manual",
          },
          parameters: { sun_azimuth_deg, sun_elevation_deg },
        },
        draft.scenarioId,
      );
      setScenarios((current) =>
        draft.scenarioId
          ? current.map((each) => (each.scenario_id === saved.scenario_id ? saved : each))
          : [...current, saved],
      );
      open(toDraft(saved, project));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
      showResults();
    }
  }

  function status(): string {
    if (busy) return "Calcul ou chargement en cours…";
    if (issue) return issue;
    if (!scenario) return "Scénario prêt à être calculé.";
    if (dirty) return "Scénario modifié : relancez le calcul.";
    if (outdated) return "Scénario à relancer";
    return "Scénario à jour";
  }

  return (
    <section>
      <StepHead title="Scénarios">
        Ajoutez une plante candidate dans une copie du jardin et comparez les deux évolutions. Votre
        jardin enregistré n'est jamais modifié.
      </StepHead>
      {error && <p role="alert">{error}</p>}
      {!draft && !error && <p>Chargement…</p>}
      {draft && catalog.length > 0 && (
        <>
          <div className="toolbar" role="group" aria-label="Scénarios">
            {scenarios.map((each) => (
              <button
                key={each.scenario_id}
                type="button"
                aria-pressed={each === scenario}
                disabled={busy || (dirty && each !== scenario)}
                onClick={() => each !== scenario && open(toDraft(each, project))}
              >
                {each.name}
              </button>
            ))}
            <button
              type="button"
              aria-pressed={!scenario}
              disabled={busy || (dirty && scenario !== undefined)}
              onClick={() => scenario && open(blankDraft(catalog[0]!, scenarios.length + 1))}
            >
              + Nouveau scénario
            </button>
          </div>
          {outdated && (
            <p className="outdated">Le jardin a changé depuis ce calcul : relancez le scénario.</p>
          )}
          {scenario && (
            <Comparison
              scenario={scenario}
              catalog={catalog}
              horizon={horizon}
              onHorizon={setHorizon}
            />
          )}
          <EditPanel
            title={scenario ? "Modifier le scénario" : "Nouveau scénario"}
            open={editing ?? !scenario}
            onOpen={setEditing}
            disabled={busy}
          >
            <div className="settings">
              <div inert={busy}>
                <CandidateCanvas
                  project={project}
                  draft={draft}
                  catalog={catalog}
                  onMove={(point) => update({ point })}
                />
              </div>
              <div className="card" role="group" aria-label="Plante candidate">
                <label>
                  Nom du scénario
                  <input
                    value={draft.name}
                    maxLength={120}
                    onChange={(event) => update({ name: event.target.value })}
                  />
                </label>
                <label>
                  Espèce candidate
                  <select
                    value={draft.speciesId}
                    onChange={(event) =>
                      update(sizeOf(catalog.find(({ id }) => id === event.target.value)!))
                    }
                  >
                    <SpeciesOptions catalog={catalog} />
                  </select>
                </label>
                <div className="fields">
                  <label>
                    Hauteur à la plantation (m)
                    <input
                      type="number"
                      min="0"
                      max="80"
                      step="any"
                      value={draft.height}
                      onChange={(event) => update({ height: event.target.value })}
                    />
                  </label>
                  <label>
                    Couronne à la plantation (m)
                    <input
                      type="number"
                      min="0"
                      max="60"
                      step="any"
                      value={draft.crown}
                      onChange={(event) => update({ crown: event.target.value })}
                    />
                  </label>
                </div>
                <SunSelect value={draft.sun} onChange={(sun) => update({ sun })} />
              </div>
            </div>
          </EditPanel>
          <div className={dirty || !scenario ? "savebar sticky" : "savebar"}>
            <div className="toolbar">
              <button
                type="button"
                className="primary"
                disabled={busy || issue !== ""}
                onClick={run}
              >
                {scenario ? "Relancer le scénario" : "Calculer le scénario"}
              </button>
              {dirty && (
                <button type="button" disabled={busy} onClick={cancel}>
                  Annuler les modifications
                </button>
              )}
              <span role="status">{status()}</span>
            </div>
          </div>
        </>
      )}
    </section>
  );
}

interface CanvasProps {
  project: Project;
  draft: Draft;
  catalog: Species[];
  onMove: (point: Point) => void;
}

/** Photo avec les plantes en place, fixes, et la candidate que l'on place ou déplace. */
function CandidateCanvas({ project, draft, catalog, onMove }: CanvasProps) {
  const photo = project.photo!;
  const { calibration, parcel } = project.plan!;
  const scale = metersPerPixel(calibration);
  const kindOf = (speciesId: string) => catalog.find(({ id }) => id === speciesId)?.kind ?? "tree";
  const { plants } = project.inventory;
  return (
    <PhotoCanvas
      photo={photo}
      src={photoUrl(project.id, photo)}
      handles={
        draft.point
          ? [{ id: draft.candidateId, point: draft.point, selected: true, label: "Candidate" }]
          : []
      }
      labels={plants.map((plant, index) => ({
        id: plant.id,
        point: toPixels(plant.position_m, calibration),
        text: String(index + 1),
      }))}
      onAdd={onMove}
      onMove={(_, point) => onMove(point)}
    >
      <Drawing
        shapes={[
          {
            id: "boundary",
            className: "boundary",
            points: parcel.boundary.map((point) => toPixels(point, calibration)),
            closed: true,
          },
        ]}
      />
      {plants.map((plant) => {
        const [x, y] = toPixels(plant.position_m, calibration);
        return (
          <circle
            key={plant.id}
            className={`crown ${kindOf(plant.species_id)}`}
            cx={x}
            cy={y}
            r={plant.crown_diameter_m / 2 / scale}
          />
        );
      })}
      {draft.point && (
        <circle
          className={`crown ${kindOf(draft.speciesId)} selected`}
          cx={draft.point[0]}
          cy={draft.point[1]}
          r={Math.max(0, Number(draft.crown)) / 2 / scale}
        />
      )}
    </PhotoCanvas>
  );
}

interface ComparisonProps {
  scenario: Scenario;
  catalog: Species[];
  horizon: number;
  onHorizon: (years: number) => void;
}

function Comparison({ scenario, catalog, horizon, onHorizon }: ComparisonProps) {
  const { reference, variant } = scenario;
  const index = Math.max(
    0,
    reference.states.findIndex(({ horizon_years }) => horizon_years === horizon),
  );
  const referenceState = reference.states[index]!;
  const variantState = variant.states[index]!;
  // La variante contient toutes les plantes : son cadre convient aux deux plans.
  const frame = variant.states
    .flatMap((state) => plantsAt(variant, state, catalog))
    .flatMap(crownBounds);
  const added = newAlerts(referenceState.alerts, variantState.alerts);
  const known = variantState.alerts.length - added.length;
  const nameOf = plantNamer(variant);
  const when = horizonLabel(referenceState.horizon_years);

  return (
    <>
      <h3>Comparaison : {scenario.name}</h3>
      <HorizonPicker
        states={reference.states}
        value={referenceState.horizon_years}
        onChange={onHorizon}
      />
      <div className="settings">
        <section aria-label="Référence">
          <h4>Référence, {when}</h4>
          <PlanView
            parcel={reference.parcel}
            plants={plantsAt(reference, referenceState, catalog)}
            frame={frame}
            focusParcel
          />
        </section>
        <section aria-label="Variante">
          <h4>Variante, {when}</h4>
          <PlanView
            parcel={variant.parcel}
            plants={plantsAt(variant, variantState, catalog)}
            frame={frame}
            highlightedIds={[variant.inventory.plants.at(-1)!.id]}
            focusParcel
          />
        </section>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Mesure, {when}</th>
              <th scope="col">Référence</th>
              <th scope="col">Variante</th>
              <th scope="col">Écart</th>
            </tr>
          </thead>
          <tbody>
            {METRICS.map((metric) => (
              <tr key={metric.label}>
                <th scope="row">{metric.label}</th>
                <td>{formatMetric(metric, referenceState.metrics)}</td>
                <td>{formatMetric(metric, variantState.metrics)}</td>
                <td className="current">
                  {formatDifference(metric, referenceState.metrics, variantState.metrics)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <FlatShadowHint parcel={reference.parcel} />
      <h4>
        Nouvelles alertes, {when} ({added.length})
      </h4>
      {added.length === 0 && <p>La candidate n'ajoute aucune alerte à cet horizon.</p>}
      <ul className="alerts">
        {added.map((alert) => (
          <li key={`${alert.code} ${alert.plant_ids.join(" ")}`} className={alert.severity}>
            {alert.severity === "warning" ? "Attention : " : "Info : "}
            {describeAlert(alert, nameOf)}
          </li>
        ))}
      </ul>
      <p className="hint">
        Alertes déjà présentes dans la référence : {known}. Calcul indicatif du{" "}
        {new Date(reference.created_at).toLocaleString("fr-FR")}, moteur {reference.engine_version},
        révision {reference.input_revision} du jardin. Les hypothèses sont détaillées à l'étape
        3. Évolution.
      </p>
    </>
  );
}
