import { useEffect, useState } from "react";
import {
  type InventoryInput,
  listSpecies,
  photoUrl,
  type PlantKind,
  type Project,
  saveInventory,
  type Species,
} from "./api";
import { Drawing } from "./Drawing";
import { metersPerPixel, type Point, toMeters, toPixels } from "./geometry";
import { formatNumber, KIND_LABELS } from "./labels";
import { PhotoCanvas } from "./PhotoCanvas";
import { PlanView } from "./PlanView";
import { SaveBar } from "./SaveBar";
import { useSave } from "./useSave";

/** Plante en cours d'édition. Placée en pixels : elle suit la photo si l'échelle est corrigée. */
interface PlantDraft {
  id: string;
  speciesId: string;
  name: string;
  point: Point;
  height: string;
  crown: string;
  /** En pourcentage. */
  confidence: number;
}

function toDrafts({ plan, inventory }: Project): PlantDraft[] {
  return inventory.plants.map((plant) => ({
    id: plant.id,
    speciesId: plant.species_id,
    name: plant.name,
    point: toPixels(plant.position_m, plan!.calibration),
    height: String(plant.height_m),
    crown: String(plant.crown_diameter_m),
    confidence: Math.round(plant.confidence * 100),
  }));
}

const within = (value: string, max: number) => Number(value) > 0 && Number(value) <= max;

/** Renvoie ce qui manque à une plante, ou une chaîne vide si elle est complète. */
function problem(plant: PlantDraft): string {
  if (!plant.name.trim()) return "Donnez un nom à chaque plante.";
  if (!within(plant.height, 80)) return `${plant.name} : indiquez une hauteur entre 0 et 80 m.`;
  if (!within(plant.crown, 60)) return `${plant.name} : indiquez une couronne entre 0 et 60 m.`;
  return "";
}

interface Props {
  project: Project;
  onSaved: (project: Project) => void;
}

