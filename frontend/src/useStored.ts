import { useCallback, useRef, useState } from "react";

/** Valeur gardée dans le téléphone à chaque changement : Android ferme parfois la page. */
export function useStored<T>(key: string, initial: () => T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const saved = localStorage.getItem(key);
      return saved ? (JSON.parse(saved) as T) : initial();
    } catch {
      return initial();
    }
  });
  // Toujours à jour, même pour une mesure commencée plusieurs secondes plus tôt.
  const latest = useRef(value);
  const change = useCallback(
    (update: (current: T) => T) => {
      latest.current = update(latest.current);
      setValue(latest.current);
      localStorage.setItem(key, JSON.stringify(latest.current));
    },
    [key],
  );
  return [value, change] as const;
}
