interface Props {
  label: string;
  savedLabel: string;
  state: { dirty: boolean; saving: boolean; error: string };
  /** Ce qui empêche d'enregistrer, ou une chaîne vide. */
  issue: string;
  /** Vrai si une version a déjà été enregistrée. */
  saved: boolean;
  onSave: () => void;
}

/** Reste collée en bas de l'écran tant qu'il y a quelque chose à enregistrer. */
export function SaveBar({ label, savedLabel, state, issue, saved, onSave }: Props) {
  const { dirty, saving, error } = state;
  const active = dirty || saving || issue !== "";
  return (
    <div className={active ? "savebar sticky" : "savebar"}>
      {error && <p role="alert">{error}</p>}
      <div className="toolbar">
        {active && (
          <button
            type="button"
            className="primary"
            disabled={issue !== "" || !dirty || saving}
            onClick={onSave}
          >
            {label}
          </button>
        )}
        <span role="status">
          {saving
            ? "Enregistrement…"
            : issue || (dirty ? "Modifications non enregistrées" : saved && savedLabel)}
        </span>
      </div>
    </div>
  );
}
