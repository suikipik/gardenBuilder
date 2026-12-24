import { useEffect, useState } from "react";
import {
  createSimulation,
  getLatestSimulation,
  type HorizonState,
  listSpecies,
  type Project,
  type Simulation,
  type SimulationParameters,
  type Species,
} from "./api";
import { describeAlert, formatNumber, horizonLabel, SUNS } from "./labels";
import { crownBounds, PlanView } from "./PlanView";

const share = (part: number, total: number) =>
  `${formatNumber(part)}\u00a0m² (${formatNumber((100 * part) / total, 0)}\u00a0%)`;

const usesSun = (simulation: Simulation | null, sun: SimulationParameters) =>
  simulation?.parameters.sun_azimuth_deg === sun.sun_azimuth_deg &&
  simulation.parameters.sun_elevation_deg === sun.sun_elevation_deg;

const METRICS: [string, (metrics: HorizonState["metrics"]) => string][] = [
  ["Surface couverte", (m) => share(m.covered_area_m2, m.parcel_area_m2)],
  ["Ombre indicative", (m) => share(m.shaded_area_m2, m.parcel_area_m2)],
  ["Hauteur moyenne", (m) => `${formatNumber(m.mean_height_m)} m`],
  ["Hauteur maximale", (m) => `${formatNumber(m.max_height_m)} m`],
  ["Couronnes qui se recouvrent (paires)", (m) => String(m.conflict_count)],
];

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
        setSun(Math.max(0, SUNS.findIndex((option) => usesSun(latest, option))));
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
        <label>
          Soleil
          <select
            value={sun}
            disabled={busy || !hasPlants}
            onChange={(event) => setSun(Number(event.target.value))}
          >
            {SUNS.map(({ label }, index) => (
              <option key={label} value={index}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <button type="button" className="primary" disabled={busy || !hasPlants} onClick={run}>
          Lancer la simulation
        </button>
        <span role="status">
          {busy
            ? "Calcul ou chargement en cours…"
            : outdated
              ? "Le jardin a changé depuis ce calcul : relancez la simulation."
              : simulation &&
                (usesSun(simulation, SUNS[sun]!)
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
  const plantsAt = ({ plants }: HorizonState) =>
    inventory.plants.map((plant, index) => ({
      ...plant,
      ...plants[index]!,
      kind: catalog.find(({ id }) => id === plant.species_id)?.kind ?? ("tree" as const),
    }));
  const plants = plantsAt(state);
  const nameOf = (id: string) => {
    const index = inventory.plants.findIndex((plant) => plant.id === id);
    return `${index + 1}. ${inventory.plants[index]?.name}`;
  };
  const current = (years: number) => (years === state.horizon_years ? "current" : undefined);

  return (
    <>
      <div className="toolbar" role="group" aria-label="Horizon">
        {states.map(({ horizon_years: years }) => (
          <button
            key={years}
            type="button"
            aria-pressed={years === state.horizon_years}
            onClick={() => onHorizon(years)}
          >
            {horizonLabel(years)}
          </button>
        ))}
      </div>
      <div className="settings">
        <PlanView
          parcel={parcel}
          plants={plants}
          frame={states.flatMap(plantsAt).flatMap(crownBounds)}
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
                {METRICS.map(([label, format]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    {states.map(({ horizon_years: years, metrics }) => (
                      <td key={years} className={current(years)}>
                        {format(metrics)}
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
