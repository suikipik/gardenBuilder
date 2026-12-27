import { type ChangeEvent, useEffect, useState } from "react";
import { getProject, type Project, uploadPhoto } from "./api";
import { InventoryEditor } from "./InventoryEditor";
import { OverviewView } from "./OverviewView";
import { PlanEditor } from "./PlanEditor";
import { RenderView } from "./RenderView";
import { ScenarioView } from "./ScenarioView";
import { SimulationView } from "./SimulationView";

export type Step = "plan" | "plants" | "simulation" | "scenarios" | "renders" | "overview";

interface Props {
  id: string;
  step: Step;
  /** Objet à ouvrir dans l'étape : un rendu. */
  itemId?: string;
}

export function ProjectPage({ id, step, itemId }: Props) {
  const [project, setProject] = useState<Project>();
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    getProject(id, controller.signal)
      .then(setProject)
      .catch((cause: Error) => {
        if (!controller.signal.aborted) setError(cause.message);
      });
    return () => controller.abort();
  }, [id]);

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;
    setUploading(true);
    setError("");
    try {
      setProject(await uploadPhoto(id, file));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      input.value = "";
      setUploading(false);
    }
  }

  return (
    <>
      <p>
        <a href="#/">← Tous les jardins</a> · <a href={`#/survey/${id}`}>Relevé sur place</a> ·{" "}
        <a href={`#/assistant/${id}`}>Parler à Claude</a>
      </p>
      {project && <h1>{project.name}</h1>}
      {error && <p role="alert">{error}</p>}
      {!project && !error && <p>Chargement…</p>}
      {project?.plan && (
        <nav className="toolbar" aria-label="Étapes">
          <a href={`#/projects/${id}`} aria-current={step === "plan" ? "step" : undefined}>
            1. Plan
          </a>
          <a href={`#/projects/${id}/plants`} aria-current={step === "plants" ? "step" : undefined}>
            2. Plantes
          </a>
          <a
            href={`#/projects/${id}/simulation`}
            aria-current={step === "simulation" ? "step" : undefined}
          >
            3. Évolution
          </a>
          <a
            href={`#/projects/${id}/scenarios`}
            aria-current={step === "scenarios" ? "step" : undefined}
          >
            4. Scénarios
          </a>
          <a
            href={`#/projects/${id}/renders`}
            aria-current={step === "renders" ? "step" : undefined}
          >
            5. 3D
          </a>
          <a
            href={`#/projects/${id}/overview`}
            aria-current={step === "overview" ? "step" : undefined}
          >
            Synthèse
          </a>
        </nav>
      )}
      {project && !project.plan && (
        <section>
          <label>
            {project.photo ? "Remplacer la photo" : "Importer une photo du jardin"}
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              disabled={uploading}
              onChange={upload}
            />
          </label>
          <p className="hint">
            {uploading
              ? "Import en cours…"
              : "JPEG, PNG ou WebP, 25 Mo maximum. Elle ne pourra plus être remplacée une fois le plan enregistré."}
          </p>
        </section>
      )}
      {/* La clé repart d'un brouillon vide si la photo change : les pixels ne correspondent plus. */}
      {project?.photo && (
        <div key={project.photo.id} hidden={project.plan !== null && step !== "plan"}>
          <PlanEditor project={project} onSaved={setProject} />
        </div>
      )}
      {/* Les étapes de saisie restent montées : changer d'étape ne perd aucune saisie. */}
      {project?.plan && (
        <div hidden={step !== "plants"}>
          <InventoryEditor project={project} onSaved={setProject} />
        </div>
      )}
      {project?.plan && step === "simulation" && <SimulationView project={project} />}
      {project?.plan && <ScenarioView project={project} active={step === "scenarios"} />}
      {project?.plan && step === "renders" && (
        <RenderView key={itemId} project={project} renderId={itemId} />
      )}
      {project?.plan && step === "overview" && <OverviewView project={project} />}
    </>
  );
}
