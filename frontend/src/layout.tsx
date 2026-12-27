import type { ReactNode } from "react";

interface StepHeadProps {
  title: string;
  /** Texte d'aide, replié par défaut. */
  children: ReactNode;
}

export function StepHead({ title, children }: StepHeadProps) {
  return (
    <div className="step-head">
      <h2>{title}</h2>
      <Help>{children}</Help>
    </div>
  );
}

export function Help({ children }: { children: ReactNode }) {
  return (
    <details>
      <summary>Aide</summary>
      <p className="hint">{children}</p>
    </details>
  );
}

interface EditPanelProps {
  title: string;
  open: boolean;
  onOpen: (open: boolean) => void;
  /** Verrouille la saisie, par exemple pendant l'enregistrement. */
  disabled?: boolean;
  children: ReactNode;
}

/** Bloc de saisie sous la lecture. Replié, son contenu reste monté : aucune saisie n'est perdue. */
export function EditPanel({ title, open, onOpen, disabled, children }: EditPanelProps) {
  return (
    <details className="panel" open={open}>
      <summary
        onClick={(event) => {
          event.preventDefault();
          onOpen(!open);
        }}
      >
        {title}
      </summary>
      <fieldset className="editor" disabled={disabled}>
        {children}
      </fieldset>
    </details>
  );
}

/** Ramène aux résultats après une action lancée depuis le bas de la page. */
export function showResults() {
  window.scrollTo({ top: 0 });
}
