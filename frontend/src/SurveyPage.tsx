import { type ChangeEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  deleteObservation,
  getProject,
  listObservations,
  type Observation,
  observationAudioUrl,
  observationPhotoUrl,
} from "./api";
import { type Recording, shrinkPhoto, startRecording, toPosition } from "./capture";
import {
  type Draft,
  enqueue,
  flushQueue,
  listQueue,
  loadDraft,
  type QueuedObservation,
  removeQueued,
  saveDraft,
} from "./outbox";
import { PhotoIdentification, PlantNetSettings } from "./PlantNet";

const LAST_SURVEY = "garden-last-survey";
const MAX_PHOTOS = 12;
const RETRY_MS = 20_000;
const EMPTY: Draft = { photos: [], audio: null, note: "" };

/** Dernier jardin relevé sur ce téléphone, lisible sans réseau. */
export const lastSurvey = () => localStorage.getItem(LAST_SURVEY)?.split("|")[0];

const time = (date: string) =>
  new Date(date).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });

function useObjectUrls(blobs: Blob[]) {
  const urls = useMemo(() => blobs.map((blob) => URL.createObjectURL(blob)), [blobs]);
  useEffect(() => () => urls.forEach((url) => URL.revokeObjectURL(url)), [urls]);
  return urls;
}

/** Position suivie tant que la page est ouverte : le GPS s'affine avec le temps. */
function usePosition() {
  const [fix, setFix] = useState<GeolocationPosition | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!("geolocation" in navigator)) {
      setError("Ce téléphone ne donne pas sa position.");
      return;
    }
    const watch = navigator.geolocation.watchPosition(
      (position) => {
        setFix(position);
        setError("");
      },
      ({ code }) =>
        setError(
          code === 1
            ? "Position refusée. Autorisez-la dans les réglages du site."
            : "Position introuvable pour l'instant.",
        ),
      { enableHighAccuracy: true, maximumAge: 5000 },
    );
    return () => navigator.geolocation.clearWatch(watch);
  }, []);
  return { fix, error };
}

