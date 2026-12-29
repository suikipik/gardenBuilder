import type { ThicketSpecies } from "./api";
import { formatNumber, THICKET_SPECIES, THICKETS } from "./labels";

/** Saisie en cours ; une hauteur vide laisse la valeur courante de l'espèce. */
export interface Thicket {
  species: ThicketSpecies | "";
  height: string;
}

export const thicketHeightIssue = ({ species, height }: Thicket) =>
  species && height.trim() !== "" && !(Number(height) >= 0.2 && Number(height) <= 5)
    ? "Indiquez une hauteur de végétation entre 0,2 et 5 m."
    : "";

/** Champs du contrat ; `null` efface l'espèce et la hauteur. */
export const thicketFields = ({ species, height }: Thicket) => ({
  species_id: species || null,
  height_m: species && height.trim() !== "" ? Number(height) : null,
});

interface Props {
  thicket: Thicket;
  /** Texte du choix vide. */
  empty: string;
  /** Le choix vide reste possible. */
  optional?: boolean;
  disabled?: boolean;
  onChange: (change: Partial<Thicket>) => void;
}

/** Espèce dominante et hauteur d'une zone de broussailles. */
export function ThicketFields({ thicket, empty, optional, disabled, onChange }: Props) {
  const { species, height } = thicket;
  return (
    <div className="fields">
      <label>
        Espèce dominante
        <select
          value={species}
          disabled={disabled}
          onChange={(event) => onChange({ species: event.target.value as Thicket["species"] })}
        >
          <option value="" disabled={!optional}>
            {empty}
          </option>
          {THICKET_SPECIES.map((id) => (
            <option key={id} value={id}>
              {THICKETS[id].label}
            </option>
          ))}
        </select>
      </label>
      {species && (
        <label>
          Hauteur (m)
          <input
            type="number"
            min="0.2"
            max="5"
            step="any"
            placeholder={formatNumber(THICKETS[species].height_m)}
            value={height}
            disabled={disabled}
            onChange={(event) => onChange({ height: event.target.value })}
          />
        </label>
      )}
    </div>
  );
}
