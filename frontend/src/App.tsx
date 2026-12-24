import { useSyncExternalStore } from "react";
import { HomePage } from "./HomePage";
import { ProjectPage } from "./ProjectPage";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const [, projectId, plants] = /^#\/projects\/([\w-]+)(\/plants)?$/.exec(hash) ?? [];

  return (
    <main>
      {projectId ? (
        <ProjectPage key={projectId} id={projectId} step={plants ? "plants" : "plan"} />
      ) : (
        <HomePage />
      )}
    </main>
  );
}
