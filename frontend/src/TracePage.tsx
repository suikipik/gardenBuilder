import { type FormEvent, useEffect, useRef, useState } from "react";
import {
  ApiError,
  type Georeference,
  getGeoreference,
  getProject,
  listSpecies,
  locatePoints,
  type ObservationPosition,
  type ParcelInput,
  photoUrl,
  type Project,
  saveInventory,
  savePlan,
  type Species,
  type Watercourse,
  type Zone,
} from "./api";
import { measurePosition, toPosition } from "./capture";
import { Drawing } from "./Drawing";
import {
  area,
  centroid,
  metersPerPixel,
  offsetPath,
  pathLength,
  type Point,
  selfIntersects,
  toMeters,
  toPixels,
} from "./geometry";
import { GeoreferencePanel } from "./GeoreferencePanel";
import { within } from "./InventoryEditor";
import { formatNumber, letter, zoneClass, zoneLabel } from "./labels";
import { MapCanvas } from "./MapCanvas";
import { PlanView } from "./PlanView";
import { StreamPreview, svgPoints } from "./StreamPreview";
import { type Thicket, ThicketFields, thicketFields, thicketHeightIssue } from "./ThicketFields";
import { usePosition } from "./usePosition";
import { useStored } from "./useStored";

type TraceKind = "pond" | "bed" | "woodland" | "scrub" | "stream" | "tree";

const KINDS: { kind: TraceKind; label: string }[] = [
  { kind: "pond", label: "Mare" },
  { kind: "bed", label: "Massif" },
  { kind: "woodland", label: "Bosquet" },
  { kind: "scrub", label: "Végétation" },
  { kind: "stream", label: "Ruisseau" },
  { kind: "tree", label: "Arbre" },
];
const labelOf = (kind: TraceKind) => KINDS.find((each) => each.kind === kind)!.label;

/** Objet en cours. Son identifiant devient celui de l'objet ajouté au jardin. */
interface Outline {
  id: string;
  kind: TraceKind;
  /** Pour un ruisseau : largeur saisie. */
  width?: string;
  /** Pour une zone de végétation : espèce dominante et hauteur saisie. */
  thicket?: Thicket;
}

/** Contour, rive ou arbre relevé au GPS. */
interface Trace extends Outline {
  points: ObservationPosition[];
  /** Pour un ruisseau : sens de la marche, rive suivie en regardant vers l'aval. */
  walk?: "downstream" | "upstream";
  bank?: "right" | "left";
}

/** Tracé à la main, en pixels de la photo : il y reste en place si l'échelle est corrigée. */
interface Sketch extends Outline {
  points: Point[];
}

const thicketOf = ({ thicket }: Outline): Thicket => thicket ?? { species: "", height: "" };
const widthOf = ({ width = "1" }: Outline) => width;

/** Milieu du ruisseau, de l'amont vers l'aval ; vide tant qu'il manque un choix ou un point. */
function streamPath(trace: Trace, positions: Point[]): Point[] {
  const { kind, walk, bank } = trace;
  if (kind !== "stream" || !walk || !bank || !within(widthOf(trace), 100)) return [];
  const downstream = walk === "upstream" ? [...positions].reverse() : positions;
  // Vu vers l'aval, l'eau est à gauche de la rive droite.
  const half = Number(widthOf(trace)) / 2;
  return offsetPath(downstream, bank === "right" ? half : -half);
}

/** Tracé vide, au GPS ou à la main. */
const newTrace = (kind: TraceKind) => ({ id: crypto.randomUUID(), kind, points: [] });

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

export const dots =(points: Point[]) => points.map(([x, y]) => `M${x} ${-y}h0`).join("");

