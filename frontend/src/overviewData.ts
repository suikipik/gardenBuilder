/** Fraîcheur et anomalies des résultats, pour la page de synthèse. */

import type { Change, Overview, RenderOverview } from "./api";

const CHANGE_LABELS: Record<Change, string> = {
  GARDEN: "jardin modifié",
  ENGINE: "nouveau moteur",
  GENERATOR: "nouveau générateur 3D",
  ASSETS: "nouveaux modèles 3D",
};

export interface Freshness {
  state: "current" | "outdated" | "replaced";
  label: string;
}

const outdated = (reasons: string[]): Freshness =>
  reasons.length
    ? { state: "outdated", label: `À refaire : ${reasons.join(", ")}` }
    : { state: "current", label: "À jour" };

export const REPLACED: Freshness = { state: "replaced", label: "Remplacé par un plus récent" };

export const freshness = (changes: Change[]) =>
  outdated(changes.map((change) => CHANGE_LABELS[change]));

/** Anomalies d'un rendu : échec, lien rompu ou fichier qui ne correspond plus au manifest. */
export function renderProblems({ source, scene, error }: RenderOverview): string[] {
  return [
    ...(error ? [`${error.message} (code ${error.code})`] : []),
    ...(source === "missing" ? ["Simulation d'origine introuvable."] : []),
    ...(scene === "missing" ? ["Fichier de la scène introuvable."] : []),
    ...(scene === "altered" ? ["Fichier de la scène modifié depuis sa création."] : []),
  ];
}

/**
 * Seul le rendu le plus récent de chaque futur et horizon peut être à refaire : les autres font
 * partie de l'historique. `renders` va du plus récent au plus ancien.
 */
export function renderFreshness(renders: RenderOverview[]): Freshness[] {
  const seen = new Set<string>();
  return renders.map(({ scenario_id, horizon_years, changes, source }) => {
    const key = `${scenario_id} ${horizon_years}`;
    if (seen.has(key)) return REPLACED;
    seen.add(key);
    return outdated([
      ...changes.map((change) => CHANGE_LABELS[change]),
      ...(changes.length === 0 && source === "superseded" ? ["calcul relancé depuis"] : []),
    ]);
  });
}

/** Vrai si un résultat affiché comme actuel ne l'est plus, ou si sa scène est inutilisable. */
export function needsReplay({ simulations, scenarios, renders }: Overview): boolean {
  const states = renderFreshness(renders);
  return (
    [...simulations.slice(0, 1), ...scenarios.map(({ variant }) => variant)].some(
      ({ changes }) => changes.length > 0,
    ) ||
    renders.some(
      (render, index) =>
        states[index]!.state === "outdated" ||
        (states[index]!.state === "current" && renderProblems(render).length > 0),
    )
  );
}
