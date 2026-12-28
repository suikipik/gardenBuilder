import { type FormEvent, useEffect, useRef, useState } from "react";
import {
  ApiError,
  type Georeference,
  getGeoreference,
  getProject,
  listSpecies,
  locatePoints,
  type ObservationPosition,
  type Project,
  saveInventory,
  savePlan,
  type Species,
  type Zone,
} from "./api";
import { measurePosition, toPosition } from "./capture";
import { area, type Point, selfIntersects } from "./geometry";
import { GeoreferencePanel } from "./GeoreferencePanel";
import { within } from "./InventoryEditor";
import { formatNumber, letter, ZONE_LABELS } from "./labels";
import { PlanView } from "./PlanView";
import { usePosition } from "./usePosition";
import { useStored } from "./useStored";

type TraceKind = "pond" | "bed" | "woodland" | "tree";

const KINDS: { kind: TraceKind; label: string }[] = [
  { kind: "pond", label: "Mare" },
  { kind: "bed", label: "Massif" },
  { kind: "woodland", label: "Bosquet" },
  { kind: "tree", label: "Arbre" },
];
const labelOf = (kind: TraceKind) => KINDS.find((each) => each.kind === kind)!.label;

/** Contour ou arbre en cours. Son identifiant devient celui de l'objet ajouté au jardin. */
interface Trace {
  id: string;
  kind: TraceKind;
  points: ObservationPosition[];
}

const newTrace = (kind: TraceKind): Trace => ({ id: crypto.randomUUID(), kind, points: [] });

interface Garden {
  project: Project;
  georeference: Georeference | null;
  catalog: Species[];
}

async function loadGarden(id: string): Promise<Garden> {
  const signal = AbortSignal.timeout(15_000);
  const [project, georeference, catalog] = await Promise.all([
    getProject(id, signal),
    getGeoreference(id, signal),
    listSpecies(signal),
  ]);
  return { project, georeference, catalog };
}

const RETRY_MS = 10_000;
/** Au-delà, la personne n'est pas dans le jardin : le plan ne s'étire pas jusqu'à elle. */
const NEARBY_M = 100;

const networkMessage = (cause: unknown) =>
  cause instanceof ApiError ? cause.message : "Le Mac ne répond pas.";

const dots = (points: Point[]) => points.map(([x, y]) => `M${x} ${-y}h0`).join("");

function isNear([x, y]: Point, boundary: Point[]): boolean {
  const xs = boundary.map(([each]) => each);
  const ys = boundary.map(([, each]) => each);
  return (
    x > Math.min(...xs) - NEARBY_M &&
    x < Math.max(...xs) + NEARBY_M &&
    y > Math.min(...ys) - NEARBY_M &&
    y < Math.max(...ys) + NEARBY_M
  );
}

/** Ajoute l'objet au jardin tout juste relu ; un envoi répété ne le duplique pas. */
type Change = (project: Project) => Promise<Project>;

function addZone(zone: Zone, replacedId?: string): Change {
  return (project) => {
    const { calibration, parcel } = project.plan!;
    const id = replacedId ?? zone.id;
    const old = parcel.zones.find((each) => each.id === id);
    if (replacedId && !old) throw new Error("La zone à remplacer n'existe plus.");
    // Une zone remplacée garde ses autres réglages, comme la hauteur d'eau.
    const next = old ? { ...old, polygon: zone.polygon } : zone;
    return savePlan(project.id, {
      calibration,
      parcel: {
        schema_version: "1.0",
        units: "m",
        north_angle_deg: parcel.north_angle_deg,
        boundary: parcel.boundary,
        watercourses: parcel.watercourses,
        zones: old
          ? parcel.zones.map((each) => (each.id === id ? next : each))
          : [...parcel.zones, next],
      },
    });
  };
}

function addTree(
  id: string,
  species: Species,
  position: Point,
  height: number,
  crown: number,
): Change {
  return (project) => {
    const others = project.inventory.plants.filter((plant) => plant.id !== id);
    const rank = others.filter((plant) => plant.species_id === species.id).length + 1;
    return saveInventory(project.id, {
      schema_version: "1.0",
      plants: [
        ...others,
        {
          id,
          species_id: species.id,
          name: `${species.name} ${rank}`,
          position_m: position,
          height_m: height,
          crown_diameter_m: crown,
          confidence: species.latin_name ? 0.75 : 0,
          source: "manual",
        },
      ],
    });
  };
}

