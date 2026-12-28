import { useEffect, useState } from "react";
import {
  linkPlants,
  locatePoints,
  type Observation,
  type Plant,
  type Project,
  saveAim,
  type Species,
} from "./api";
import { AimFields, toAim } from "./AimFields";
import { aimAt, distance as distanceBetween, type Point } from "./geometry";
import { within } from "./InventoryEditor";
import { formatNumber } from "./labels";
import { PlanView } from "./PlanView";
import { svgPoints } from "./StreamPreview";
import { dots, isNear } from "./TracePage";

/** Longueur du trait quand la direction est connue, mais pas la distance. */
const SIGHT_M = 10;

export interface SurveyGarden {
  project: Project;
  catalog: Species[];
}

interface Props {
  observation: Observation;
  /** Absent tant que le jardin n'est pas lu. */
  garden?: SurveyGarden;
  onChange: (observation: Observation) => void;
}

const linkedPlants = ({ plant_ids }: Observation, garden?: SurveyGarden): Plant[] =>
  garden?.project.inventory.plants.filter(({ id }) => plant_ids.includes(id)) ?? [];

/** Raison de vérifier la plante reliée, ou une chaîne vide si elle est à jour. */
function checkReason(observation: Observation, garden?: SurveyGarden): string {
  const { plant_ids, linked_at, edited_at } = observation;
  if (!plant_ids.length) return "";
  if (garden && linkedPlants(observation, garden).length < plant_ids.length) {
    return "plante retirée du plan";
  }
  return linked_at && edited_at && Date.parse(edited_at) > Date.parse(linked_at)
    ? "relevé corrigé depuis le placement"
    : "";
}

function describeStatus(observation: Observation, garden?: SurveyGarden): string {
  const { plant_ids, processed_at } = observation;
  if (!plant_ids.length) return processed_at ? "Traité, sans plante reliée" : "À placer";
  const names = linkedPlants(observation, garden)
    .map(({ name }) => name)
    .join(", ");
  const reason = checkReason(observation, garden);
  if (reason) return `À vérifier : ${reason}${names && ` (${names})`}`;
  return `Sur le plan${names && ` : ${names}`}${processed_at ? "" : ", reste à traiter"}`;
}

const TO_PLACE = "to-place";
const DONE = "done";

