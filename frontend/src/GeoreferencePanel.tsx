import { useState } from "react";
import {
  type Georeference,
  getProject,
  type ObservationPosition,
  photoUrl,
  type Project,
  saveGeoreference,
} from "./api";
import { Drawing } from "./Drawing";
import { metersPerPixel, type Point, toMeters, toPixels } from "./geometry";
import { formatNumber, zoneClass } from "./labels";
import { PhotoCanvas } from "./PhotoCanvas";
import { parseGps } from "./terrain";
import { useStored } from "./useStored";

/** Repère vu par le GPS et, une fois touché, sur la photo. En pixels : il suit l'échelle. */
interface Mark {
  name: string;
  latitude_deg: number;
  longitude_deg: number;
  accuracy_m?: number;
  point_px?: Point;
}

/** Au-delà, un repère est sans doute mal placé, ou l'échelle du plan est fausse. */
const LARGE_ERROR_M = 5;

interface Props {
  project: Project;
  georeference: Georeference | null;
  busy: boolean;
  /** Lance une action, bloque les boutons et affiche son erreur. */
  guard: (action: () => Promise<void>) => Promise<void>;
  measure: () => Promise<ObservationPosition>;
  onSaved: () => void;
}

/** Calage du jardin : des lieux connus à la fois du GPS et du plan. */
export function GeoreferencePanel({
  project,
  georeference,
  busy,
  guard,
  measure,
  onSaved,
}: Props) {
  const [marks, setMarks] = useStored<Mark[]>(`garden-marks|${project.id}`, () => []);
  const [active, setActive] = useState(0);
  const [pasted, setPasted] = useState("");
  const photo = project.photo!;
  const { calibration, parcel } = project.plan!;
  const parsed = parseGps(pasted);
  const placed = marks.filter((mark) => mark.point_px).length;
  const pixels = (points: Point[]) => points.map((point) => toPixels(point, calibration));

  function add(added: Mark[]) {
    // Le prochain appui sur le plan place le premier des repères ajoutés.
    setActive(marks.length);
    setMarks((current) => [...current, ...added]);
  }

  const addHere = () =>
    guard(async () => {
      const { latitude_deg, longitude_deg, accuracy_m } = await measure();
      add([{ name: `Repère ${marks.length + 1}`, latitude_deg, longitude_deg, accuracy_m }]);
    });

  function move(index: number, point: Point) {
    setMarks((current) =>
      current.map((mark, i) => (i === index ? { ...mark, point_px: point } : mark)),
    );
  }

  function place(point: Point) {
    if (!marks[active]) return;
    move(active, point);
    const next = marks.findIndex((mark, i) => i !== active && !mark.point_px);
    if (next >= 0) setActive(next);
  }

  function remove(index: number) {
    setMarks((current) => current.filter((_, i) => i !== index));
    setActive(0);
  }

  const save = () =>
    guard(async () => {
      // L'échelle a pu être corrigée ailleurs depuis l'ouverture de cette page.
      const { plan } = await getProject(project.id);
      await saveGeoreference(
        project.id,
        marks.flatMap(({ latitude_deg, longitude_deg, point_px }) =>
          point_px
            ? [{ latitude_deg, longitude_deg, position_m: toMeters(point_px, plan!.calibration) }]
            : [],
        ),
      );
      onSaved();
    });

  return (
    <details className="panel" open={!georeference || undefined}>
      <summary>
        {georeference
          ? `Calage GPS : écart de ${formatNumber(georeference.fit_error_m)} m sur ${georeference.point_count} repères`
          : "Caler le jardin sur le GPS (une seule fois)"}
      </summary>
      {georeference && georeference.fit_error_m > LARGE_ERROR_M && (
        <p role="alert">Écart important : vérifiez la place des repères et l'échelle du plan.</p>
      )}
      <p className="hint">
        Allez à un endroit reconnaissable sur la photo, mesurez, puis touchez ce même endroit
        ci-dessous. Recommencez à l'autre bout du terrain : il faut au moins deux repères éloignés, et
        un troisième permet de repérer une erreur.
      </p>
      <button type="button" disabled={busy} onClick={addHere}>
        Mesurer un repère ici
      </button>
      <details>
        <summary>Coller des points GPS</summary>
        <label>
          Un par ligne : latitude, longitude, nom
          <textarea
            rows={4}
            placeholder="46.5, 3.0 portail"
            value={pasted}
            onChange={(event) => setPasted(event.target.value)}
          />
        </label>
        {!Array.isArray(parsed) && <p role="alert">Ligne illisible : « {parsed.invalid} »</p>}
        <button
          type="button"
          disabled={busy || !Array.isArray(parsed) || parsed.length === 0}
          onClick={() =>
            guard(async () => {
              if (Array.isArray(parsed)) add(parsed);
              setPasted("");
            })
          }
        >
          Ajouter ces points
        </button>
      </details>
      {marks.length > 0 && (
        <>
          <p className="hint">Choisissez un repère, puis touchez sa place sur la photo.</p>
          <div className="toolbar" role="group" aria-label="Repères">
            {marks.map(({ name, accuracy_m, point_px }, index) => (
              <span key={index} className="tool">
                <button
                  type="button"
                  aria-pressed={index === active}
                  onClick={() => setActive(index)}
                >
                  {index + 1}. {name}
                  {accuracy_m !== undefined && ` (± ${Math.round(accuracy_m)} m)`}
                  {point_px && " ✓"}
                </button>
                <button
                  type="button"
                  aria-label={`Supprimer ${name}`}
                  disabled={busy}
                  onClick={() => remove(index)}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
          <PhotoCanvas
            photo={photo}
            src={photoUrl(project.id, photo)}
            handles={marks.flatMap(({ point_px }, index) =>
              point_px
                ? [
                    {
                      id: String(index),
                      point: point_px,
                      label: String(index + 1),
                      selected: index === active,
                    },
                  ]
                : [],
            )}
            onAdd={place}
            onMove={(id, point) => move(Number(id), point)}
            onSelect={(id) => setActive(Number(id))}
          >
            <Drawing
              shapes={[
                {
                  id: "boundary",
                  className: "boundary",
                  points: pixels(parcel.boundary),
                  closed: true,
                },
                ...parcel.zones.map((zone) => ({
                  id: zone.id,
                  className: `zone ${zoneClass(zone)}`,
                  points: pixels(zone.polygon),
                  closed: true,
                })),
                ...parcel.watercourses.map(({ id, path, width_m }) => ({
                  id,
                  className: "stream",
                  points: pixels(path),
                  closed: false,
                  width: width_m / metersPerPixel(calibration),
                })),
              ]}
            />
          </PhotoCanvas>
        </>
      )}
      <div className="toolbar">
        <button type="button" className="primary" disabled={busy || placed < 2} onClick={save}>
          Enregistrer le calage
        </button>
        <span className="hint">
          {placed < 2 ? `Repères placés : ${placed} sur 2 au moins.` : `${placed} repères placés.`}
        </span>
      </div>
    </details>
  );
}
