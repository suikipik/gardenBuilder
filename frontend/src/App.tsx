import { useSyncExternalStore } from "react";
import { AssistantPage } from "./AssistantPage";
import { HomePage } from "./HomePage";
import { ProjectPage, type Step } from "./ProjectPage";
import { lastSurvey, SurveyPage } from "./SurveyPage";
import { TracePage } from "./TracePage";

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

  const [, assistantId] = /^#\/assistant\/([\w-]+)$/.exec(hash) ?? [];
  const [, traceId] = /^#\/trace\/([\w-]+)$/.exec(hash) ?? [];

  return (
    <main>
      {assistantId ? (
        <AssistantPage key={assistantId} projectId={assistantId} />
      ) : traceId ? (
        <TracePage key={traceId} projectId={traceId} />
      ) : surveyId ? (
        <SurveyPage key={surveyId} projectId={surveyId} />
      ) : projectId ? (
        <ProjectPage key={projectId} id={projectId} step={step as Step} itemId={itemId} />
      ) : (
        <HomePage />
      )}
    </main>
  );
}