/** État du relevé par rapport au plan, et choix de sa plante. */
export function PlacementStatus({ observation, garden, onChange }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { plant_ids, processed_at } = observation;
  const plants = garden?.project.inventory.plants ?? [];
  const linked = linkedPlants(observation, garden);
  const reason = checkReason(observation, garden);

  async function link(plantIds: string[], processed: boolean) {
    setBusy(true);
    setError("");
    try {
      onChange(await linkPlants(observation, plantIds, processed));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  // Plusieurs plantes, ou une plante retirée : aucun choix de la liste ne correspond.
  const single = plant_ids.length === 1 && linked.length === 1;
  const value = single ? plant_ids[0] : plant_ids.length ? "" : processed_at ? DONE : TO_PLACE;

  return (
    <>
      <p className={reason ? "outdated" : undefined}>
        <strong>{describeStatus(observation, garden)}</strong>
      </p>
      {reason && linked.length > 0 && (
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            link(
              linked.map(({ id }) => id),
              true,
            )
          }
        >
          C'est à jour sur le plan
        </button>
      )}
      {garden && (
        <details>
          <summary>{plant_ids.length ? "Changer de plante…" : "Relier à une plante…"}</summary>
          <label>
            Plante de ce relevé
            <select
              value={value}
              disabled={busy}
              onChange={({ target }) => {
                const plant = plants.find(({ id }) => id === target.value);
                void link(plant ? [plant.id] : [], plant !== undefined || target.value === DONE);
              }}
            >
              {value === "" && (
                <option value="" disabled>
                  {linked.length > 1 ? "Plusieurs plantes" : "Choisir…"}
                </option>
              )}
              <option value={TO_PLACE}>Aucune : à placer</option>
              <option value={DONE}>Aucune : relevé déjà traité</option>
              {plants.map(({ id, name }, index) => (
                <option key={id} value={id}>
                  {index + 1}. {name}
                </option>
              ))}
            </select>
          </label>
        </details>
      )}
      {error && <p role="alert">{error}</p>}
    </>
  );
}

/** Bloc à déplier : GPS, boussole, distance et mini-plan. */
export function ObservationPlace(props: Props) {
  const [open, setOpen] = useState(false);
  return (
    <details className="place" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Position et direction</summary>
      {/* Un plan par relevé serait lourd : il n'est dessiné qu'une fois déplié. */}
      {open && <Place {...props} />}
    </details>
  );
}

function Place({ observation, garden, onChange }: Props) {
  const { project_id, position } = observation;
  const [direction, setDirection] = useState(observation.direction);
  const [distance, setDistance] = useState(observation.distance_m?.toString() ?? "");
  const [here, setHere] = useState<Point>();
  const [hereError, setHereError] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const { latitude_deg, longitude_deg } = position ?? {};
  useEffect(() => {
    if (latitude_deg === undefined || longitude_deg === undefined) return;
    let stale = false;
    locatePoints(project_id, [{ latitude_deg, longitude_deg }])
      .then(([point]) => !stale && setHere(point))
      .catch((cause: Error) => !stale && setHereError(cause.message));
    return () => {
      stale = true;
    };
  }, [project_id, latitude_deg, longitude_deg]);

  async function save() {
    setBusy(true);
    setError("");
    try {
      onChange(await saveAim(observation, toAim(direction, distance)));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const parcel = garden?.project.plan?.parcel;
  const meters = within(distance, 200) ? Number(distance) : undefined;
  const sight =
    here && parcel && direction
      ? aimAt(here, direction.azimuth_deg, meters ?? SIGHT_M, parcel.north_angle_deg)
      : undefined;
  const target = meters === undefined ? undefined : sight;
  const linked = linkedPlants(observation, garden);
  const nearby = here && parcel && isNear(here, parcel.boundary);
  const place = ([x, y]: Point) => `x = ${formatNumber(x)} m, y = ${formatNumber(y)} m`;
  const changed =
    direction?.azimuth_deg !== observation.direction?.azimuth_deg ||
    direction?.source !== observation.direction?.source ||
    (distance ? Number(distance) : null) !== observation.distance_m;

  return (
    <>
      {position ? (
        <p>
          GPS : {position.latitude_deg.toFixed(6)}, {position.longitude_deg.toFixed(6)}, à ±{" "}
          {Math.round(position.accuracy_m)} m
        </p>
      ) : (
        <p>Pas de position GPS : la place ne peut pas être estimée.</p>
      )}
      {here && <p>Vous, sur le plan : {place(here)}</p>}
      {hereError && <p className="hint">Place sur le plan inconnue. {hereError}</p>}

      <AimFields
        direction={direction}
        distance={distance}
        disabled={busy}
        onDirection={setDirection}
        onDistance={setDistance}
      />
      {target && <p>Place estimée de la plante : {place(target)}</p>}
      {here &&
        linked.map(({ id, name, position_m }) => (
          <p key={id}>
            Sur le plan, « {name} » est à {formatNumber(distanceBetween(here, position_m))} m de
            vous.
          </p>
        ))}
      <button type="button" className="primary" disabled={busy || !changed} onClick={save}>
        Enregistrer la direction et la distance
      </button>
      {error && <p role="alert">{error}</p>}

      {here && parcel && !nearby && (
        <p className="hint">Ce relevé est à plus de 100 m du jardin : pas de plan.</p>
      )}
      {here && parcel && nearby && (
        <PlanView
          parcel={parcel}
          plants={linked.map((plant) => ({
            ...plant,
            kind: garden.catalog.find(({ id }) => id === plant.species_id)?.kind ?? "tree",
          }))}
          frame={sight ? [here, sight] : [here]}
        >
          <circle className="accuracy" cx={here[0]} cy={-here[1]} r={position!.accuracy_m} />
          {sight && <polyline className="trace" points={svgPoints([here, sight])} />}
          {target && <path className="trace-dots" d={dots([target])} />}
          <path className="trace-dots here" d={dots([here])} />
        </PlanView>
      )}
    </>
  );
}
