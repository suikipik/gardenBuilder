import { type FormEvent, useEffect, useState } from "react";
import { createProject, listProjects, type ProjectListItem } from "./api";

export function HomePage() {
  const [projects, setProjects] = useState<ProjectListItem[]>();
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    listProjects(controller.signal)
      .then(setProjects)
      .catch((cause: Error) => {
        if (!controller.signal.aborted) setError(cause.message);
      });
    return () => controller.abort();
  }, []);

  async function create(event: FormEvent) {
    event.preventDefault();
    setCreating(true);
    setError("");
    try {
      const project = await createProject(name);
      window.location.hash = `#/projects/${project.id}`;
    } catch (cause) {
      setError((cause as Error).message);
      setCreating(false);
    }
  }

  return (
    <>
      <h1 className="brand">
        <img src="/logo.svg" alt="" />
        Garden Builder
      </h1>
      <p>Une photo de votre jardin devient un plan à l'échelle.</p>
      <form className="toolbar" onSubmit={create}>
        <label>
          Nom du jardin
          <input
            value={name}
            maxLength={120}
            required
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <button className="primary" disabled={creating || !name.trim()}>
          Créer le jardin
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      {projects && (
        <section>
          <h2>Mes jardins</h2>
          {projects.length === 0 && <p>Aucun jardin pour l'instant.</p>}
          <ul>
            {projects.map((project) => (
              <li key={project.id}>
                <a href={`#/projects/${project.id}${project.has_plan ? "/overview" : ""}`}>
                  {project.name}
                </a>{" "}
                <a href={`#/survey/${project.id}`}>Relevé sur place</a>{" "}
                <small>modifié le {new Date(project.updated_at).toLocaleString("fr-FR")}</small>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
