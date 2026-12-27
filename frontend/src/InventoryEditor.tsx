import { useEffect, useRef, useState } from "react";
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
import { formatNumber } from "./labels";
import { EditPanel, StepHead } from "./layout";
import { PhotoCanvas } from "./PhotoCanvas";
import { PlanView } from "./PlanView";
import { SaveBar } from "./SaveBar";
import { SpeciesOptions } from "./SpeciesOptions";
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

export const within = (value: string, max: number) => Number(value) > 0 && Number(value) <= max;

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
  /** Choix de l'utilisateur ; sinon la saisie est ouverte tant qu'aucune plante n'existe. */
  const [editing, setEditing] = useState<boolean>();
  const form = useRef<HTMLDivElement>(null);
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
  // La lecture montre les plantes enregistrées : la photo ne bouge pas pendant qu'on saisit dessous.
  const saved = project.inventory.plants;
  const shown = saved.find((plant) => plant.id === selectedId);
  const shownSpecies = catalog.find(({ id }) => id === shown?.species_id);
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

  function openForm() {
    setEditing(true);
    // Après l'ouverture du bloc.
    requestAnimationFrame(() => form.current?.scrollIntoView({ block: "center" }));
  }

  const planOf = (list: InventoryInput["plants"]) => (
    <PlanView
      parcel={parcel}
      plants={list.map((plant) => ({ ...plant, kind: kindOf(plant.species_id) }))}
      highlightedIds={[selectedId, hoveredId]}
      focusParcel
      onSelect={setSelectedId}
      onHover={setHoveredId}
    />
  );

  const listOf = (list: InventoryInput["plants"]) => (
    <ul className="inventory">
      {list.map((plant, index) => (
        <li
          key={plant.id}
          className={isHighlighted(plant.id) ? "highlighted" : undefined}
          onPointerEnter={() => setHoveredId(plant.id)}
          onPointerLeave={() => setHoveredId(undefined)}
        >
          <span className={`badge ${kindOf(plant.species_id)}`}>{index + 1}</span>
          <button
            type="button"
            aria-pressed={plant.id === selectedId}
            onClick={() => setSelectedId(plant.id)}
          >
            {plant.name || "Sans nom"}
          </button>{" "}
          <small>
            {formatNumber(plant.height_m)} m de haut, couronne{" "}
            {formatNumber(plant.crown_diameter_m)} m
          </small>
        </li>
      ))}
    </ul>
  );

  const speciesOptions = <SpeciesOptions catalog={catalog} />;

  const pixels = (points: Point[]) => points.map((point) => toPixels(point, calibration));

  return (
    <section>
      <StepHead title="Plantes">
        Pour ajouter une plante, ouvrez la saisie, choisissez une espèce, activez « Placer sur la photo », puis cliquez à l'emplacement du
        tronc ou au centre de la touffe. Cliquez une croix pour modifier la plante, glissez-la pour
        la déplacer. Les dimensions proposées sont indicatives : corrigez-les avec vos observations.
      </StepHead>
      {catalogError && <p role="alert">{catalogError}</p>}
      <div className="reading">
        {planOf(saved)}
        <div>
          {saved.length > 0 && (
            <div className="card plant-info" role="group" aria-label="Informations de la plante">
              {shown ? (
                <>
                  <h3>
                    {saved.indexOf(shown) + 1}. {shown.name}
                  </h3>
                  <span>
                    {shownSpecies?.name}
                    {shownSpecies?.latin_name && <em> ({shownSpecies.latin_name})</em>}, confiance :{" "}
                    {formatNumber(shown.confidence * 100, 0)} %
                  </span>
                  <span>
                    {formatNumber(shown.height_m)} m de haut, couronne{" "}
                    {formatNumber(shown.crown_diameter_m)} m
                  </span>
                  {selected ? (
                    <button type="button" onClick={openForm}>
                      Modifier cette plante
                    </button>
                  ) : (
                    <small>Suppression pas encore enregistrée.</small>
                  )}
                </>
              ) : (
                <span className="hint">Choisissez une plante pour voir ses informations.</span>
              )}
            </div>
          )}
          <h3>Inventaire ({saved.length})</h3>
          {saved.length === 0 && <p>Aucune plante enregistrée pour l'instant.</p>}
          {listOf(saved)}
        </div>
      </div>
      <EditPanel
        title={saved.length > 0 ? "Modifier les plantes" : "Placer des plantes"}
        open={editing ?? saved.length === 0}
        onOpen={setEditing}
        disabled={saveState.saving}
      >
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
              <div className="card" role="group" aria-label="Fiche de la plante" ref={form}>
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
            {saveState.dirty && (
              <>
                <h3>Plantes avant enregistrement ({plants.length})</h3>
                {listOf(inventory.plants)}
              </>
            )}
          </div>
          <div>
            {saveState.dirty && !issue && (
              <>
                <h3>Aperçu avant enregistrement</h3>
                {planOf(inventory.plants)}
              </>
            )}
          </div>
        </div>
      </EditPanel>
      <SaveBar
        label="Enregistrer les plantes"
        savedLabel="Plantes enregistrées"
        state={saveState}
        issue={issue}
        saved={saved.length > 0}
        onSave={() => saveState.save(() => saveInventory(project.id, inventory))}
      />
    </section>
  );
}