export function isNear([x, y]: Point, boundary: Point[]): boolean {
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

function saveParcel({ id, plan }: Project, change: Partial<ParcelInput>): Promise<Project> {
  const { calibration, parcel } = plan!;
  return savePlan(id, {
    calibration,
    parcel: {
      schema_version: "1.0",
      units: "m",
      north_angle_deg: parcel.north_angle_deg,
      boundary: parcel.boundary,
      watercourses: parcel.watercourses,
      zones: parcel.zones,
      ...change,
    },
  });
}

function addZone(zone: Zone, replacedId?: string): Change {
  return (project) => {
    const { zones } = project.plan!.parcel;
    const id = replacedId ?? zone.id;
    const old = zones.find((each) => each.id === id);
    if (replacedId && !old) throw new Error("La zone à remplacer n'existe plus.");
    // Une zone remplacée garde les réglages absents du tracé, comme la hauteur d'eau.
    const next = old ? { ...old, ...zone, id } : zone;
    return saveParcel(project, {
      zones: old ? zones.map((each) => (each.id === id ? next : each)) : [...zones, next],
    });
  };
}

function addStream(stream: Watercourse, replacedId?: string): Change {
  return (project) => {
    const { watercourses } = project.plan!.parcel;
    const id = replacedId ?? stream.id;
    const old = watercourses.find((each) => each.id === id);
    if (replacedId && !old) throw new Error("Le ruisseau à remplacer n'existe plus.");
    // Un ruisseau remplacé garde sa hauteur d'eau.
    const next = old ? { ...old, path: stream.path, width_m: stream.width_m } : stream;
    return saveParcel(project, {
      watercourses: old
        ? watercourses.map((each) => (each.id === id ? next : each))
        : [...watercourses, next],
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

interface WidthFieldProps {
  trace: Outline;
  busy: boolean;
  onChange: (change: { width: string }) => void;
}

function WidthField({ trace, busy, onChange }: WidthFieldProps) {
  return (
    <p>
      <label>
        Largeur du ruisseau (m)
        <input
          type="number"
          min="0"
          max="100"
          step="any"
          value={widthOf(trace)}
          disabled={busy}
          onChange={(event) => onChange({ width: event.target.value })}
        />
      </label>
    </p>
  );
}

interface StreamFieldsProps {
  trace: Trace;
  busy: boolean;
  onChange: (change: Partial<Trace>) => void;
}

/** Choix propres au ruisseau, modifiables sans reprendre les points, même sans réseau. */
function StreamFields({ trace, busy, onChange }: StreamFieldsProps) {
  const choice = (label: string, pressed: boolean, change: Partial<Trace>) => (
    <button type="button" aria-pressed={pressed} disabled={busy} onClick={() => onChange(change)}>
      {label}
    </button>
  );
  return (
    <>
      <div className="toolbar" role="group" aria-label="Sens de votre marche">
        {choice("Je descends le courant", trace.walk === "downstream", { walk: "downstream" })}
        {choice("Je remonte le courant", trace.walk === "upstream", { walk: "upstream" })}
      </div>
      <div className="toolbar" role="group" aria-label="Rive où vous marchez">
        {choice("Rive gauche", trace.bank === "left", { bank: "left" })}
        {choice("Rive droite", trace.bank === "right", { bank: "right" })}
      </div>
      <p className="hint">
        La rive se choisit en regardant vers l'aval, là où va l'eau, même si vous remontez.
      </p>
      <WidthField trace={trace} busy={busy} onChange={onChange} />
    </>
  );
}

interface AddFormProps {
  garden: Garden;
  trace: Trace | Sketch;
  /** Un ruisseau tracé à la main suit déjà son milieu : ni sens de marche, ni rive. */
  sketched?: boolean;
  /** Position de chaque point sur le plan. */
  positions: Point[];
  /** Milieu du ruisseau, s'il est prêt. */
  stream: Point[];
  busy: boolean;
  onAdd: (change: Change) => void;
}

/** Derniers choix avant « Ajouter au plan ». */
function AddForm({
  garden,
  trace,
  sketched = false,
  positions,
  stream,
  busy,
  onAdd,
}: AddFormProps) {
  const { kind } = trace;
  const { walk, bank } = trace as Trace;
  const trees = garden.catalog.filter((species) => species.kind === "tree");
  const [species, setSpecies] = useState(
    () => trees.find(({ id }) => id === "tree-unknown") ?? trees[0]!,
  );
  const [height, setHeight] = useState(String(species.default_height_m));
  const [crown, setCrown] = useState(String(species.default_crown_diameter_m));
  /** Zone ou ruisseau à remplacer, ou « new ». Vide tant que la personne n'a pas choisi. */
  const [target, setTarget] = useState("");

  const { zones, watercourses } = garden.project.plan!.parcel;
  const sameKind =
    kind === "stream"
      ? watercourses.map(({ id, path }, index) => ({
          id,
          mark: letter(zones.length + index),
          size: `${formatNumber(pathLength(path))} m de long`,
        }))
      : zones
          .map((zone, index) => ({
            id: zone.id,
            type: zone.type,
            mark: zone.species_id ? `${letter(index)}. ${zoneLabel(zone)}` : letter(index),
            size: `${formatNumber(area(zone.polygon))} m²`,
          }))
          .filter(({ type }) => type === kind);
  const crossed = kind !== "tree" && kind !== "stream" && selfIntersects(positions);

  let issue = "";
  if (kind === "tree") {
    if (!within(height, 80)) issue = "Indiquez une hauteur entre 0 et 80 m.";
    else if (!within(crown, 60)) issue = "Indiquez une couronne entre 0 et 60 m.";
  } else if (kind === "stream") {
    if (positions.length < 2) issue = "Il faut au moins 2 points.";
    else if (!sketched && !walk) issue = "Indiquez si vous descendez ou remontez le courant.";
    else if (!sketched && !bank) issue = "Indiquez la rive où vous marchez.";
    else if (!within(widthOf(trace), 100)) issue = "Indiquez une largeur entre 0 et 100 m.";
    else if (!stream.length) issue = "Les points sont confondus : prenez-en un plus loin.";
  } else if (positions.length < 3) issue = "Il faut au moins 3 points.";
  else if (kind === "scrub") {
    issue = thicketOf(trace).species
      ? thicketHeightIssue(thicketOf(trace))
      : "Choisissez l'espèce dominante.";
  }
  if (!issue && !crossed && sameKind.length > 0 && !target) {
    issue = "Choisissez : remplacer ou créer.";
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const replacedId = target && target !== "new" ? target : undefined;
    if (kind === "tree") {
      const id = `plant-${trace.id}`;
      onAdd(addTree(id, species, positions[0]!, Number(height), Number(crown)));
    } else if (kind === "stream") {
      const width = Number(widthOf(trace));
      onAdd(addStream({ id: `stream-${trace.id}`, path: stream, width_m: width }, replacedId));
    } else {
      const thicket = kind === "scrub" ? thicketFields(thicketOf(trace)) : {};
      const zone = { id: `zone-${trace.id}`, type: kind, polygon: positions, ...thicket };
      onAdd(addZone(zone, replacedId));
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
          {stream.length > 0 && (
            <p>
              Longueur du ruisseau : {formatNumber(pathLength(stream))} m. Les flèches montrent le
              sens de l'eau.
            </p>
          )}
          {selfIntersects(stream, false) && (
            <p role="alert">Le ruisseau se croise. Vérifiez l'aperçu avant de l'ajouter.</p>
          )}
          {kind !== "stream" && positions.length > 2 && (
            <p>Surface du tracé : {formatNumber(area(positions))} m²</p>
          )}
          {crossed && (
            <p role="alert">
              Le contour se croise. Annulez le dernier point, ou continuez si le tour n'est pas fini.
            </p>
          )}
          {sameKind.length > 0 && (
            <label>
              {labelOf(kind)} déjà sur le plan
              <select value={target} onChange={(event) => setTarget(event.target.value)}>
                <option value="" disabled>
                  Choisir…
                </option>
                <option value="new">
                  {kind === "stream" ? "En créer un autre" : "En créer une autre"}
                </option>
                {sameKind.map(({ id, mark, size }) => (
                  <option key={id} value={id}>
                    Remplacer {mark} ({size})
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

/** Nombre de points à partir duquel un tracé peut être ajouté au plan. */
const enough = (kind: TraceKind) => (kind === "tree" ? 1 : kind === "stream" ? 2 : 3);

interface SketchMapProps {
  garden: Garden;
  sketch: Sketch;
  busy: boolean;
  error: string;
  done: string;
  onChange: (change: Partial<Sketch>) => void;
  onAdd: (change: Change) => void;
  onQuit: () => void;
}

/** Carte sur tout l'écran : les points se placent au doigt, sans GPS. */
function SketchMap({
  garden,
  sketch,
  busy,
  error,
  done,
  onChange,
  onAdd,
  onQuit,
}: SketchMapProps) {
  /** Tracé dont le panneau final est ouvert ; une fois ajouté, le suivant repart de la carte. */
  const [finishing, setFinishing] = useState("");
  const { project, catalog } = garden;
  const { calibration, parcel } = project.plan!;
  const { kind, points } = sketch;
  const open = finishing === sketch.id;
  const stream = kind === "stream";

  const scale = metersPerPixel(calibration);
  const pixels = (all: Point[]) => all.map((point) => toPixels(point, calibration));
  const positions = points.map((point) => toMeters(point, calibration));
  const boundary = pixels(parcel.boundary);
  const zones = parcel.zones.map((zone) => ({ zone, outline: pixels(zone.polygon) }));
  const streams = parcel.watercourses.map(({ path, ...rest }) => ({ ...rest, path: pixels(path) }));
  const width = within(widthOf(sketch), 100) ? Number(widthOf(sketch)) : 1;

  const hint = stream
    ? "Suivez le milieu du ruisseau, de l'amont vers l'aval."
    : kind === "tree"
      ? "Touchez l'emplacement du tronc."
      : "Touchez la carte pour faire le tour, dans un seul sens.";

  return (
    <div className="sketch-map">
      <MapCanvas
        photo={project.photo!}
        src={photoUrl(project.id, project.photo!)}
        frame={boundary}
        handles={points.map((point, index) => ({
          id: String(index),
          point,
          label:
            stream && points.length > 1
              ? { 0: "Amont", [points.length - 1]: "Aval" }[index]
              : undefined,
        }))}
        labels={[
          ...zones.map(({ zone, outline }, index) => ({
            id: zone.id,
            point: centroid(outline),
            text: zone.species_id ? `${letter(index)}. ${zoneLabel(zone)}` : letter(index),
          })),
          ...streams.map(({ id, path }, index) => ({
            id,
            point: path[Math.floor(path.length / 2)]!,
            text: letter(zones.length + index),
          })),
        ]}
        onAdd={(point) => {
          // Panneau ouvert, un appui à côté ne doit pas ajouter de point ; un arbre n'en a qu'un.
          if (!open && !busy) onChange({ points: kind === "tree" ? [point] : [...points, point] });
        }}
        onMove={(id, point) => {
          if (!busy) onChange({ points: points.map((old, i) => (String(i) === id ? point : old)) });
        }}
      >
        <Drawing
          shapes={[
            { id: "boundary", className: "boundary", points: boundary, closed: true },
            ...zones.map(({ zone, outline }) => ({
              id: zone.id,
              className: `zone ${zoneClass(zone)}`,
              points: outline,
              closed: true,
            })),
            ...streams.map(({ id, path, width_m }) => ({
              id,
              className: "stream",
              points: path,
              closed: false,
              width: width_m / scale,
            })),
          ]}
        />
        {project.inventory.plants.map(({ id, species_id, position_m, crown_diameter_m }) => {
          const [x, y] = toPixels(position_m, calibration);
          const plantKind = catalog.find((each) => each.id === species_id)?.kind ?? "tree";
          return (
            <circle
              key={id}
              className={`crown ${plantKind}`}
              cx={x}
              cy={y}
              r={crown_diameter_m / 2 / scale}
            />
          );
        })}
        {stream && points.length > 1 && (
          <StreamPreview
            // L'aperçu attend des ordonnées vers le haut.
            path={points.map(([x, y]) => [x, -y])}
            width={width / scale}
            arrow={Math.sqrt(area(boundary)) / 25}
          />
        )}
        {kind !== "tree" && points.length > 1 && (
          <Drawing shapes={[{ id: "trace", className: "trace", points, closed: !stream }]} />
        )}
      </MapCanvas>

      {open ? (
        <div className="sketch-panel">
          <button type="button" disabled={busy} onClick={() => setFinishing("")}>
            ← Revenir à la carte
          </button>
          <h2>{labelOf(kind)}</h2>
          {kind === "scrub" && (
            <ThicketFields
              thicket={thicketOf(sketch)}
              empty="Choisir…"
              disabled={busy}
              onChange={(change) => onChange({ thicket: { ...thicketOf(sketch), ...change } })}
            />
          )}
          {stream && <WidthField trace={sketch} busy={busy} onChange={onChange} />}
          <AddForm
            garden={garden}
            trace={sketch}
            sketched
            positions={positions}
            stream={stream ? offsetPath(positions, 0) : []}
            busy={busy}
            onAdd={onAdd}
          />
          {error && <p role="alert">{error}</p>}
        </div>
      ) : (
        <>
          <div className="sketch-tools">
            <select
              aria-label="Que placez-vous ?"
              value={kind}
              onChange={(event) => onChange({ kind: event.target.value as TraceKind })}
            >
              {KINDS.map((each) => (
                <option
                  key={each.kind}
                  value={each.kind}
                  disabled={each.kind === "tree" && points.length > 1}
                >
                  {each.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!points.length}
              onClick={() => onChange({ points: points.slice(0, -1) })}
            >
              Annuler le point
            </button>
            <button
              type="button"
              className="primary"
              disabled={points.length < enough(kind)}
              onClick={() => setFinishing(sketch.id)}
            >
              Terminer
            </button>
            <button type="button" onClick={onQuit}>
              Quitter
            </button>
          </div>
          <div className="sketch-hints">
            <p className="turn">Tournez le téléphone pour voir la carte en grand.</p>
            {done && !points.length && <p role="status">{done}</p>}
            {points.length < enough(kind) && <p>{hint}</p>}
          </div>
        </>
      )}
    </div>
  );
}

/** Au GPS, ou à la main sur la carte : tour d'une zone, ruisseau, position d'un arbre. */
export function TracePage({ projectId }: { projectId: string }) {
  /** Le premier est en cours ; les suivants ont été mis de côté. */
  const [traces, setTraces] = useStored<Trace[]>(`garden-traces|${projectId}`, () => [
    newTrace("pond"),
  ]);
  const [sketch, setSketch] = useStored<Sketch>(`garden-sketch|${projectId}`, () =>
    newTrace("pond"),
  );
  const [sketching, setSketching] = useState(false);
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

  /** `onAdded` retire du téléphone le tracé ajouté. */
  const add = (change: Change, kind: TraceKind, onAdded: () => void) =>
    guard(async () => {
      const fresh = await getProject(projectId);
      const { calibration } = garden!.project.plan!;
      if (JSON.stringify(fresh.plan?.calibration) !== JSON.stringify(calibration)) {
        setAttempt((current) => current + 1);
        throw new Error("L'échelle du plan a changé. Vérifiez l'aperçu, puis recommencez.");
      }
      const project = await change(fresh);
      setGarden((current) => current && { ...current, project });
      onAdded();
      setDone(`${labelOf(kind)} : c'est ajouté au plan.`);
    });

  const plan = garden?.project.plan;
  // Pendant la conversion d'un nouveau point, le tracé précédent reste affiché.
  const positions =
    located?.id === traceId && points.length ? located.positions.slice(0, points.length) : [];
  const complete = located?.points === points && located.georeference === georeference;
  const stream = streamPath(trace, positions);
  const nearby = here && plan && isNear(here, plan.parcel.boundary) ? here : undefined;
  const kindOf = (id: string) => garden?.catalog.find((each) => each.id === id)?.kind ?? "tree";
  const last = points.at(-1);

  function openMap() {
    setError("");
    setDone("");
    // Un tracé déjà commencé garde son type ; sinon, la carte reprend celui de la page.
    setSketch((current) => (current.points.length ? current : { ...current, kind: trace.kind }));
    setSketching(true);
  }

  if (sketching && garden && plan) {
    return (
      <SketchMap
        garden={garden}
        sketch={sketch}
        busy={busy}
        error={error}
        done={done}
        onChange={(change) => setSketch((current) => ({ ...current, ...change }))}
        onAdd={(change) => add(change, sketch.kind, () => setSketch(() => newTrace(sketch.kind)))}
        onQuit={() => setSketching(false)}
      />
    );
  }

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
          : trace.kind === "stream"
            ? "Longez la même rive du début à la fin, avec un point tous les 2 à 3 m, surtout dans les virages."
            : "Faites le tour du bord, dans un seul sens, avec un point tous les 2 à 3 m."}
      </p>
      {trace.kind === "stream" && (
        <StreamFields trace={trace} busy={busy} onChange={changeTrace} />
      )}
      {trace.kind === "scrub" && (
        <ThicketFields
          thicket={thicketOf(trace)}
          empty="Choisir…"
          disabled={busy}
          onChange={(change) => changeTrace({ thicket: { ...thicketOf(trace), ...change } })}
        />
      )}
      <button type="button" className="primary submit" disabled={busy} onClick={takePoint}>
        {measuring
          ? "Mesure en cours, ne bougez pas…"
          : trace.kind === "tree" && last
            ? "Reprendre le point"
            : "Prendre un point"}
      </button>
      {plan && (
        <p>
          <button type="button" className="submit" disabled={busy} onClick={openMap}>
            {sketch.points.length > 0
              ? `Reprendre sur la carte : ${labelOf(sketch.kind)}, ${sketch.points.length} pt`
              : "Placer sur la carte, sans GPS"}
          </button>
        </p>
      )}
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
          frame={[...positions, ...stream, ...(nearby ? [nearby] : [])]}
        >
          {stream.length > 0 && (
            <StreamPreview
              path={stream}
              width={Number(widthOf(trace))}
              arrow={Math.sqrt(area(plan.parcel.boundary)) / 25}
            />
          )}
          {trace.kind === "stream" && <polyline className="trace" points={svgPoints(positions)} />}
          {trace.kind !== "tree" && trace.kind !== "stream" && positions.length > 1 && (
            <polygon className="trace" points={svgPoints(positions)} />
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
              stream={stream}
              busy={busy}
              onAdd={(change) =>
                add(change, trace.kind, () =>
                  setTraces(([, ...rest]) => (rest.length ? rest : [newTrace(trace.kind)])),
                )
              }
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
