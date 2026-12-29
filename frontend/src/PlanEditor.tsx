import { useState } from "react";
import { type PlanInput, type Project, photoUrl, savePlan, type ZoneType } from "./api";
import {
  bottomLeft,
  type Calibration,
  centroid,
  distance as pixelDistance,
  metersPerPixel,
  type Point,
  toMeters,
  toPixels,
} from "./geometry";
import { Drawing, type Shape } from "./Drawing";
import { EditPanel, StepHead } from "./layout";
import {
  formatNumber,
  letter,
  ZONE_LABELS,
  ZONE_TYPES,
  zoneClass,
  zoneLabel,
} from "./labels";
import { type Handle, PhotoCanvas } from "./PhotoCanvas";
import { PlanView } from "./PlanView";
import { SaveBar } from "./SaveBar";
import { type Marks, TerrainPanel } from "./TerrainPanel";
import { exceedsTerrain, parseGps } from "./terrain";
import { type Thicket, ThicketFields, thicketFields, thicketHeightIssue } from "./ThicketFields";
import { useSave } from "./useSave";

/** Brouillon en pixels de la photo ; converti en mètres pour l'aperçu et l'enregistrement. */
interface Draft {
  boundary: Point[];
  scale: Point[];
  distance: string;
  north: string;
  /** `drop` : hauteur entre le sol et l'eau, vide pour la valeur courante. */
  zones: ({ id: string; type: ZoneType; drop: string; points: Point[] } & Thicket)[];
  streams: { id: string; width: string; drop: string; points: Point[] }[];
}

function toDraft(plan: Project["plan"]): Draft {
  if (!plan) {
    return { boundary: [], scale: [], distance: "", north: "0", zones: [], streams: [] };
  }
  const { calibration, parcel } = plan;
  const pixels = (points: Point[]) => points.map((point) => toPixels(point, calibration));
  return {
    boundary: pixels(parcel.boundary),
    scale: [calibration.point_a_px, calibration.point_b_px],
    distance: String(calibration.distance_m),
    north: String(parcel.north_angle_deg),
    zones: parcel.zones.map(({ id, type, polygon, water_drop_m, species_id, height_m }) => ({
      id,
      type,
      drop: String(water_drop_m ?? ""),
      species: species_id ?? "",
      height: String(height_m ?? ""),
      points: pixels(polygon),
    })),
    streams: parcel.watercourses.map(({ id, path, width_m, water_drop_m }) => ({
      id,
      width: String(width_m),
      drop: String(water_drop_m ?? ""),
      points: pixels(path),
    })),
  };
}

type DraftZone = Draft["zones"][number];

/** L'espèce choisie est gardée si le type change, mais ne compte que pour des broussailles. */
const thicketOf = ({ type, species, height }: DraftZone): Thicket =>
  type === "scrub" ? { species, height } : { species: "", height: "" };

const kindOf = (zone: DraftZone) => ({
  type: zone.type,
  species_id: thicketFields(thicketOf(zone)).species_id,
});

const dropMeters = (drop: string) => (drop.trim() === "" ? null : Number(drop));

