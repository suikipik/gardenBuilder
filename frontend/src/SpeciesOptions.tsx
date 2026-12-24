import type { PlantKind, Species } from "./api";
import { KIND_LABELS } from "./labels";

/** Espèces du catalogue, groupées par type, à placer dans un `<select>`. */
export function SpeciesOptions({ catalog }: { catalog: Species[] }) {
  return (Object.keys(KIND_LABELS) as PlantKind[]).map((kind) => (
    <optgroup key={kind} label={KIND_LABELS[kind]}>
      {catalog
        .filter((species) => species.kind === kind)
        .map((species) => (
          <option key={species.id} value={species.id}>
            {species.name}
          </option>
        ))}
    </optgroup>
  ));
}
