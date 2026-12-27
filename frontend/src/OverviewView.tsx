import { type ReactNode, useEffect, useState } from "react";
import {
  getOverview,
  type Overview,
  type Project,
  replay,
  type RenderOverview,
  type ResultOverview,
} from "./api";
import {
  formatNumber,
  horizonLabel,
  isPending,
  RENDER_STATUS_LABELS,
  renderTitle,
} from "./labels";
import { showResults, StepHead } from "./layout";
import {
  type Freshness,
  freshness,
  needsReplay,
  REPLACED,
  renderFreshness,
  renderProblems,
} from "./overviewData";
import { POLL_MS } from "./RenderView";

const formatDate = (date: string) => new Date(date).toLocaleString("fr-FR");

/** Point d'entrée à la réouverture : ce qui existe, d'où ça vient, et si c'est encore à jour. */
export function OverviewView({ project }: { project: Project }) {
  const [overview, setOverview] = useState<Overview>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    getOverview(project.id, controller.signal)
      .then(setOverview)
      .catch((cause: Error) => {
        if (!controller.signal.aborted) setError(cause.message);
      });
    return () => controller.abort();
  }, [project.id]);

  const pending = overview?.renders.some(isPending) ?? false;
  useEffect(() => {
    if (!pending || busy) return;
    const controller = new AbortController();
    const timer = setInterval(() => {
      getOverview(project.id, controller.signal)
        .then((next) => {
          setOverview(next);
          setError("");
        })
        .catch((cause: Error) => {
          if (!controller.signal.aborted) setError(cause.message);
        });
    }, POLL_MS);
    return () => {
      clearInterval(timer);
      controller.abort();
    };
  }, [pending, busy, project.id]);

  async function run() {
    setBusy(true);
    setError("");
    try {
      setOverview(await replay(project.id));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
      showResults();
    }
  }

  const { parcel } = project.plan!;
  const base = `#/projects/${project.id}`;
  const [latest, ...older] = overview?.simulations ?? [];
  const hasResults = latest !== undefined || (overview?.scenarios.length ?? 0) > 0;
  const outdated = overview !== undefined && needsReplay(overview);

  function status(): string {
    if (busy) return "Calcul en cours…";
    if (pending) return "Les scènes 3D se préparent…";
    if (!hasResults) return "";
    return outdated ? "Certains résultats sont à refaire." : "Tous les résultats sont à jour";
  }

  return (
    <section>
      <StepHead title="Synthèse">
        « Tout recalculer », en bas de page, relance la simulation, les scénarios et les scènes 3D
        sur le jardin actuel, avec les mêmes réglages. Les anciennes simulations et scènes sont
        conservées.
      </StepHead>
      <p>
        {count(parcel.zones.length, "zone")}, {count(parcel.watercourses.length, "ruisseau", "x")},{" "}
        {count(project.inventory.plants.length, "plante")}. Révision {project.revision} du jardin,
        modifié le {formatDate(project.updated_at)}.
      </p>
      {error && <p role="alert">{error}</p>}
      {!overview && !error && <p>Chargement…</p>}
      {overview && (
        <>
          <p role="status" className={outdated ? "outdated" : undefined}>
            {status()}
          </p>

          <h3>Évolution</h3>
          {latest ? (
            <Results>
              <ResultRow title={<a href={`${base}/simulation`}>Dernière simulation</a>} result={latest} />
            </Results>
          ) : (
            <p>
              Aucune simulation. <a href={`${base}/simulation`}>Lancer la première</a>.
            </p>
          )}
          {older.length > 0 && (
            <details>
              <summary>Simulations précédentes ({older.length})</summary>
              <Results>
                {older.map((result) => (
                  <ResultRow
                    key={result.simulation_id}
                    title={formatDate(result.created_at)}
                    result={result}
                    replaced
                  />
                ))}
              </Results>
            </details>
          )}

          <h3>Scénarios ({overview.scenarios.length})</h3>
          {overview.scenarios.length > 0 ? (
            <Results>
              {overview.scenarios.map(({ scenario_id, name, variant }) => (
                <ResultRow
                  key={scenario_id}
                  title={<a href={`${base}/scenarios`}>{name}</a>}
                  result={variant}
                />
              ))}
            </Results>
          ) : (
            <p>
              Aucun scénario. <a href={`${base}/scenarios`}>Comparer une variante</a>.
            </p>
          )}

          <h3>Scènes 3D ({overview.renders.length})</h3>
          {overview.renders.length > 0 ? (
            <Renders renders={overview.renders} base={base} />
          ) : (
            <p>
              Aucune scène. <a href={`${base}/renders`}>Générer la première</a>.
            </p>
          )}
          <p className="hint">
            Versions installées : application {overview.versions.api}, moteur{" "}
            {overview.versions.engine}, générateur 3D {overview.versions.generator}, modèles 3D{" "}
            {overview.versions.asset_catalog}.
          </p>
          <div className="toolbar">
            <button
              type="button"
              className={outdated ? "primary" : undefined}
              disabled={busy || pending || !hasResults}
              onClick={run}
            >
              {busy ? "Calcul en cours…" : "Tout recalculer"}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

const count = (value: number, noun: string, plural = "s") =>
  `${value} ${noun}${value > 1 ? plural : ""}`;

function FreshnessCell({ state, label }: Freshness) {
  return <td className={state}>{label}</td>;
}

function Results({ children }: { children: ReactNode }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">Calcul</th>
            <th scope="col">État</th>
            <th scope="col">Horizon</th>
            <th scope="col">Surface couverte</th>
            <th scope="col">Hauteur maximale</th>
            <th scope="col">Alertes</th>
            <th scope="col">Origine</th>
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

interface ResultRowProps {
  title: ReactNode;
  result: ResultOverview;
  replaced?: boolean;
}

function ResultRow({ title, result, replaced }: ResultRowProps) {
  const { metrics } = result;
  return (
    <tr>
      <th scope="row">{title}</th>
      <FreshnessCell {...(replaced ? REPLACED : freshness(result.changes))} />
      <td>{horizonLabel(result.horizon_years)}</td>
      <td>{formatNumber(metrics.covered_area_m2)} m²</td>
      <td>{formatNumber(metrics.max_height_m)} m</td>
      <td>{result.alert_count}</td>
      <td>
        <small>
          {formatDate(result.created_at)}, révision {result.input_revision}, moteur{" "}
          {result.engine_version}
        </small>
      </td>
    </tr>
  );
}

function Renders({ renders, base }: { renders: RenderOverview[]; base: string }) {
  const states = renderFreshness(renders);
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">Scène</th>
            <th scope="col">Statut</th>
            <th scope="col">État</th>
            <th scope="col">Source</th>
            <th scope="col">Origine</th>
          </tr>
        </thead>
        <tbody>
          {renders.map((render, index) => {
            const problems = renderProblems(render);
            return (
              <tr key={render.render_id}>
                <th scope="row">
                  <a href={`${base}/renders/${render.render_id}`}>{renderTitle(render)}</a>
                </th>
                <td>
                  {RENDER_STATUS_LABELS[render.status]}
                  {problems.map((problem) => (
                    <div key={problem} className="outdated">
                      {problem}
                    </div>
                  ))}
                </td>
                <FreshnessCell {...states[index]!} />
                <td title={`Simulation ${render.source_simulation_id}`}>
                  {SOURCE_LABELS[render.source]}
                </td>
                <td>
                  <small>
                    {formatDate(render.created_at)}, révision {render.input_revision}, moteur{" "}
                    {render.engine_version}
                    {render.generator_version &&
                      `, générateur ${render.generator_version}, modèles ${render.asset_catalog_version}`}
                  </small>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

const SOURCE_LABELS: Record<RenderOverview["source"], string> = {
  current: "Calcul actuel",
  superseded: "Calcul remplacé depuis",
  missing: "Introuvable",
};
