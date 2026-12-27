import { type ChangeEvent, useEffect, useRef, useState } from "react";
import { getProject, type Project, uploadPhoto } from "./api";
import { InventoryEditor } from "./InventoryEditor";
import { OverviewView } from "./OverviewView";
import { PlanEditor } from "./PlanEditor";
import { RenderView } from "./RenderView";
import { ScenarioView } from "./ScenarioView";
import { SimulationView } from "./SimulationView";

export type Step = "plan" | "plants" | "simulation" | "scenarios" | "renders" | "overview";

const STEPS: { step: Step; label: string }[] = [
  { step: "plan", label: "1. Plan" },
  { step: "plants", label: "2. Plantes" },
  { step: "simulation", label: "3. Évolution" },
  { step: "scenarios", label: "4. Scénarios" },
  { step: "renders", label: "5. 3D" },
  { step: "overview", label: "Synthèse" },
];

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
  const steps = useRef<HTMLElement>(null);
  const hasPlan = Boolean(project?.plan);

  // Une étape s'ouvre sur sa vue, avec son lien visible dans la ligne qui défile.
  useEffect(() => {
    window.scrollTo(0, 0);
    const nav = steps.current;
    const link = nav?.querySelector<HTMLElement>("[aria-current]");
    if (nav && link) nav.scrollLeft = link.offsetLeft - (nav.clientWidth - link.offsetWidth) / 2;
  }, [step, hasPlan]);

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
      <header className="topbar">
        <div className="topline">
          <a href="#/" aria-label="Tous les jardins">
            ←
          </a>
          <h1>{project?.name}</h1>
          <a href={`#/survey/${id}`}>Relevé</a>
          <a href={`#/assistant/${id}`}>Claude</a>
        </div>
        {hasPlan && (
          <nav className="steps" aria-label="Étapes" ref={steps}>
            {STEPS.map(({ step: each, label }) => (
              <a
                key={each}
                href={`#/projects/${id}${each === "plan" ? "" : `/${each}`}`}
                aria-current={step === each ? "step" : undefined}
              >
                {label}
              </a>
            ))}
          </nav>
        )}
      </header>
      {error && <p role="alert">{error}</p>}
      {!project && !error && <p>Chargement…</p>}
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
