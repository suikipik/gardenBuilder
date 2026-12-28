import { type PointerEvent, useEffect, useRef, useState } from "react";
import type { ObservationAim, ObservationDirection } from "./api";
import { measureHeading } from "./capture";
import { wholeDegrees } from "./geometry";
import { within } from "./InventoryEditor";

const MAX_DISTANCE_M = 200;

const SOURCES: Record<ObservationDirection["source"], string> = {
  photo: "lue dans la photo",
  compass: "boussole du téléphone",
  manual: "réglée par vous",
};
const WINDS = ["nord", "nord-est", "est", "sud-est", "sud", "sud-ouest", "ouest", "nord-ouest"];

export const describeDirection = ({ azimuth_deg, source }: ObservationDirection) =>
  `${Math.round(azimuth_deg)}°, vers le ${WINDS[Math.round(azimuth_deg / 45) % 8]}, ${SOURCES[source]}`;

/** Direction et distance à enregistrer ; refuse une distance hors limites. */
export function toAim(direction: ObservationDirection | null, distance: string): ObservationAim {
  if (distance && !within(distance, MAX_DISTANCE_M)) {
    throw new Error(`Indiquez une distance entre 0 et ${MAX_DISTANCE_M} m.`);
  }
  return { direction, distance_m: distance ? Number(distance) : null };
}

/** Cadran, nord en haut : l'aiguille suit le doigt. Le champ en degrés sert d'équivalent clavier. */
function Compass({
  azimuth,
  disabled,
  onTurn,
}: {
  azimuth?: number;
  disabled: boolean;
  onTurn: (azimuth: number) => void;
}) {
  function turn(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const x = event.clientX - box.left - box.width / 2;
    const y = event.clientY - box.top - box.height / 2;
    // Au centre, la direction n'a pas de sens.
    if (Math.hypot(x, y) > 8) onTurn(wholeDegrees((Math.atan2(x, -y) * 180) / Math.PI));
  }
  return (
    <svg
      className="compass"
      viewBox="-50 -50 100 100"
      aria-hidden="true"
      onPointerDown={(event) => {
        if (disabled) return;
        event.currentTarget.setPointerCapture(event.pointerId);
        turn(event);
      }}
      onPointerMove={(event) => {
        if (!disabled && event.currentTarget.hasPointerCapture(event.pointerId)) turn(event);
      }}
    >
      <circle r="48" />
      <text y="-34">N</text>
      <text x="38" y="4">
        E
      </text>
      <text y="42">S</text>
      <text x="-38" y="4">
        O
      </text>
      {azimuth !== undefined && (
        <path transform={`rotate(${azimuth})`} d="M0 -30L7 12L0 6L-7 12Z" />
      )}
    </svg>
  );
}

/** Direction et distance de la plante, vues du téléphone. */
export function AimFields({
  direction,
  distance,
  disabled,
  onDirection,
  onDistance,
}: {
  direction: ObservationDirection | null;
  distance: string;
  disabled: boolean;
  onDirection: (direction: ObservationDirection | null) => void;
  onDistance: (distance: string) => void;
}) {
  const [measuring, setMeasuring] = useState(false);
  const [error, setError] = useState("");
  const leaving = useRef<AbortController>(null);
  useEffect(() => {
    const controller = new AbortController();
    leaving.current = controller;
    return () => controller.abort();
  }, []);

  const blocked = disabled || measuring;
  const turn = (azimuth_deg: number) => onDirection({ azimuth_deg, source: "manual" });

  async function measure() {
    const { signal } = leaving.current!;
    setMeasuring(true);
    setError("");
    try {
      onDirection({ azimuth_deg: await measureHeading(signal), source: "compass" });
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setMeasuring(false);
    }
  }

  return (
    <div className="aim">
      <p>Direction : {direction ? describeDirection(direction) : "à régler"}</p>
      <Compass azimuth={direction?.azimuth_deg} disabled={blocked} onTurn={turn} />
      <p className="hint">
        Tournez l'aiguille au doigt, de vous vers la plante. Ou visez la plante, téléphone tenu
        comme pour une photo. Une boussole de téléphone se trompe parfois beaucoup : vérifiez.
      </p>
      <div className="toolbar">
        <button type="button" disabled={blocked} onClick={measure}>
          {measuring ? "Mesure, continuez de viser…" : "Utiliser la boussole du téléphone"}
        </button>
        {direction && (
          <button type="button" disabled={blocked} onClick={() => onDirection(null)}>
            Effacer la direction
          </button>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="fields">
        <label>
          Direction (°)
          <input
            type="number"
            min="0"
            max="359"
            value={direction ? Math.round(direction.azimuth_deg) : ""}
            disabled={blocked}
            onChange={({ target: { value } }) =>
              value === "" ? onDirection(null) : turn(wholeDegrees(Number(value)))
            }
          />
        </label>
        <label>
          Distance jusqu'à la plante (m)
          <input
            type="number"
            min="0"
            max={MAX_DISTANCE_M}
            step="any"
            value={distance}
            disabled={disabled}
            onChange={(event) => onDistance(event.target.value)}
          />
        </label>
      </div>
    </div>
  );
}
