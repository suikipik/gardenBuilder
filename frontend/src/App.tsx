import { useEffect, useState } from "react";
import { fetchHealth } from "./api";

export function App() {
  const [apiStatus, setApiStatus] = useState("Connexion à l'API…");

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then(({ version }) => setApiStatus(`API connectée (v${version})`))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setApiStatus(`API indisponible (${String(error)})`);
      });
    return () => controller.abort();
  }, []);

  return (
    <main>
      <h1>Garden Builder</h1>
      <p>Simulateur évolutif de jardin</p>
      <p role="status">{apiStatus}</p>
    </main>
  );
}
