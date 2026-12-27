import { useEffect, useState } from "react";
import {
  createSimulation,
  getLatestSimulation,
  listSpecies,
  type Project,
  type Simulation,
  type Species,
} from "./api";
import { describeAlert, formatNumber, horizonLabel, SUNS } from "./labels";
import { crownBounds, PlanView } from "./PlanView";
import { FlatShadowHint, HorizonPicker, SunSelect } from "./simulationControls";
import { formatMetric, METRICS, plantNamer, plantsAt, sunIndex, usesSun } from "./simulationData";

/** Lecture seule : montre l'état calculé par l'API, avec les entrées utilisées à ce moment-là. */
export function SimulationView({ project }: { project: Project }) {
  const [catalog, setCatalog] = useState<Species[]>([]);
  const [simulation, setSimulation] = useState<Simulation | null>(null);
  const [sun, setSun] = useState(0);
  const [horizon, setHorizon] = useState(5);
  const [highlightedId, setHighlightedId] = useState<string>();
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([listSpecies(controller.signal), getLatestSimulation(project.id, controller.signal)])
      .then(([species, latest]) => {
        setCatalog(species);
        setSimulation(latest);
        setSun(sunIndex(latest?.parameters));
        setBusy(false);
      })
      .catch((cause: Error) => {
        if (controller.signal.aborted) return;
        setError(cause.message);
        setBusy(false);
      });
    return () => controller.abort();
  }, [project.id]);

  async function run() {
    setBusy(true);
    setError("");
    try {
      const { sun_azimuth_deg, sun_elevation_deg } = SUNS[sun]!;
      setSimulation(await createSimulation(project.id, { sun_azimuth_deg, sun_elevation_deg }));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const hasPlants = project.inventory.plants.length > 0;
  const outdated = simulation !== null && simulation.input_revision !== project.revision;

  return (
    <section>
      <h2>Évolution</h2>
      <p className="hint">
        Le calcul part du plan et des plantes enregistrés, et estime le jardin dans 1, 5 et 10 ans.
      </p>
      {!hasPlants && (
        <p className="next-step">
          <a href={`#/projects/${project.id}/plants`}>Placez puis enregistrez au moins une plante</a>{" "}
          pour lancer le calcul.
        </p>
      )}
      <div className="toolbar">
        <SunSelect value={sun} disabled={busy || !hasPlants} onChange={setSun} />
        <button type="button" className="primary" disabled={busy || !hasPlants} onClick={run}>
          Lancer la simulation
        </button>
        <span role="status">
          {busy
            ? "Calcul ou chargement en cours…"
            : outdated
              ? "Le jardin a changé depuis ce calcul : relancez la simulation."
              : simulation &&
                (usesSun(simulation.parameters, SUNS[sun]!)
                  ? "Simulation à jour"
                  : "Soleil modifié : relancez la simulation.")}
        </span>
      </div>
      {error && <p role="alert">{error}</p>}
      {simulation && catalog.length > 0 && (
        <Results
          simulation={simulation}
          catalog={catalog}
          horizon={horizon}
          onHorizon={setHorizon}
          highlightedId={highlightedId}
          onHighlight={setHighlightedId}
        />
      )}
    </section>
  );
}

interface ResultsProps {
  simulation: Simulation;
  catalog: Species[];
  horizon: number;
  onHorizon: (years: number) => void;
  highlightedId?: string;
  onHighlight: (id?: string) => void;
}

function Results({
  simulation,
  catalog,
  horizon,
  onHorizon,
  highlightedId,
  onHighlight,
}: ResultsProps) {
  const { states, parcel, inventory, parameters } = simulation;
  const state = states.find(({ horizon_years }) => horizon_years === horizon) ?? states[0]!;
  const plants = plantsAt(simulation, state, catalog);
  const nameOf = plantNamer(simulation);
  const current = (years: number) => (years === state.horizon_years ? "current" : undefined);

  return (
    <>
      <FlatShadowHint parcel={parcel} />
      <HorizonPicker states={states} value={state.horizon_years} onChange={onHorizon} />
      <div className="settings">
        <PlanView
          parcel={parcel}
          plants={plants}
          frame={states.flatMap((each) => plantsAt(simulation, each, catalog)).flatMap(crownBounds)}
          highlightedIds={[highlightedId]}
          focusParcel
          onHover={onHighlight}
        />
        <div>
          <h3>Comparaison</h3>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Mesure</th>
                  {states.map(({ horizon_years: years }) => (
                    <th key={years} scope="col" className={current(years)}>
                      {horizonLabel(years)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {METRICS.map((metric) => (
                  <tr key={metric.label}>
                    <th scope="row">{metric.label}</th>
                    {states.map(({ horizon_years: years, metrics }) => (
                      <td key={years} className={current(years)}>
                        {formatMetric(metric, metrics)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h3>
            Alertes, {horizonLabel(state.horizon_years)} ({state.alerts.length})
          </h3>
          {state.alerts.length === 0 && <p>Aucune alerte à cet horizon.</p>}
          <ul className="alerts">
            {state.alerts.map((alert) => (
              <li key={`${alert.code} ${alert.plant_ids.join(" ")}`} className={alert.severity}>
                {alert.severity === "warning" ? "Attention : " : "Info : "}
                {describeAlert(alert, nameOf)}
              </li>
            ))}
          </ul>
          <h3>Plantes, {horizonLabel(state.horizon_years)}</h3>
          <ul className="inventory">
            {plants.map((plant, index) => (
              <li
                key={plant.id}
                className={plant.id === highlightedId ? "highlighted" : undefined}
                onPointerEnter={() => onHighlight(plant.id)}
                onPointerLeave={() => onHighlight()}
              >
                <span className={`badge ${plant.kind}`}>{index + 1}</span>
                {plant.name}{" "}
                <small>
                  {formatNumber(plant.height_m)} m de haut, couronne{" "}
                  {formatNumber(plant.crown_diameter_m)} m
                </small>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <details>
        <summary>Hypothèses du calcul</summary>
        <ul>
          <li>
            Résultats indicatifs, pas une prédiction : sol, eau, climat, taille et concurrence entre
            plantes sont ignorés.
          </li>
          <li>
            Chaque année, une plante comble une part fixe de l'écart avec la taille adulte de son
            espèce. Si elle la dépasse déjà, elle garde sa taille.
          </li>
          <li>
            Ombre d'un soleil fixe : direction {formatNumber(parameters.sun_azimuth_deg, 0)}° depuis
            le nord, {formatNumber(parameters.sun_elevation_deg, 0)}° au-dessus de l'horizon,
            terrain plat.
          </li>
          <li>
            Les surfaces ne comptent que ce qui est dans la parcelle. Les zones dessinées, comme un
            boisement, ne poussent pas et ne font pas d'ombre.
          </li>
          <li>
            Moteur {simulation.engine_version}, révision {simulation.input_revision} du jardin,
            calcul du {new Date(simulation.created_at).toLocaleString("fr-FR")}.
          </li>
        </ul>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Espèce présente</th>
                <th scope="col">Hauteur adulte</th>
                <th scope="col">Couronne adulte</th>
                <th scope="col">Écart comblé par an</th>
              </tr>
            </thead>
            <tbody>
              {catalog
                .filter(({ id }) => inventory.plants.some((plant) => plant.species_id === id))
                .map((species) => (
                  <tr key={species.id}>
                    <th scope="row">{species.name}</th>
                    <td>{formatNumber(species.mature_height_m)} m</td>
                    <td>{formatNumber(species.mature_crown_diameter_m)} m</td>
                    <td>{formatNumber(species.growth_rate_per_year * 100, 0)} %</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
