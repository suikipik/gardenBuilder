import type { HorizonState, Parcel } from "./api";
import { horizonLabel, SUNS } from "./labels";

interface SunSelectProps {
  /** Rang dans `SUNS`. */
  value: number;
  disabled?: boolean;
  onChange: (index: number) => void;
}

export function SunSelect({ value, disabled, onChange }: SunSelectProps) {
  return (
    <label>
      Soleil
      <select
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(Number(event.target.value))}
      >
        {SUNS.map(({ label }, index) => (
          <option key={label} value={index}>
            {label}
          </option>
        ))}
      </select>
    </label>
  );
}

interface HorizonPickerProps {
  states: HorizonState[];
  value: number;
  onChange: (years: number) => void;
}

export function HorizonPicker({ states, value, onChange }: HorizonPickerProps) {
  return (
    <div className="toolbar" role="group" aria-label="Horizon">
      {states.map(({ horizon_years: years }) => (
        <button
          key={years}
          type="button"
          aria-pressed={years === value}
          onClick={() => onChange(years)}
        >
          {horizonLabel(years)}
        </button>
      ))}
    </div>
  );
}

/** Limite du calcul, à dire dès que le jardin a un relief. */
export function FlatShadowHint({ parcel }: { parcel: Parcel }) {
  if (!parcel.terrain) return null;
  return (
    <p className="hint">
      Les ombres sont calculées sur un sol plat : sur une pente, leur longueur réelle peut être très
      différente.
    </p>
  );
}
