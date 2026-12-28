import { type FormEvent, useEffect, useState } from "react";
import {
  correctSpecies,
  getPlantNet,
  type Identification,
  identifyPhoto,
  listSpecies,
  type Observation,
  type Photo,
  savePlantNetKey,
  type Species,
  type SpeciesCorrection,
} from "./api";
import { SpeciesOptions } from "./SpeciesOptions";

/** Sous ce score, Pl@ntNet ne sait pas vraiment. */
const RELIABLE_SCORE = 0.2;
const OTHER = "other";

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
  onChange,
}: {
  observation: Observation;
  photo: Photo;
  onChange: (observation: Observation) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [correcting, setCorrecting] = useState(false);
  const identification = observation.identifications[photo.id];
  const correction = observation.corrections[photo.id];
  const best = identification?.species[0];

  async function run(action: () => Promise<Observation>) {
    setBusy(true);
    setError("");
    try {
      onChange(await action());
      setCorrecting(false);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {correction && (
        <p>
          <strong>{correction.name}</strong>, corrigé par vous
        </p>
      )}
      {identification ? (
        <div className={correction && "hint"}>
          {correction && <p>Réponse de Pl@ntNet :</p>}
          {!best && <p>Aucune espèce reconnue.</p>}
          {best && best.score < RELIABLE_SCORE && (
            <p>
              <strong>Résultat peu fiable.</strong>
              {!correction &&
                " Refaites une photo de près : une feuille à plat sur un fond uni, ou un bourgeon."}
            </p>
          )}
          <ol>
            {identification.species.map(({ name, latin_name, score }) => (
              <li key={latin_name}>
                {name && `${name}, `}
                <i>{latin_name}</i>, {Math.round(score * 100)} %
              </li>
            ))}
          </ol>
        </div>
      ) : (
        <button
          type="button"
          disabled={busy}
          onClick={() => run(() => identifyPhoto(observation, photo))}
        >
          Identifier
        </button>
      )}
      {correcting ? (
        <CorrectionForm
          proposals={identification?.species ?? []}
          busy={busy}
          onSave={(chosen) => run(() => correctSpecies(observation, photo, chosen))}
          onCancel={() => setCorrecting(false)}
        />
      ) : (
        <button type="button" disabled={busy} onClick={() => setCorrecting(true)}>
          {correction ? "Changer l'espèce" : "Corriger l'espèce"}
        </button>
      )}
      {correction && !correcting && (
        <button
          type="button"
          disabled={busy}
          onClick={() => run(() => correctSpecies(observation, photo, null))}
        >
          Effacer la correction
        </button>
      )}
      {busy && <p role="status">Envoi…</p>}
      {error && <p role="alert">{error}</p>}
    </>
  );
}

function CorrectionForm({
  proposals,
  busy,
  onSave,
  onCancel,
}: {
  proposals: Identification["species"];
  busy: boolean;
  onSave: (correction: SpeciesCorrection) => void;
  onCancel: () => void;
}) {
  const [catalog, setCatalog] = useState<Species[]>([]);
  const [error, setError] = useState("");
  const [choice, setChoice] = useState("");
  const [written, setWritten] = useState("");

  useEffect(() => {
    listSpecies()
      // Sans les « à identifier », qui ne corrigent rien.
      .then((all) => setCatalog(all.filter(({ latin_name }) => latin_name)))
      .catch((cause) => setError((cause as Error).message));
  }, []);

  function chosen(): SpeciesCorrection | undefined {
    if (choice === OTHER) {
      return written.trim() ? { name: written.trim(), latin_name: null } : undefined;
    }
    const proposal = proposals.find(({ latin_name }) => `plantnet:${latin_name}` === choice);
    if (proposal) {
      return { name: proposal.name || proposal.latin_name, latin_name: proposal.latin_name };
    }
    const species = catalog.find(({ id }) => id === choice);
    return species && { name: species.name, latin_name: species.latin_name };
  }

  const correction = chosen();

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (correction) onSave(correction);
      }}
    >
      <label>
        Espèce
        <select value={choice} onChange={(event) => setChoice(event.target.value)}>
          <option value="">Choisir…</option>
          <option value={OTHER}>Écrire le nom</option>
          {proposals.length > 0 && (
            <optgroup label="Pl@ntNet">
              {proposals.map(({ name, latin_name }) => (
                <option key={latin_name} value={`plantnet:${latin_name}`}>
                  {name || latin_name}
                </option>
              ))}
            </optgroup>
          )}
          <SpeciesOptions catalog={catalog} />
        </select>
      </label>
      {choice === OTHER && (
        <label>
          Nom
          <input
            maxLength={120}
            value={written}
            onChange={(event) => setWritten(event.target.value)}
          />
        </label>
      )}
      <button type="submit" disabled={busy || !correction}>
        Enregistrer
      </button>
      <button type="button" disabled={busy} onClick={onCancel}>
        Annuler
      </button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}
