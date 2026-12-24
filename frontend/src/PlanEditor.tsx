import { useState } from "react";
import { type PlanInput, type Project, photoUrl, savePlan, type ZoneType } from "./api";
import {
  bottomLeft,
  type Calibration,
  distance as pixelDistance,
  metersPerPixel,
  type Point,
  toMeters,
  toPixels,
} from "./geometry";
import { PhotoCanvas, type Shape } from "./PhotoCanvas";
import { PlanView, ZONE_LABELS } from "./PlanView";

/** Brouillon en pixels de la photo ; converti en mètres pour l'aperçu et l'enregistrement. */
interface Draft {
  boundary: Point[];
  scale: Point[];
  distance: string;
  north: string;
  zones: { id: string; type: ZoneType; points: Point[] }[];
}

function toDraft(plan: Project["plan"]): Draft {
  if (!plan) return { boundary: [], scale: [], distance: "", north: "0", zones: [] };
  const { calibration, parcel } = plan;
  const pixels = (points: Point[]) => points.map((point) => toPixels(point, calibration));
  return {
    boundary: pixels(parcel.boundary),
    scale: [calibration.point_a_px, calibration.point_b_px],
    distance: String(calibration.distance_m),
    north: String(parcel.north_angle_deg),
    zones: parcel.zones.map(({ id, type, polygon }) => ({ id, type, points: pixels(polygon) })),
  };
}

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
      zones: draft.zones.map(({ id, type, points }) => ({ id, type, polygon: meters(points) })),
    },
  };
}

/** Longueur réelle entre les deux points de mesure, ou la prochaine action à faire. */
function describeMeasure([from, to]: Point[], draft: Draft): string {
  const [a, b] = draft.scale;
  const distance = Number(draft.distance);
  if (!a || !b || pixelDistance(a, b) === 0 || !(distance > 0)) {
    return "Fixez d'abord l'échelle pour pouvoir mesurer.";
  }
  if (!from || !to) return "Cliquez deux points sur la photo pour mesurer leur distance.";
  const scale = metersPerPixel({ point_a_px: a, point_b_px: b, distance_m: distance });
  const meters = (pixelDistance(from, to) * scale).toLocaleString("fr-FR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `Distance mesurée : ${meters} m`;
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
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const photo = project.photo!;
  const plan = toPlan(draft, project.plan?.calibration.origin_px);
  const ready = typeof plan !== "string";

  function edit(change: (draft: Draft) => Draft) {
    setDraft(change);
    setDirty(true);
    setError("");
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
      };
    });
  }

  function addZone(type: ZoneType) {
    const id = `zone-${crypto.randomUUID()}`;
    edit((current) => ({ ...current, zones: [...current.zones, { id, type, points: [] }] }));
    setTool(id);
  }

  function removeZone(id: string) {
    edit((current) => ({ ...current, zones: current.zones.filter((zone) => zone.id !== id) }));
    if (tool === id) setTool("boundary");
  }

  async function save() {
    if (!ready) return;
    setSaving(true);
    setError("");
    try {
      onSaved(await savePlan(project.id, plan));
      setDirty(false);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setSaving(false);
    }
  }

  const shapes: Shape[] = [
    { id: "boundary", className: "boundary", points: draft.boundary, closed: true },
    ...draft.zones.map(({ id, type, points }) => ({
      id,
      className: `zone ${type}`,
      points,
      closed: true,
    })),
    { id: "scale", className: "scale", points: draft.scale, closed: false },
    { id: "measure", className: "measure", points: measure, closed: false },
  ];

  const toolButton = (id: string, label: string) => (
    <button type="button" aria-pressed={tool === id} onClick={() => setTool(id)}>
      {label}
    </button>
  );

  return (
    <section>
      <h2>Plan 2D</h2>
      <p className="hint">
        Choisissez un outil, puis cliquez sur la photo pour placer des points. Glissez un point pour
        l'ajuster. Pour viser juste, zoomez (boutons, pincement ou Ctrl/Cmd + molette), puis glissez
        la photo pour la déplacer. Les mesures supposent une photo prise du dessus : une vue oblique les fausse.
      </p>
      {/* Verrouillé pendant l'enregistrement pour ne perdre aucune modification. */}
      <fieldset className="editor" disabled={saving}>
        <div inert={saving}>
          <div className="toolbar" role="group" aria-label="Outils">
            {toolButton("boundary", "Contour")}
            {toolButton("scale", "Échelle")}
            {toolButton("measure", "Mesurer")}
            {draft.zones.map((zone, index) => (
              <span key={zone.id} className="tool">
                {toolButton(zone.id, `${ZONE_LABELS[zone.type]} ${index + 1}`)}
                <button
                  type="button"
                  aria-label={`Supprimer ${ZONE_LABELS[zone.type]} ${index + 1}`}
                  onClick={() => removeZone(zone.id)}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
          <div className="toolbar" role="group" aria-label="Ajouter une zone">
            {(Object.keys(ZONE_LABELS) as ZoneType[]).map((type) => (
              <button key={type} type="button" onClick={() => addZone(type)}>
                + {ZONE_LABELS[type]}
              </button>
            ))}
          </div>
          <PhotoCanvas
            photo={photo}
            src={photoUrl(project.id, photo)}
            shapes={shapes}
            activeId={tool}
            onAdd={(point) => editPoints((points) => [...points, point])}
            onMove={(index, point) =>
              editPoints((points) => points.map((old, i) => (i === index ? point : old)))
            }
          />
          {tool === "measure" && (
            <output className="measure-result">{describeMeasure(measure, draft)}</output>
          )}
          <div className="toolbar">
            <button type="button" onClick={() => editPoints((points) => points.slice(0, -1))}>
              Retirer le dernier point
            </button>
            <button type="button" onClick={() => editPoints(() => [])}>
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
          </div>
          <div>
            {ready ? <PlanView parcel={plan.parcel} /> : <p className="next-step">{plan}</p>}
            <div className="toolbar">
              <button
                type="button"
                className="primary"
                disabled={!ready || !dirty || saving}
                onClick={save}
              >
                Enregistrer le plan
              </button>
              <span role="status">
                {saving
                  ? "Enregistrement…"
                  : dirty
                    ? "Modifications non enregistrées"
                    : project.plan && "Plan enregistré"}
              </span>
            </div>
            {error && <p role="alert">{error}</p>}
          </div>
        </div>
      </fieldset>
    </section>
  );
}
