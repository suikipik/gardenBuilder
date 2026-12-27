import { lazy, Suspense, useEffect, useState } from "react";
import {
  createRender,
  getLatestSimulation,
  listRenders,
  listScenarios,
  type Project,
  type Render,
  retryRender,
  type Simulation,
} from "./api";
import {
  formatNumber,
  horizonLabel,
  isPending,
  REFERENCE,
  RENDER_STATUS_LABELS as STATUS_LABELS,
  renderTitle,
} from "./labels";
import { EditPanel, showResults, StepHead } from "./layout";

// Three.js n'est téléchargé que pour afficher une scène.
const SceneViewer = lazy(() => import("./SceneViewer"));

const titleOf = ({ spec }: Render) => renderTitle({ ...spec, animated: Boolean(spec.growth) });

/** Choix « animation » dans la liste des horizons. */
const GROWTH = -1;

export const POLL_MS = 700;

interface Source {
  label: string;
  simulation: Simulation;
}

interface Props {
  project: Project;
  /** Rendu à ouvrir ; le dernier par défaut. */
  renderId?: string;
}

export function RenderView({ project, renderId }: Props) {
  const [sources, setSources] = useState<Source[]>();
  const [renders, setRenders] = useState<Render[]>([]);
  const [sourceId, setSourceId] = useState("");
  const [horizon, setHorizon] = useState(5);
  const [selectedId, setSelectedId] = useState(renderId);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  /** Choix de l'utilisateur ; sinon la saisie est ouverte tant qu'il n'y a aucun rendu. */
  const [editing, setEditing] = useState<boolean>();

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    Promise.all([
      getLatestSimulation(project.id, signal),
      listScenarios(project.id, signal),
      listRenders(project.id, signal),
    ])
      .then(([latest, scenarios, saved]) => {
        const available = [
          ...(latest ? [{ label: REFERENCE, simulation: latest }] : []),
          ...scenarios.map(({ name, variant }) => ({
            label: `Scénario : ${name}`,
            simulation: variant,
          })),
        ];
        setSources(available);
        setSourceId(available[0]?.simulation.simulation_id ?? "");
        setRenders(saved);
        setSelectedId((current) => current ?? saved.at(-1)?.render_id);
      })
      .catch((cause: Error) => {
        if (!signal.aborted) setError(cause.message);
      });
    return () => controller.abort();
  }, [project.id]);

  // Suit l'avancement tant qu'un rendu n'est pas terminé, même après une erreur passagère.
  const pending = renders.some(isPending);
  useEffect(() => {
    if (!pending) return;
    const controller = new AbortController();
    const timer = setInterval(() => {
      listRenders(project.id, controller.signal)
        .then((next) => {
          setRenders(next);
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
  }, [pending, project.id]);

  async function submit(request: Promise<Render>) {
    setBusy(true);
    setError("");
    try {
      const queued = await request;
      setRenders((current) => [
        ...current.filter(({ render_id }) => render_id !== queued.render_id),
        queued,
      ]);
      setSelectedId(queued.render_id);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
      showResults();
    }
  }

  const source = sources?.find(({ simulation }) => simulation.simulation_id === sourceId);
  const animated = horizon === GROWTH;
  const lastHorizon = source?.simulation.states.at(-1)?.horizon_years ?? 0;
  const selected = renders.find(({ render_id }) => render_id === selectedId);

  return (
    <section>
      <StepHead title="Scène 3D">
        Choisissez un futur déjà calculé et un horizon. La scène est fabriquée en arrière-plan, puis
        reste consultable ici.
      </StepHead>
      {error && <p role="alert">{error}</p>}
      {!sources && !error && <p>Chargement…</p>}
      {sources?.length === 0 && (
        <p className="next-step">
          <a href={`#/projects/${project.id}/simulation`}>Lancez d'abord une simulation</a> : la 3D
          montre un état calculé.
        </p>
      )}
      {source && source.simulation.input_revision !== project.revision && (
        <p className="outdated">
          Le jardin a changé depuis le calcul « {source.label} » : relancez-le à l'étape{" "}
          {source.label === REFERENCE ? "Évolution" : "Scénarios"} pour une scène à jour.
        </p>
      )}
      {renders.length > 0 && (
        <div className="reading">
          {selected ? (
            <SelectedRender
              key={selected.render_id}
              render={selected}
              busy={busy}
              onRetry={() => submit(retryRender(selected))}
            />
          ) : (
            <p>Choisissez un rendu dans la liste.</p>
          )}
          <div>
            <h3>Rendus ({renders.length})</h3>
            <ul className="inventory renders">
              {renders.toReversed().map((render) => (
                <li key={render.render_id}>
                  <button
                    type="button"
                    aria-pressed={render === selected}
                    onClick={() => setSelectedId(render.render_id)}
                  >
                    {titleOf(render)}
                  </button>
                  <span>{STATUS_LABELS[render.status]}</span>
                  <small>{new Date(render.created_at).toLocaleString("fr-FR")}</small>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
      {source && (
        <EditPanel
          title="Générer une scène"
          open={editing ?? renders.length === 0}
          onOpen={setEditing}
        >
          <div className="toolbar">
            <label>
              Futur à représenter
              <select value={sourceId} onChange={(event) => setSourceId(event.target.value)}>
                {sources!.map(({ label, simulation }) => (
                  <option key={simulation.simulation_id} value={simulation.simulation_id}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Horizon
              <select value={animated ? GROWTH : horizon} onChange={(event) => setHorizon(Number(event.target.value))}>
                {source.simulation.states.map(({ horizon_years: years }) => (
                  <option key={years} value={years}>
                    {horizonLabel(years)}
                  </option>
                ))}
                <option value={GROWTH} disabled={!source.simulation.growth}>
                  Croissance animée, sur {lastHorizon} ans
                </option>
              </select>
            </label>
            <button
              type="button"
              className="primary"
              disabled={busy || (animated && !source.simulation.growth)}
              onClick={() =>
                submit(
                  createRender(project.id, sourceId, animated ? lastHorizon : horizon, animated),
                )
              }
            >
              Générer la scène 3D
            </button>
          </div>
          {!source.simulation.growth && (
            <p className="hint">
              Ce calcul est trop ancien pour montrer la croissance animée : relancez-le à l'étape{" "}
              {source.label === REFERENCE ? "Évolution" : "Scénarios"}.
            </p>
          )}
        </EditPanel>
      )}
    </section>
  );
}

interface SelectedProps {
  render: Render;
  busy: boolean;
  onRetry: () => void;
}

function SelectedRender({ render, busy, onRetry }: SelectedProps) {
  const { spec, manifest } = render;
  // Le suivi remplace l'objet à chaque lecture ; un rendu terminé, lui, ne change plus.
  const [completed, setCompleted] = useState<Render>();
  if (render.status === "completed" && !completed) setCompleted(render);
  const scene = manifest?.artifacts.find(({ type }) => type === "scene");

  return (
    <section aria-label="Rendu sélectionné">
      <h3>{titleOf(render)}</h3>
      {isPending(render) && (
        <p role="status">{STATUS_LABELS[render.status]} : la scène se prépare…</p>
      )}
      {render.status === "failed" && (
        <>
          <p role="alert">
            {manifest?.error?.message} (code {manifest?.error?.code})
          </p>
          <button type="button" disabled={busy} onClick={onRetry}>
            Relancer ce rendu
          </button>
        </>
      )}
      {completed && (
        <Suspense fallback={<p>Chargement du viewer…</p>}>
          <SceneViewer render={completed} />
        </Suspense>
      )}
      {manifest && (
        <details>
          <summary>Origine du rendu</summary>
          <ul>
            <li>
              Rendu {render.render_id}, simulation {spec.source_simulation_id}.
            </li>
            <li>
              Révision {spec.input_revision} du jardin, moteur {spec.engine_version}, générateur{" "}
              {manifest.generator_version}, modèles {manifest.asset_catalog_version}.
            </li>
            {scene && <li>Fichier GLB de {formatNumber(scene.size_bytes / 1000)} ko.</li>}
          </ul>
        </details>
      )}
    </section>
  );
}
