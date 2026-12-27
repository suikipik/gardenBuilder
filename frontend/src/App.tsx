import { useSyncExternalStore } from "react";
import { HomePage } from "./HomePage";
import { ProjectPage, type Step } from "./ProjectPage";
import { lastSurvey, SurveyPage } from "./SurveyPage";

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

  // L'appli installée s'ouvre sur `#/survey` : le relevé du dernier jardin visité.
  const survey = /^#\/survey(?:\/([\w-]+))?$/.exec(hash);
  const surveyId = survey && (survey[1] ?? lastSurvey());

  return (
    <main>
      {surveyId ? (
        <SurveyPage key={surveyId} projectId={surveyId} />
      ) : projectId ? (
        <ProjectPage key={projectId} id={projectId} step={step as Step} itemId={itemId} />
      ) : (
        <HomePage />
      )}
    </main>
  );
}