/** Renvoie le plan métrique, ou la prochaine action à faire si le brouillon est incomplet. */
function toPlan(draft: Draft, savedOrigin?: Point): PlanInput | string {
  const [a, b] = draft.scale;
  const distance = Number(draft.distance);
  const north = Number(draft.north);
  if (draft.boundary.length < 3) return "Placez au moins trois points de contour.";
  if (!a || !b) return "Placez les deux points de l'échelle.";
  if (a[0] === b[0] && a[1] === b[1]) return "Écartez les deux points de l'échelle.";
  if (!(distance > 0)) return "Indiquez la distance réelle entre les deux points de l'échelle.";
  if (draft.north.trim() === "" || !(north >= 0 && north < 360)) {
    return "Indiquez un angle du nord entre 0 et 359°.";
  }
  if (draft.zones.some((zone) => zone.points.length < 3)) {
    return "Chaque zone doit avoir au moins trois points.";
  }
  if (draft.streams.some((stream) => stream.points.length < 2)) {
    return "Chaque ruisseau doit avoir au moins deux points.";
  }
  if (draft.streams.some((stream) => !(Number(stream.width) > 0))) {
    return "Indiquez la largeur de chaque ruisseau.";
  }
  const drops = [...draft.zones.filter(({ type }) => type === "pond"), ...draft.streams];
  if (drops.some(({ drop }) => !(Number(drop) >= 0 && Number(drop) <= 10))) {
    return "Indiquez une hauteur entre 0 et 10 m entre le sol et l'eau.";
  }
  const heightIssue = draft.zones.map((zone) => thicketHeightIssue(thicketOf(zone))).find(Boolean);
  if (heightIssue) return heightIssue;
  const calibration: Calibration = {
    point_a_px: a,
    point_b_px: b,
    distance_m: distance,
    // L'origine reste fixe après le premier enregistrement : retoucher le contour
    // ne doit pas décaler les autres objets du jardin.
    origin_px: savedOrigin ?? bottomLeft(draft.boundary),
  };
  const meters = (points: Point[]) => points.map((point) => toMeters(point, calibration));
  return {
    calibration,
    parcel: {
      schema_version: "1.0",
      units: "m",
      north_angle_deg: north,
      boundary: meters(draft.boundary),
      zones: draft.zones.map((zone) => ({
        id: zone.id,
        type: zone.type,
        polygon: meters(zone.points),
        water_drop_m: zone.type === "pond" ? dropMeters(zone.drop) : null,
        ...thicketFields(thicketOf(zone)),
      })),
      watercourses: draft.streams.map(({ id, width, drop, points }) => ({
        id,
        path: meters(points),
        width_m: Number(width),
        water_drop_m: dropMeters(drop),
      })),
    },
  };
}

/** Mètres par pixel de photo, si l'échelle est déjà réglée. */
function draftScale({ scale: [a, b], distance }: Draft): number | undefined {
  if (!a || !b || pixelDistance(a, b) === 0 || !(Number(distance) > 0)) return undefined;
  return metersPerPixel({ point_a_px: a, point_b_px: b, distance_m: Number(distance) });
}

/** Longueur réelle entre les deux points de mesure, ou la prochaine action à faire. */
function describeMeasure([from, to]: Point[], draft: Draft): string {
  const scale = draftScale(draft);
  if (!scale) return "Fixez d'abord l'échelle pour pouvoir mesurer.";
  if (!from || !to) return "Cliquez deux points sur la photo pour mesurer leur distance.";
  return `Distance mesurée : ${formatNumber(pixelDistance(from, to) * scale, 2)} m`;
}

interface Props {
  project: Project;
  onSaved: (project: Project) => void;
}