export function InventoryEditor({ project, onSaved }: Props) {
  const [catalog, setCatalog] = useState<Species[]>([]);
  const [catalogError, setCatalogError] = useState("");
  const [plants, setPlants] = useState(() => toDrafts(project));
  const [speciesId, setSpeciesId] = useState("");
  const [placing, setPlacing] = useState(false);
  const [selectedId, setSelectedId] = useState<string>();
  const [hoveredId, setHoveredId] = useState<string>();
  const saveState = useSave(onSaved);

  useEffect(() => {
    const controller = new AbortController();
    listSpecies(controller.signal)
      .then((species) => {
        setCatalog(species);
        setSpeciesId(species[0]!.id);
      })
      .catch((cause: Error) => {
        if (!controller.signal.aborted) setCatalogError(cause.message);
      });
    return () => controller.abort();
  }, []);

  const photo = project.photo!;
  const { calibration, parcel } = project.plan!;
  const scale = metersPerPixel(calibration);
  const kindOf = (id: string): PlantKind =>
    catalog.find((species) => species.id === id)?.kind ?? "tree";
  const isHighlighted = (id: string) => id === selectedId || id === hoveredId;
  const selected = plants.find((plant) => plant.id === selectedId);
  const issue = plants.map(problem).find(Boolean) ?? "";

  const inventory: InventoryInput = {
    schema_version: "1.0",
    plants: plants.map((plant) => ({
      id: plant.id,
      species_id: plant.speciesId,
      name: plant.name.trim(),
      position_m: toMeters(plant.point, calibration),
      height_m: Number(plant.height),
      crown_diameter_m: Number(plant.crown),
      confidence: plant.confidence / 100,
      source: "manual",
    })),
  };

  function update(id: string, change: Partial<PlantDraft>) {
    setPlants((current) =>
      current.map((plant) => (plant.id === id ? { ...plant, ...change } : plant)),
    );
    saveState.markDirty();
  }

  function clickPhoto(point: Point) {
    const species = catalog.find(({ id }) => id === speciesId);
    if (!placing || !species) {
      setSelectedId(undefined);
      return;
    }
    const id = `plant-${crypto.randomUUID()}`;
    const rank = plants.filter((plant) => plant.speciesId === species.id).length + 1;
    setPlants((current) => [
      ...current,
      {
        id,
        speciesId: species.id,
        name: `${species.name} ${rank}`,
        point,
        height: String(species.default_height_m),
        crown: String(species.default_crown_diameter_m),
        confidence: species.latin_name ? 75 : 0,
      },
    ]);
    setSelectedId(id);
    saveState.markDirty();
  }

  function remove(id: string) {
    setPlants((current) => current.filter((plant) => plant.id !== id));
    setSelectedId(undefined);
    saveState.markDirty();
  }

  const speciesOptions = (Object.keys(KIND_LABELS) as PlantKind[]).map((kind) => (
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

  const pixels = (points: Point[]) => points.map((point) => toPixels(point, calibration));

  return (
    <section>
      <h2>Plantes</h2>
      <p className="hint">
        Choisissez une espèce, activez « Placer sur la photo », puis cliquez à l'emplacement du
        tronc ou au centre de la touffe. Cliquez une croix pour modifier la plante, glissez-la pour
        la déplacer. Les dimensions proposées sont indicatives : corrigez-les avec vos observations.
      </p>
      {catalogError && <p role="alert">{catalogError}</p>}
      <fieldset className="editor" disabled={saveState.saving}>
        <div inert={saveState.saving}>
          <div className="toolbar">
            <label>
              Espèce à placer
              <select value={speciesId} onChange={(event) => setSpeciesId(event.target.value)}>
                {speciesOptions}
              </select>
            </label>
            <button
              type="button"
              aria-pressed={placing}
              disabled={!speciesId}
              onClick={() => setPlacing(!placing)}
            >
              Placer sur la photo
            </button>
          </div>
          <PhotoCanvas
            photo={photo}
            src={photoUrl(project.id, photo)}
            cursor={placing ? "crosshair" : "default"}
            handles={plants.map((plant, index) => ({
              id: plant.id,
              point: plant.point,
              selected: isHighlighted(plant.id),
              label: String(index + 1),
            }))}
            onAdd={clickPhoto}
            onSelect={setSelectedId}
            onMove={(id, point) => update(id, { point })}
          >
            <Drawing
              shapes={[
                {
                  id: "boundary",
                  className: "boundary",
                  points: pixels(parcel.boundary),
                  closed: true,
                },
                ...parcel.watercourses.map(({ id, path, width_m }) => ({
                  id,
                  className: "stream",
                  points: pixels(path),
                  closed: false,
                  width: width_m / scale,
                })),
              ]}
            />
            {plants.map((plant) => (
              <circle
                key={plant.id}
                className={`crown ${kindOf(plant.speciesId)}${isHighlighted(plant.id) ? " selected" : ""}`}
                cx={plant.point[0]}
                cy={plant.point[1]}
                r={Math.max(0, Number(plant.crown)) / 2 / scale}
              />
            ))}
          </PhotoCanvas>
        </div>
        <div className="settings">
          <div>
            {selected && (
              <div className="card" role="group" aria-label="Fiche de la plante">
                <h3>Plante n° {plants.indexOf(selected) + 1}</h3>
                <label>
                  Nom
                  <input
                    value={selected.name}
                    maxLength={120}
                    onChange={(event) => update(selected.id, { name: event.target.value })}
                  />
                </label>
                <label>
                  Espèce
                  <select
                    value={selected.speciesId}
                    onChange={(event) => update(selected.id, { speciesId: event.target.value })}
                  >
                    {speciesOptions}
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
                      value={selected.height}
                      onChange={(event) => update(selected.id, { height: event.target.value })}
                    />
                  </label>
                  <label>
                    Diamètre de la couronne (m)
                    <input
                      type="number"
                      min="0"
                      max="60"
                      step="any"
                      value={selected.crown}
                      onChange={(event) => update(selected.id, { crown: event.target.value })}
                    />
                  </label>
                </div>
                <label>
                  Confiance dans l'espèce : {selected.confidence} %
                  <input
                    type="range"
                    min="0"
                    max="100"
                    step="5"
                    value={selected.confidence}
                    onChange={(event) =>
                      update(selected.id, { confidence: Number(event.target.value) })
                    }
                  />
                </label>
                <button type="button" onClick={() => remove(selected.id)}>
                  Supprimer cette plante
                </button>
              </div>
            )}
            <h3>Inventaire ({plants.length})</h3>
            {plants.length === 0 && <p>Aucune plante placée pour l'instant.</p>}
            <ul className="inventory">
              {plants.map((plant, index) => (
                <li
                  key={plant.id}
                  className={isHighlighted(plant.id) ? "highlighted" : undefined}
                  onPointerEnter={() => setHoveredId(plant.id)}
                  onPointerLeave={() => setHoveredId(undefined)}
                >
                  <span className={`badge ${kindOf(plant.speciesId)}`}>{index + 1}</span>
                  <button
                    type="button"
                    aria-pressed={plant.id === selectedId}
                    onClick={() => setSelectedId(plant.id)}
                  >
                    {plant.name || "Sans nom"}
                  </button>{" "}
                  <small>
                    {formatNumber(Number(plant.height))} m de haut, couronne{" "}
                    {formatNumber(Number(plant.crown))} m
                  </small>
                </li>
              ))}
            </ul>
          </div>
          <div>
            {issue ? (
              <p className="next-step">{issue}</p>
            ) : (
              <PlanView
                parcel={parcel}
                plants={inventory.plants.map((plant) => ({
                  ...plant,
                  kind: kindOf(plant.species_id),
                }))}
                highlightedIds={[selectedId, hoveredId]}
                focusParcel
                onSelect={setSelectedId}
                onHover={setHoveredId}
              />
            )}
            <SaveBar
              label="Enregistrer les plantes"
              savedLabel="Plantes enregistrées"
              state={saveState}
              ready={!issue}
              saved={project.inventory.plants.length > 0}
              onSave={() => saveState.save(() => saveInventory(project.id, inventory))}
            />
          </div>
        </div>
      </fieldset>
    </section>
  );
}
