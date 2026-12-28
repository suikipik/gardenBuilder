import { type FormEvent, useEffect, useState } from "react";
import {
  getPlantNet,
  identifyPhoto,
  type Observation,
  type Photo,
  savePlantNetKey,
} from "./api";

/** Quota restant, d'après la demande la plus récente. */
function lastQuota(observations: Observation[]) {
  return observations
    .flatMap((observation) => Object.values(observation.identifications))
    .filter((identification) => identification.remaining_requests !== null)
    .sort((a, b) => Date.parse(b.identified_at) - Date.parse(a.identified_at))[0];
}

export function PlantNetSettings({ observations }: { observations: Observation[] }) {
  const [configured, setConfigured] = useState<boolean>();
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const quota = lastQuota(observations);

  useEffect(() => {
    getPlantNet()
      .then((state) => setConfigured(state.configured))
      .catch(() => undefined);
  }, []);

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setError("");
    try {
      setConfigured((await savePlantNetKey(key)).configured);
      setKey("");
      setMessage("Clé enregistrée. Elle sera vérifiée à la première identification.");
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <details>
        <summary>
          Clé Pl@ntNet{configured !== undefined && (configured ? " : enregistrée" : " : à saisir")}
        </summary>
        <form onSubmit={save}>
          <label>
            {configured ? "Remplacer la clé" : "Clé créée sur my.plantnet.org"}
            <input
              type="password"
              autoComplete="off"
              value={key}
              onChange={(event) => setKey(event.target.value)}
            />
          </label>
          <button type="submit" disabled={busy || !key.trim()}>
            Enregistrer la clé
          </button>
        </form>
        <p className="hint">
          Elle reste sur le Mac et ne s'affiche plus. « Identifier » envoie la photo seule à
          Pl@ntNet, sans position, note ni mémo.
        </p>
        {message && <p role="status">{message}</p>}
        {error && <p role="alert">{error}</p>}
      </details>
      {quota && (
        <p className="hint">
          Pl@ntNet : {quota.remaining_requests} demandes restantes le{" "}
          {new Date(quota.identified_at).toLocaleString("fr-FR", {
            dateStyle: "short",
            timeStyle: "short",
          })}
          .
        </p>
      )}
    </>
  );
}

export function PhotoIdentification({
  observation,
  photo,
  onIdentified,
}: {
  observation: Observation;
  photo: Photo;
  onIdentified: (observation: Observation) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const identification = observation.identifications[photo.id];

  async function identify() {
    setBusy(true);
    setError("");
    try {
      onIdentified(await identifyPhoto(observation, photo));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (identification) {
    if (!identification.species.length) return <p>Aucune espèce reconnue.</p>;
    return (
      <ol>
        {identification.species.map(({ name, latin_name, score }) => (
          <li key={latin_name}>
            {name && `${name}, `}
            <i>{latin_name}</i>, {Math.round(score * 100)} %
          </li>
        ))}
      </ol>
    );
  }
  return (
    <>
      <button type="button" disabled={busy} onClick={identify}>
        {busy ? "Envoi…" : "Identifier"}
      </button>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