export function SurveyPage({ projectId }: { projectId: string }) {
  const [name, setName] = useState(() => {
    const [id, saved] = localStorage.getItem(LAST_SURVEY)?.split("|") ?? [];
    return id === projectId ? (saved ?? "") : "";
  });
  const [draft, setDraft] = useState<Draft>();
  const [recording, setRecording] = useState<Recording>();
  const [queue, setQueue] = useState<QueuedObservation[]>([]);
  const [received, setReceived] = useState<Observation[]>();
  const [offline, setOffline] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);
  // Un relevé est arrivé pendant un envoi : refaire un passage aussitôt après.
  const again = useRef(false);
  // Toujours à jour : une note tapée pendant la réduction d'une photo ne se perd pas.
  const latest = useRef<Draft>(EMPTY);
  const { fix, error: positionError } = usePosition();
  const photoUrls = useObjectUrls(draft?.photos ?? EMPTY.photos);
  const audio = draft?.audio;
  const audioUrls = useObjectUrls(useMemo(() => (audio ? [audio] : []), [audio]));

  const fail = (cause: unknown) => setError((cause as Error).message);

  /** Envoie ce qui attend, puis relit la liste du Mac. Sans réseau, tout reste ici. */
  const synchronize = useCallback(async () => {
    if (sending.current) {
      again.current = true;
      return;
    }
    sending.current = true;
    try {
      do {
        again.current = false;
        await flushQueue();
        setReceived(await listObservations(projectId));
      } while (again.current);
      setOffline("");
    } catch (cause) {
      setOffline((cause as Error).message);
    } finally {
      sending.current = false;
      setQueue(await listQueue());
    }
  }, [projectId]);

  useEffect(() => {
    loadDraft(projectId)
      .then((saved) => {
        latest.current = saved ?? EMPTY;
        setDraft(latest.current);
      })
      .catch((cause) => {
        setDraft(EMPTY);
        fail(cause);
      });
    getProject(projectId)
      .then((project) => {
        setName(project.name);
        localStorage.setItem(LAST_SURVEY, `${projectId}|${project.name}`);
      })
      .catch(() => undefined);
    // Demande au navigateur de ne pas effacer les relevés en attente.
    navigator.storage?.persist?.().catch(() => undefined);
  }, [projectId]);

  useEffect(() => {
    const run = () => void synchronize().catch(fail);
    run();
    const timer = setInterval(run, RETRY_MS);
    window.addEventListener("online", run);
    document.addEventListener("visibilitychange", run);
    return () => {
      clearInterval(timer);
      window.removeEventListener("online", run);
      document.removeEventListener("visibilitychange", run);
    };
  }, [synchronize]);

  // Quitter la page libère le micro.
  useEffect(() => () => void recording?.stop(), [recording]);

  /** Chaque ajout est gardé aussitôt : Android ferme parfois la page derrière l'appareil photo. */
  async function change(update: Partial<Draft>) {
    latest.current = { ...latest.current, ...update };
    setDraft(latest.current);
    await saveDraft(projectId, latest.current);
  }

  async function guard(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (cause) {
      fail(cause);
    } finally {
      setBusy(false);
    }
  }

  function addPhotos(event: ChangeEvent<HTMLInputElement>) {
    const files = [...(event.currentTarget.files ?? [])];
    event.currentTarget.value = "";
    void guard(async () => {
      const photos = [...(draft?.photos ?? [])];
      if (photos.length + files.length > MAX_PHOTOS) {
        throw new Error(`Un relevé contient au plus ${MAX_PHOTOS} photos.`);
      }
      for (const file of files) photos.push(await shrinkPhoto(file));
      await change({ photos });
    });
  }

  const toggleRecording = () =>
    guard(async () => {
      if (!recording) {
        try {
          setRecording(await startRecording());
        } catch {
          throw new Error("Micro indisponible. Autorisez-le dans les réglages du site.");
        }
        return;
      }
      setRecording(undefined);
      await change({ audio: await recording.stop() });
    });

  const save = () =>
    guard(async () => {
      if (!draft) return;
      const now = new Date();
      await enqueue({
        ...draft,
        id: crypto.randomUUID(),
        projectId,
        observation: {
          schema_version: "1.0",
          captured_at: now.toISOString(),
          note: draft.note.trim(),
          position: toPosition(fix, now.getTime()),
        },
      });
      latest.current = EMPTY;
      setDraft(EMPTY);
      setQueue(await listQueue());
      void synchronize().catch(fail);
    });

  const remove = (observation: Observation) =>
    guard(async () => {
      await deleteObservation(observation);
      setReceived((all) => all?.filter((o) => o.observation_id !== observation.observation_id));
    });

  const replace = (updated: Observation) =>
    setReceived((all) =>
      all?.map((o) => (o.observation_id === updated.observation_id ? updated : o)),
    );

  const drop = (item: QueuedObservation) =>
    guard(async () => {
      await removeQueued(item.id);
      setQueue(await listQueue());
    });

  const empty = !draft?.photos.length && !draft?.audio && !draft?.note.trim();

  return (
    <div className="survey">
      <p>
        <a href="#/">← Tous les jardins</a> · <a href={`#/projects/${projectId}`}>Plan</a>
      </p>
      <h1 className="brand">
        <img src="/logo.svg" alt="" />
        <span>Relevé{name && ` : ${name}`}</span>
      </h1>

      <p role="status">
        {fix ? `Position à ± ${Math.round(fix.coords.accuracy)} m` : positionError || "GPS…"}
        {fix && positionError && ` · ${positionError}`}
      </p>

      <div className="capture">
        <label>
          Photo
          <input
            type="file"
            accept="image/*"
            capture="environment"
            disabled={busy || !draft}
            onChange={addPhotos}
          />
        </label>
        <button
          type="button"
          className={recording ? "recording" : undefined}
          disabled={busy || !draft}
          onClick={toggleRecording}
        >
          {recording ? "Arrêter le mémo" : draft?.audio ? "Refaire le mémo" : "Mémo vocal"}
        </button>
      </div>

      {photoUrls.length > 0 && (
        <div className="thumbnails">
          {photoUrls.map((url, index) => (
            <div key={url}>
              <img src={url} alt={`Photo ${index + 1} du relevé en cours`} />
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  guard(() => change({ photos: draft!.photos.filter((_, i) => i !== index) }))
                }
              >
                Retirer
              </button>
            </div>
          ))}
        </div>
      )}
      {audioUrls[0] && (
        <p>
          <audio controls src={audioUrls[0]} />{" "}
          <button type="button" disabled={busy} onClick={() => guard(() => change({ audio: null }))}>
            Retirer le mémo
          </button>
        </p>
      )}

      <label>
        Note
        <textarea
          rows={2}
          maxLength={4000}
          value={draft?.note ?? ""}
          disabled={!draft}
          onChange={(event) => void change({ note: event.target.value }).catch(fail)}
        />
      </label>
      <p className="hint">La position est prise à l'enregistrement : restez à côté du sujet.</p>
      <button
        type="button"
        className="primary submit"
        disabled={busy || empty || Boolean(recording)}
        onClick={save}
      >
        Enregistrer le relevé
      </button>
      {error && <p role="alert">{error}</p>}

      {(queue.length > 0 || offline) && (
        <section aria-label="En attente d'envoi">
          <h2>En attente : {queue.length}</h2>
          {offline && (
            <p className="hint">
              {offline} Les relevés restent dans le téléphone et partiront tout seuls, page ouverte.
            </p>
          )}
          <ul>
            {queue.map((item) => (
              <li key={item.id}>
                {time(item.observation.captured_at)} · {item.photos.length} photo(s)
                {item.audio && " · mémo"}
                {item.error && (
                  <>
                    <p role="alert">Refusé : {item.error}</p>
                    <button type="button" disabled={busy} onClick={() => drop(item)}>
                      Abandonner ce relevé
                    </button>
                  </>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      <p>
        <a className="big-link" href={`#/assistant/${projectId}`}>
          Parler à Claude
        </a>
      </p>

      {received && (
        <section aria-label="Relevés reçus">
          <h2>Reçus par le Mac : {received.length}</h2>
          <PlantNetSettings observations={received} />
          <ul className="observations">
            {received.map((observation) => (
              <li key={observation.observation_id} className="card">
                <p>
                  <strong>{time(observation.captured_at)}</strong>
                  {observation.position
                    ? ` · ± ${Math.round(observation.position.accuracy_m)} m`
                    : " · sans position"}
                  {observation.processed_at && " · traité"}
                </p>
                {observation.note && <p>{observation.note}</p>}
                {observation.transcript && (
                  <p>
                    {observation.transcript.status === "completed"
                      ? `« ${observation.transcript.text || "silence"} »`
                      : observation.transcript.status === "pending"
                        ? "Transcription en attente…"
                        : "Transcription en échec, le mémo est conservé."}
                  </p>
                )}
                {observation.photos.length > 0 && (
                  <div className="thumbnails">
                    {observation.photos.map((photo, index) => (
                      <div key={photo.id} className="identified">
                        <a
                          href={observationPhotoUrl(observation, photo)}
                          target="_blank"
                          rel="noreferrer"
                        >
                          <img
                            loading="lazy"
                            src={observationPhotoUrl(observation, photo)}
                            alt={`Photo ${index + 1}`}
                          />
                        </a>
                        <PhotoIdentification
                          observation={observation}
                          photo={photo}
                          onIdentified={replace}
                        />
                      </div>
                    ))}
                  </div>
                )}
                {observation.audio && (
                  <audio controls preload="none" src={observationAudioUrl(observation)} />
                )}
                <details>
                  <summary>Supprimer…</summary>
                  <button type="button" disabled={busy} onClick={() => remove(observation)}>
                    Supprimer définitivement
                  </button>
                </details>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