export function PlanEditor({ project, onSaved }: Props) {
  const [draft, setDraft] = useState(() => toDraft(project.plan));
  const [tool, setTool] = useState("boundary");
  /** Points de l'outil de mesure : une aide à la lecture, jamais enregistrée. */
  const [measure, setMeasure] = useState<Point[]>([]);
  /** Calage du relief : points GPS collés et leur place sur la photo, jamais enregistrés. */
  const [gps, setGps] = useState("");
  const [marks, setMarks] = useState<Marks>({});
  const [activeMark, setActiveMark] = useState(0);
  /** Choix de l'utilisateur ; sinon la saisie est ouverte tant qu'aucun plan n'existe. */
  const [editing, setEditing] = useState<boolean>();
  const saveState = useSave(onSaved);

  const photo = project.photo!;
  const plan = toPlan(draft, project.plan?.calibration.origin_px);
  const ready = typeof plan !== "string";
  const terrain = project.plan?.parcel.terrain;
  // Le relief suit l'échelle enregistrée : pendant qu'on la corrige, il serait mal placé.
  const aligned =
    ready && JSON.stringify(plan.calibration) === JSON.stringify(project.plan?.calibration);
  const gpsPoints = parseGps(gps);
  const gpsCount = Array.isArray(gpsPoints) ? gpsPoints.length : 0;

  function changeGps(text: string) {
    setGps(text);
    // Les lignes ont pu être décalées : chaque emplacement est à confirmer.
    setMarks({});
    setActiveMark(0);
  }

  function placeMark(point: Point) {
    if (activeMark >= gpsCount) return;
    const next = { ...marks, [activeMark]: point };
    setMarks(next);
    const missing = Array.from({ length: gpsCount }, (_, i) => i).find((i) => !next[i]);
    setActiveMark(missing ?? activeMark);
  }

  function clearMarks(all: boolean) {
    const rest = Object.entries(marks);
    setMarks(all ? {} : Object.fromEntries(rest.slice(0, -1)));
    setActiveMark(all ? 0 : Math.max(0, rest.length - 1));
  }

  function edit(change: (draft: Draft) => Draft) {
    setDraft(change);
    saveState.markDirty();
  }

  function reverseStream() {
    editPoints((points) => points.toReversed());
  }

  function editDrop(drop: string) {
    const change = <T extends { id: string; drop: string }>(items: T[]) =>
      items.map((item) => (item.id === tool ? { ...item, drop } : item));
    edit((current) => ({
      ...current,
      zones: change(current.zones),
      streams: change(current.streams),
    }));
  }

  function editPoints(change: (points: Point[]) => Point[]) {
    if (tool === "measure") {
      // Un troisième clic commence une nouvelle mesure.
      setMeasure((current) => {
        const next = change(current);
        return next.length > 2 ? next.slice(2) : next;
      });
      return;
    }
    edit((current) => {
      if (tool === "boundary") return { ...current, boundary: change(current.boundary) };
      if (tool === "scale") return { ...current, scale: change(current.scale).slice(0, 2) };
      return {
        ...current,
        zones: current.zones.map((zone) =>
          zone.id === tool ? { ...zone, points: change(zone.points) } : zone,
        ),
        streams: current.streams.map((stream) =>
          stream.id === tool ? { ...stream, points: change(stream.points) } : stream,
        ),
      };
    });
  }

  function editZone(change: Partial<DraftZone>) {
    edit((current) => ({
      ...current,
      zones: current.zones.map((zone) => (zone.id === tool ? { ...zone, ...change } : zone)),
    }));
  }

  function addZone(type: ZoneType) {
    const id = `zone-${crypto.randomUUID()}`;
    const zone: DraftZone = { id, type, drop: "", species: "", height: "", points: [] };
    edit((current) => ({ ...current, zones: [...current.zones, zone] }));
    setTool(id);
  }

  function addStream() {
    const id = `stream-${crypto.randomUUID()}`;
    edit((current) => ({
      ...current,
      streams: [...current.streams, { id, width: "1", drop: "", points: [] }],
    }));
    setTool(id);
  }

  function remove(id: string) {
    edit((current) => ({
      ...current,
      zones: current.zones.filter((zone) => zone.id !== id),
      streams: current.streams.filter((stream) => stream.id !== id),
    }));
    if (tool === id) setTool("boundary");
  }

  const scale = draftScale(draft);
  const activeZone = draft.zones.find((zone) => zone.id === tool);
  const activeStream = draft.streams.find((stream) => stream.id === tool);
  const objects = [
    ...draft.zones.map((zone) => ({
      id: zone.id,
      name: zoneLabel(kindOf(zone)),
      anchor: zone.points.length > 2 ? centroid(zone.points) : zone.points[0],
    })),
    ...draft.streams.map(({ id, points }) => ({
      id,
      name: "Ruisseau",
      anchor: points[Math.floor(points.length / 2)],
    })),
  ].map((object, index) => ({ ...object, letter: letter(index) }));
  const shapes: Shape[] = [
    { id: "boundary", className: "boundary", points: draft.boundary, closed: true },
    ...draft.zones.map((zone) => ({
      id: zone.id,
      className: `zone ${zoneClass(kindOf(zone))}`,
      points: zone.points,
      closed: true,
    })),
    ...draft.streams.map(({ id, width, points }) => ({
      id,
      className: "stream",
      points,
      closed: false,
      width: scale && Number(width) > 0 ? Number(width) / scale : undefined,
    })),
    { id: "scale", className: "scale", points: draft.scale, closed: false },
    { id: "measure", className: "measure", points: measure, closed: false },
  ];

  const linePoints = shapes.find((shape) => shape.id === tool)?.points ?? [];
  const handles: Handle[] =
    tool === "terrain"
      ? Object.entries(marks).map(([id, point]) => ({
          id,
          point,
          label: String(Number(id) + 1),
          selected: Number(id) === activeMark,
        }))
      : linePoints.map((point, index) => ({
          id: String(index),
          point,
          // Le sens du courant se lit sur la photo.
          label:
            activeStream && linePoints.length > 1
              ? { 0: "Amont", [linePoints.length - 1]: "Aval" }[index]
              : undefined,
        }));
  const activeWater = activeStream ?? (activeZone?.type === "pond" ? activeZone : undefined);

  const toolButton = (id: string, label: string) => (
    <button type="button" aria-pressed={tool === id} onClick={() => setTool(id)}>
      {label}
    </button>
  );

  return (
    <section>
      <StepHead title="Plan 2D">
        Choisissez un outil, puis cliquez sur la photo pour placer des points. Glissez un point pour
        l'ajuster. Pour viser juste, zoomez (boutons, pincement ou Ctrl/Cmd + molette), puis glissez
        la photo pour la déplacer. Les mesures supposent une photo prise du dessus : une vue oblique les fausse.
      </StepHead>
      {terrain && exceedsTerrain(project.plan!.parcel.boundary, terrain) && (
        <p role="alert">Le contour sort du relief : importez-le de nouveau.</p>
      )}
      {/* Plan enregistré, et non le brouillon : la photo ne bouge pas pendant qu'on trace dessous. */}
      {project.plan && <PlanView parcel={project.plan.parcel} wide />}
      {project.plan && (
        <p>
          <a href={`#/trace/${project.id}`}>Contours et repères, au GPS ou sur la carte</a>
        </p>
      )}
      {/* Verrouillé pendant l'enregistrement pour ne perdre aucune modification. */}
      <EditPanel
        title={project.plan ? "Modifier le plan" : "Tracer le plan"}
        open={editing ?? !project.plan}
        onOpen={setEditing}
        disabled={saveState.saving}
      >
        <div inert={saveState.saving}>
          <div className="toolbar" role="group" aria-label="Outils">
            {toolButton("boundary", "Contour")}
            {toolButton("scale", "Échelle")}
            {toolButton("measure", "Mesurer")}
            {gpsCount > 0 && toolButton("terrain", "Points GPS")}
            {objects.map(({ id, letter, name }) => (
              <span key={id} className="tool">
                {toolButton(id, `${letter}. ${name}`)}
                <button
                  type="button"
                  aria-label={`Supprimer ${letter}. ${name}`}
                  onClick={() => remove(id)}
                >
                  ×
                </button>
              </span>
            ))}
            <select
              value=""
              aria-label="Ajouter une zone ou un ruisseau"
              onChange={(event) => {
                const { value } = event.target;
                if (value === "stream") addStream();
                else addZone(value as ZoneType);
              }}
            >
              <option value="" disabled>
                + Ajouter
              </option>
              {ZONE_TYPES.map((type) => (
                <option key={type} value={type}>
                  {ZONE_LABELS[type]}
                </option>
              ))}
              <option value="stream">Ruisseau</option>
            </select>
          </div>
          {activeZone && (
            <label>
              Type de la zone
              <select
                value={activeZone.type}
                onChange={(event) => editZone({ type: event.target.value as ZoneType })}
              >
                {ZONE_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {ZONE_LABELS[type]}
                  </option>
                ))}
              </select>
            </label>
          )}
          {activeZone?.type === "scrub" && (
            <ThicketFields thicket={activeZone} empty="Non précisée" optional onChange={editZone} />
          )}
          {activeStream && (
            <label>
              Largeur du ruisseau (m)
              <input
                type="number"
                min="0"
                step="any"
                value={activeStream.width}
                onChange={(event) => {
                  const width = event.target.value;
                  edit((current) => ({
                    ...current,
                    streams: current.streams.map((stream) =>
                      stream.id === tool ? { ...stream, width } : stream,
                    ),
                  }));
                }}
              />
            </label>
          )}
          {activeWater && (
            <label>
              Du sol à la surface de l'eau (m)
              <input
                type="number"
                min="0"
                max="10"
                step="any"
                placeholder={activeStream ? "0,3" : "0,5"}
                value={activeWater.drop}
                onChange={(event) => editDrop(event.target.value)}
              />
              <small>Utilisé en 3D quand le jardin a un relief.</small>
            </label>
          )}
          {activeStream && (
            <div className="toolbar">
              <button type="button" onClick={reverseStream}>
                Inverser le sens du courant
              </button>
              <small>Le ruisseau coule du premier au dernier point.</small>
            </div>
          )}
          <PhotoCanvas
            photo={photo}
            src={photoUrl(project.id, photo)}
            handles={handles}
            labels={objects.flatMap(({ id, letter, anchor }) =>
              anchor ? [{ id, point: anchor, text: letter }] : [],
            )}
            onAdd={(point) =>
              tool === "terrain" ? placeMark(point) : editPoints((points) => [...points, point])
            }
            onMove={(id, point) =>
              tool === "terrain"
                ? setMarks((current) => ({ ...current, [id]: point }))
                : editPoints((points) => points.map((old, i) => (String(i) === id ? point : old)))
            }
            onSelect={(id) => tool === "terrain" && setActiveMark(Number(id))}
          >
            <Drawing shapes={shapes} />
          </PhotoCanvas>
          {tool === "measure" && (
            <output className="measure-result">{describeMeasure(measure, draft)}</output>
          )}
          <div className="toolbar">
            <button
              type="button"
              onClick={() =>
                tool === "terrain" ? clearMarks(false) : editPoints((points) => points.slice(0, -1))
              }
            >
              Retirer le dernier point
            </button>
            <button
              type="button"
              onClick={() => (tool === "terrain" ? clearMarks(true) : editPoints(() => []))}
            >
              Effacer le tracé
            </button>
          </div>
        </div>
        <div className="settings">
          <div>
            <div className="fields">
              <label>
                Distance de l'échelle (m)
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={draft.distance}
                  onChange={(event) => {
                    const distance = event.target.value;
                    edit((current) => ({ ...current, distance }));
                  }}
                />
              </label>
              <label>
                Nord (°)
                <input
                  type="number"
                  min="0"
                  max="359"
                  step="any"
                  value={draft.north}
                  onChange={(event) => {
                    const north = event.target.value;
                    edit((current) => ({ ...current, north }));
                  }}
                />
                <small>0 = haut de la photo, 90 = droite</small>
              </label>
            </div>
            {project.plan && (
              <TerrainPanel
                project={project}
                planDirty={saveState.dirty}
                gps={gps}
                onGps={changeGps}
                marks={marks}
                active={tool === "terrain" ? activeMark : undefined}
                onActivate={(index) => {
                  setTool("terrain");
                  setActiveMark(index);
                }}
                onSaved={onSaved}
              />
            )}
          </div>
          <div>
            {ready && saveState.dirty && (
              <>
                <h3>Aperçu avant enregistrement</h3>
                <PlanView parcel={{ ...plan.parcel, terrain: aligned ? terrain : null }} />
              </>
            )}
          </div>
        </div>
      </EditPanel>
      <SaveBar
        label="Enregistrer le plan"
        savedLabel="Plan enregistré"
        state={saveState}
        issue={ready ? "" : plan}
        saved={project.plan !== null}
        onSave={() => ready && saveState.save(() => savePlan(project.id, plan))}
      />
    </section>
  );
}
