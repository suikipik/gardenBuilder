import { useState } from "react";
import type { Project } from "./api";

/** État d'un formulaire enregistré explicitement : modifié, en cours, en erreur. */
export function useSave(onSaved: (project: Project) => void) {
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  function markDirty() {
    setDirty(true);
    setError("");
  }

  async function save(request: () => Promise<Project>) {
    setSaving(true);
    setError("");
    try {
      onSaved(await request());
      setDirty(false);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return { dirty, saving, error, markDirty, save };
}
