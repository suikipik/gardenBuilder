interface Props {
  label: string;
  savedLabel: string;
  state: { dirty: boolean; saving: boolean; error: string };
  ready: boolean;
  /** Vrai si une version a déjà été enregistrée. */
  saved: boolean;
  onSave: () => void;
}

export function SaveBar({ label, savedLabel, state, ready, saved, onSave }: Props) {
  const { dirty, saving, error } = state;
  return (
    <>
      <div className="toolbar">
        <button
          type="button"
          className="primary"
          disabled={!ready || !dirty || saving}
          onClick={onSave}
        >
          {label}
        </button>
        <span role="status">
          {saving
            ? "Enregistrement…"
            : dirty
              ? "Modifications non enregistrées"
              : saved && savedLabel}
        </span>
      </div>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
