import { useSyncExternalStore } from "react";
import { HomePage } from "./HomePage";
import { ProjectPage, type Step } from "./ProjectPage";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const [, projectId, step = "plan", itemId] =
    /^#\/projects\/([\w-]+)(?:\/(plants|simulation|scenarios|renders|overview)(?:\/([\w-]+))?)?$/.exec(
      hash,
    ) ?? [];

  return (
    <main>
      {projectId ? (
        <ProjectPage key={projectId} id={projectId} step={step as Step} itemId={itemId} />
      ) : (
        <HomePage />
      )}
    </main>
  );
}
