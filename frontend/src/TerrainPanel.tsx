import { useState } from "react";
import { deleteTerrain, importTerrain, type Project } from "./api";
import { type Point, toMeters } from "./geometry";
import { formatNumber } from "./labels";
import { exceedsTerrain, heightRange, parseGps } from "./terrain";
import { useSave } from "./useSave";

/** Emplacement, en pixels de la photo, de chaque point GPS déjà placé. */
export type Marks = Record<number, Point>;

interface Props {
  project: Project;
  /** Vrai si le plan affiché n'est pas celui qui est enregistré. */
  planDirty: boolean;
  gps: string;
  onGps: (text: string) => void;
  marks: Marks;
  /** Point GPS que le prochain clic sur la photo placera. */
  active?: number;
  onActivate: (index: number) => void;
  onSaved: (project: Project) => void;
}

/** Import du relief : fichiers locaux, points GPS collés et leur place sur la photo. */
export function TerrainPanel({
  project,
  planDirty,
  gps,
  onGps,
  marks,
  active,
  onActivate,
  onSaved,
}: Props) {
  const [files, setFiles] = useState<File[]>([]);
  const { saving, error, save } = useSave(onSaved);
  const plan = project.plan!;
  const { terrain } = plan.parcel;
  const points = parseGps(gps);
  const valid = Array.isArray(points);
  const placed = valid ? points.flatMap((point, i) => (marks[i] ? [{ ...point, i }] : [])) : [];

  let next = "";
  if (planDirty) next = "Enregistrez d'abord le plan.";
  else if (files.length === 0) next = "Choisissez au moins un fichier de relief.";
  else if (!valid) next = `Ligne illisible : « ${points.invalid} ». Attendu : 46.5, 3.0 nom`;
  else if (placed.length < 2) next = "Placez au moins deux points GPS sur la photo.";

  function submit() {
    const controlPoints = placed.map(({ latitude_deg, longitude_deg, i }) => ({
      latitude_deg,
      longitude_deg,
      position_m: toMeters(marks[i]!, plan.calibration),
    }));
    return save(() => importTerrain(project.id, files, controlPoints));
  }

  return (
    <section aria-label="Relief" className="terrain">
      <h3>Relief</h3>
      {terrain ? (
        <>
          <p>
            {terrain.source}, importé le {new Date(terrain.imported_on).toLocaleDateString("fr-FR")}.
            Dénivelé avec les abords : {formatNumber(heightRange(terrain))} m. Écart de calage :{" "}
            {formatNumber(terrain.fit_error_m)} m.
          </p>
          {exceedsTerrain(plan.parcel.boundary, terrain) && (
            <p role="alert">Le contour sort du relief : importez-le de nouveau.</p>
          )}
          <button
            type="button"
            disabled={saving || planDirty}
            onClick={() => save(() => deleteTerrain(project.id))}
          >
            Supprimer le relief
          </button>
        </>
      ) : (
        <p>Sans relief, le jardin est plat.</p>
      )}
      <details>
        <summary>{terrain ? "Remplacer le relief" : "Importer un relief"}</summary>
        <p className="hint">
          Téléchargez le RGE ALTI de votre département sur le site de l'IGN, puis choisissez les
          dalles .asc qui couvrent le terrain et ses abords. Tout reste sur cet ordinateur. Les points GPS
          servent seulement au calage : ils ne sont pas enregistrés.
        </p>
        <label>
          Fichiers de relief (.asc)
          <input
            type="file"
            accept=".asc"
            multiple
            disabled={saving}
            onChange={(event) => setFiles([...(event.target.files ?? [])])}
          />
        </label>
        <label>
          Points GPS, un par ligne : latitude, longitude, nom
          <textarea
            rows={5}
            cols={44}
            placeholder={"46.50000, 3.00000 portail\n46.50040, 3.00080 angle du mur"}
            disabled={saving}
            value={gps}
            onChange={(event) => onGps(event.target.value)}
          />
        </label>
        {valid && points.length > 0 && (
          <>
            <p className="hint">
              Choisissez un point, puis cliquez son emplacement sur la photo. Prenez des points éloignés
              les uns des autres.
            </p>
            <div className="toolbar" role="group" aria-label="Points GPS">
              {points.map(({ name }, index) => (
                <button
                  key={index}
                  type="button"
                  aria-pressed={active === index}
                  onClick={() => onActivate(index)}
                >
                  {index + 1}. {name}
                  {marks[index] && " ✓"}
                </button>
              ))}
            </div>
          </>
        )}
        <div className="toolbar">
          <button type="button" className="primary" disabled={!!next || saving} onClick={submit}>
            Importer le relief
          </button>
          <span className="hint">{saving ? "Import en cours…" : next}</span>
        </div>
      </details>
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