interface AddFormProps {
  garden: Garden;
  trace: Trace;
  /** Position de chaque point sur le plan. */
  positions: Point[];
  busy: boolean;
  onAdd: (change: Change) => void;
}

/** Derniers choix avant « Ajouter au plan ». */
function AddForm({ garden, trace, positions, busy, onAdd }: AddFormProps) {
  const { kind } = trace;
  const trees = garden.catalog.filter((species) => species.kind === "tree");
  const [species, setSpecies] = useState(
    () => trees.find(({ id }) => id === "tree-unknown") ?? trees[0]!,
  );
  const [height, setHeight] = useState(String(species.default_height_m));
  const [crown, setCrown] = useState(String(species.default_crown_diameter_m));
  /** Zone à remplacer, ou « new ». Vide tant que la personne n'a pas choisi. */
  const [target, setTarget] = useState("");

  const sameKind = garden.project
    .plan!.parcel.zones.map((zone, index) => ({ ...zone, letter: letter(index) }))
    .filter((zone) => zone.type === kind);
  const crossed = kind !== "tree" && selfIntersects(positions);

  let issue = "";
  if (kind === "tree") {
    if (!within(height, 80)) issue = "Indiquez une hauteur entre 0 et 80 m.";
    else if (!within(crown, 60)) issue = "Indiquez une couronne entre 0 et 60 m.";
  } else if (positions.length < 3) issue = "Il faut au moins 3 points.";
  else if (!crossed && sameKind.length > 0 && !target) issue = "Choisissez : remplacer ou créer.";

  function submit(event: FormEvent) {
    event.preventDefault();
    if (kind === "tree") {
      const id = `plant-${trace.id}`;
      onAdd(addTree(id, species, positions[0]!, Number(height), Number(crown)));
    } else {
      onAdd(
        addZone(
          { id: `zone-${trace.id}`, type: kind, polygon: positions },
          target && target !== "new" ? target : undefined,
        ),
      );
    }
  }

  return (
    <form onSubmit={submit}>
      {kind === "tree" ? (
        <>
          <label>
            Espèce
            <select
              value={species.id}
              onChange={(event) => {
                const next = trees.find(({ id }) => id === event.target.value)!;
                setSpecies(next);
                setHeight(String(next.default_height_m));
                setCrown(String(next.default_crown_diameter_m));
              }}
            >
              {trees.map(({ id, name }) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <div className="fields">
            <label>
              Hauteur (m)
              <input
                type="number"
                min="0"
                max="80"
                step="any"
                value={height}
                onChange={(event) => setHeight(event.target.value)}
              />
            </label>
            <label>
              Diamètre de la couronne (m)
              <input
                type="number"
                min="0"
                max="60"
                step="any"
                value={crown}
                onChange={(event) => setCrown(event.target.value)}
              />
            </label>
          </div>
        </>
      ) : (
        <>
          {positions.length > 2 && <p>Surface du tracé : {formatNumber(area(positions))} m²</p>}
          {crossed && (
            <p role="alert">
              Le contour se croise. Annulez le dernier point, ou continuez si le tour n'est pas fini.
            </p>
          )}
          {sameKind.length > 0 && (
            <label>
              {ZONE_LABELS[kind]} déjà sur le plan
              <select value={target} onChange={(event) => setTarget(event.target.value)}>
                <option value="" disabled>
                  Choisir…
                </option>
                <option value="new">En créer une autre</option>
                {sameKind.map((zone) => (
                  <option key={zone.id} value={zone.id}>
                    Remplacer {zone.letter} ({formatNumber(area(zone.polygon))} m²)
                  </option>
                ))}
              </select>
            </label>
          )}
        </>
      )}
      {issue && <p className="hint">{issue}</p>}
      <p>
        <button
          type="submit"
          className="primary submit"
          disabled={busy || crossed || issue !== ""}
        >
          Ajouter au plan
        </button>
      </p>
    </form>
  );
}

/** Tour d'une mare, d'un massif ou d'un bosquet au GPS, ou position d'un arbre. */
export function TracePage({ projectId }: { projectId: string }) {
  /** Le premier est en cours ; les suivants ont été mis de côté. */
  const [traces, setTraces] = useStored<Trace[]>(`garden-traces|${projectId}`, () => [
    newTrace("pond"),
  ]);
  const [garden, setGarden] = useState<Garden>();
  const [located, setLocated] = useState<{
    id: string;
    points: ObservationPosition[];
    georeference: Georeference;
    positions: Point[];
  }>();
  const [here, setHere] = useState<Point>();
  const [offline, setOffline] = useState("");
  /** Augmente pour relire le jardin, par exemple quand le réseau revient. */
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [measuring, setMeasuring] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const { fix, error: positionError } = usePosition();
  const locating = useRef(false);
  const leaving = useRef<AbortController>(null);

  const trace = traces[0]!;
  const { id: traceId, points } = trace;
  const georeference = garden?.georeference;

  // Quitter la page arrête la mesure en cours.
  useEffect(() => {
    const controller = new AbortController();
    leaving.current = controller;
    // Demande au navigateur de ne pas effacer les points en attente.
    navigator.storage?.persist?.().catch(() => undefined);
    return () => controller.abort();
  }, []);

  useEffect(() => {
    let stale = false;
    loadGarden(projectId)
      .then((loaded) => {
        if (stale) return;
        setGarden(loaded);
        setOffline("");
      })
      .catch((cause) => !stale && setOffline(networkMessage(cause)));
    return () => {
      stale = true;
    };
  }, [projectId, attempt]);

  useEffect(() => {
    if (!offline) return;
    const retry = () => setAttempt((current) => current + 1);
    const timer = setInterval(retry, RETRY_MS);
    window.addEventListener("online", retry);
    return () => {
      clearInterval(timer);
      window.removeEventListener("online", retry);
    };
  }, [offline]);

  // Le Mac convertit les points : le calage n'est pas recopié dans le téléphone.
  useEffect(() => {
    if (!georeference || !points.length) return;
    let stale = false;
    locatePoints(projectId, points)
      .then((positions) => {
        if (!stale) setLocated({ id: traceId, points, georeference, positions });
      })
      .catch((cause) => !stale && setOffline(networkMessage(cause)));
    return () => {
      stale = true;
    };
  }, [projectId, traceId, points, georeference]);

  useEffect(() => {
    const position = toPosition(fix, Date.now());
    // Une conversion à la fois : la mesure suivante corrigera celle-ci.
    if (!georeference || !position || locating.current) return;
    locating.current = true;
    locatePoints(projectId, [position])
      .then(([point]) => setHere(point))
      .catch(() => setHere(undefined))
      .finally(() => {
        locating.current = false;
      });
  }, [projectId, fix, georeference]);

  async function guard(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setDone("");
    try {
      await action();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function measure() {
    setMeasuring(true);
    try {
      return await measurePosition(leaving.current!.signal);
    } finally {
      setMeasuring(false);
    }
  }

  const changeTrace = (change: Partial<Trace>) =>
    setTraces(([current, ...rest]) => [{ ...current!, ...change }, ...rest]);

  const takePoint = () =>
    guard(async () => {
      const point = await measure();
      // Un arbre n'a qu'un point : une nouvelle mesure le remplace.
      changeTrace({ points: trace.kind === "tree" ? [point] : [...points, point] });
    });

  const filled = (all: Trace[]) => all.filter((each) => each.points.length > 0);

  const add = (change: Change) =>
    guard(async () => {
      const fresh = await getProject(projectId);
      const { calibration } = garden!.project.plan!;
      if (JSON.stringify(fresh.plan?.calibration) !== JSON.stringify(calibration)) {
        setAttempt((current) => current + 1);
        throw new Error("L'échelle du plan a changé. Vérifiez l'aperçu, puis recommencez.");
      }
      const project = await change(fresh);
      setGarden((current) => current && { ...current, project });
      setTraces(([, ...rest]) => (rest.length ? rest : [newTrace(trace.kind)]));
      setDone(`${labelOf(trace.kind)} : c'est ajouté au plan.`);
    });

  const plan = garden?.project.plan;
  // Pendant la conversion d'un nouveau point, le tracé précédent reste affiché.
  const positions =
    located?.id === traceId && points.length ? located.positions.slice(0, points.length) : [];
  const complete = located?.points === points && located.georeference === georeference;
  const nearby = here && plan && isNear(here, plan.parcel.boundary) ? here : undefined;
  const kindOf = (id: string) => garden?.catalog.find((each) => each.id === id)?.kind ?? "tree";
  const last = points.at(-1);

  return (
    <div className="survey">
      <p>
        <a href={`#/survey/${projectId}`}>← Relevé</a> ·{" "}
        <a href={`#/projects/${projectId}`}>Plan</a>
      </p>
      <h1>Contours et repères</h1>
      <p role="status">
        {fix ? `Position à ± ${Math.round(fix.coords.accuracy)} m` : positionError || "GPS…"}
        {fix && positionError && ` · ${positionError}`}
      </p>
      {offline && (
        <p className="hint">
          {offline} Vos points restent dans le téléphone ; le tracé reviendra avec le réseau.
        </p>
      )}

      <div className="toolbar" role="group" aria-label="Que relevez-vous ?">
        {KINDS.map(({ kind, label }) => (
          <button
            key={kind}
            type="button"
            aria-pressed={trace.kind === kind}
            disabled={busy || (kind === "tree" && points.length > 1)}
            onClick={() => changeTrace({ kind })}
          >
            {label}
          </button>
        ))}
      </div>
      <p className="hint">
        {trace.kind === "tree"
          ? "Placez-vous contre le tronc."
          : "Faites le tour du bord, dans un seul sens, avec un point tous les 2 à 3 m."}
      </p>
      <button type="button" className="primary submit" disabled={busy} onClick={takePoint}>
        {measuring
          ? "Mesure en cours, ne bougez pas…"
          : trace.kind === "tree" && last
            ? "Reprendre le point"
            : "Prendre un point"}
      </button>
      {error && <p role="alert">{error}</p>}
      {done && <p role="status">{done}</p>}
      {last && (
        <>
          <p>
            {points.length} point{points.length > 1 && "s"} · dernier à ±{" "}
            {Math.round(last.accuracy_m)} m
          </p>
          <div className="toolbar">
            <button
              type="button"
              disabled={busy}
              onClick={() => changeTrace({ points: points.slice(0, -1) })}
            >
              Annuler le dernier point
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => setTraces((all) => [newTrace(trace.kind), ...all])}
            >
              Mettre de côté et en commencer un autre
            </button>
          </div>
        </>
      )}
      {traces.length > 1 && (
        <div className="toolbar" role="group" aria-label="Mis de côté">
          {traces.slice(1).map((each) => (
            <button
              key={each.id}
              type="button"
              disabled={busy}
              onClick={() =>
                setTraces((all) => [each, ...filled(all.filter(({ id }) => id !== each.id))])
              }
            >
              Reprendre : {labelOf(each.kind)}, {each.points.length} pt
            </button>
          ))}
        </div>
      )}

      {plan && (
        <PlanView
          parcel={plan.parcel}
          plants={garden.project.inventory.plants.map((plant) => ({
            ...plant,
            kind: kindOf(plant.species_id),
          }))}
          frame={nearby ? [...positions, nearby] : positions}
        >
          {trace.kind !== "tree" && positions.length > 1 && (
            <polygon className="trace" points={positions.map(([x, y]) => `${x},${-y}`).join(" ")} />
          )}
          <path className="trace-dots" d={dots(positions)} />
          {nearby && fix && (
            <>
              <circle
                className="accuracy"
                cx={nearby[0]}
                cy={-nearby[1]}
                r={fix.coords.accuracy}
              />
              <path className="trace-dots here" d={dots([nearby])} />
            </>
          )}
        </PlanView>
      )}
      {here && !nearby && <p className="hint">Vous êtes à plus de 100 m du jardin.</p>}
      {garden && !plan && <p>Enregistrez d'abord le plan du jardin.</p>}
      {plan && !georeference && last && (
        <p className="hint">Calez le jardin ci-dessous pour voir vos points sur le plan.</p>
      )}

      {plan && georeference && last && (
        <>
          {complete ? (
            <AddForm
              key={`${traceId}-${trace.kind}`}
              garden={garden}
              trace={trace}
              positions={positions}
              busy={busy}
              onAdd={add}
            />
          ) : (
            <p className="hint">Placement sur le plan en attente…</p>
          )}
        </>
      )}

      {plan && (
        <GeoreferencePanel
          project={garden.project}
          georeference={garden.georeference}
          busy={busy}
          guard={guard}
          measure={measure}
          onSaved={() => setAttempt((current) => current + 1)}
        />
      )}
    </div>
  );
}
