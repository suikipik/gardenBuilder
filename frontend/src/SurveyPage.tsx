import { type ChangeEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  deleteObservation,
  getProject,
  listObservations,
  listSpecies,
  type Observation,
  type ObservationDirection,
  observationAudioUrl,
  observationPhotoUrl,
} from "./api";
import { AimFields, describeDirection, toAim } from "./AimFields";
import { readAzimuth, type Recording, shrinkPhoto, startRecording, toPosition } from "./capture";
import { ObservationPlace, PlacementStatus, type SurveyGarden } from "./ObservationPlace";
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
import { usePosition } from "./usePosition";

const LAST_SURVEY = "garden-last-survey";
const MAX_PHOTOS = 12;
const RETRY_MS = 20_000;
const EMPTY: Draft = { photos: [], audio: null, note: "" };

/** Dernier jardin relevé sur ce téléphone, lisible sans réseau. */
export const lastSurvey = () => localStorage.getItem(LAST_SURVEY)?.split("|")[0];

const time = (date: string) =>
  new Date(date).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });

/** Direction du brouillon : celle de l'utilisateur, sinon la première lue dans une photo. */
function draftDirection({ direction, azimuths }: Draft): ObservationDirection | null {
  if (direction) return direction;
  const read = azimuths?.find((azimuth) => azimuth !== null);
  return read === undefined || read === null ? null : { azimuth_deg: read, source: "photo" };
}

const hasGallery = (draft: Draft) => Boolean(draft.gallery?.includes(true));

function useObjectUrls(blobs: Blob[]) {
  const urls = useMemo(() => blobs.map((blob) => URL.createObjectURL(blob)), [blobs]);
  useEffect(() => () => urls.forEach((url) => URL.revokeObjectURL(url)), [urls]);
  return urls;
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
  const [garden, setGarden] = useState<SurveyGarden>();
  const [offline, setOffline] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);
  // Un relevé est arrivé pendant un envoi : refaire un passage aussitôt après.
  const again = useRef(false);
  // Toujours à jour : une note tapée pendant la réduction d'une photo ne se perd pas.
  const latest = useRef<Draft>(EMPTY);
  const turning = useRef<ReturnType<typeof setTimeout>>(undefined);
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
    // Demande au navigateur de ne pas effacer les relevés en attente.
    navigator.storage?.persist?.().catch(() => undefined);
  }, [projectId]);

  // Relu au retour sur la page et quand le réseau revient : le plan a pu changer entre-temps.
  useEffect(() => {
    let stale = false;
    const load = () => {
      if (document.hidden) return;
      Promise.all([getProject(projectId), listSpecies()])
        .then(([project, catalog]) => {
          if (stale) return;
          setGarden({ project, catalog });
          setName(project.name);
          localStorage.setItem(LAST_SURVEY, `${projectId}|${project.name}`);
        })
        .catch(() => undefined);
    };
    load();
    window.addEventListener("online", load);
    document.addEventListener("visibilitychange", load);
    return () => {
      stale = true;
      window.removeEventListener("online", load);
      document.removeEventListener("visibilitychange", load);
    };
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

  /** L'aiguille change à chaque mouvement du doigt : le brouillon n'est écrit qu'à l'arrêt. */
  function turn(update: Pick<Draft, "direction" | "azimuths">) {
    latest.current = { ...latest.current, ...update };
    setDraft(latest.current);
    clearTimeout(turning.current);
    turning.current = setTimeout(
      () => void saveDraft(projectId, latest.current).catch(fail),
      300,
    );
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

  function addPhotos(event: ChangeEvent<HTMLInputElement>, fromGallery: boolean) {
    const files = [...(event.currentTarget.files ?? [])];
    event.currentTarget.value = "";
    void guard(async () => {
      const photos = [...(draft?.photos ?? [])];
      if (photos.length + files.length > MAX_PHOTOS) {
        throw new Error(`Un relevé contient au plus ${MAX_PHOTOS} photos.`);
      }
      const azimuths = photos.map((_, index) => draft?.azimuths?.[index] ?? null);
      const gallery = photos.map((_, index) => draft?.gallery?.[index] ?? false);
      // La case repart décochée si le relevé n'avait plus de photo de la galerie.
      const joinPosition = gallery.includes(true) && draft?.joinPosition;
      for (const file of files) {
        // Avant la réduction, qui efface les métadonnées. Seul cet angle est gardé.
        azimuths.push(await readAzimuth(file));
        photos.push(await shrinkPhoto(file));
        gallery.push(fromGallery);
      }
      await change({ photos, azimuths, gallery, joinPosition });
    });
  }

  const removePhoto = (index: number) =>
    guard(() =>
      change({
        photos: draft!.photos.filter((_, i) => i !== index),
        azimuths: draft!.azimuths?.filter((_, i) => i !== index),
        gallery: draft!.gallery?.filter((_, i) => i !== index),
      }),
    );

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
      clearTimeout(turning.current);
      await enqueue({
        ...draft,
        id: crypto.randomUUID(),
        projectId,
        observation: {
          schema_version: "1.0",
          captured_at: now.toISOString(),
          note: draft.note.trim(),
          position:
            hasGallery(draft) && !draft.joinPosition ? null : toPosition(fix, now.getTime()),
          ...toAim(draftDirection(draft), draft.distance ?? ""),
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

  const direction = draft ? draftDirection(draft) : null;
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
            onChange={(event) => addPhotos(event, false)}
          />
        </label>
        <label>
          Galerie
          <input
            type="file"
            accept="image/*"
            multiple
            disabled={busy || !draft}
            onChange={(event) => addPhotos(event, true)}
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
              <button type="button" disabled={busy} onClick={() => removePhoto(index)}>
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
      {draft && (
        <details className="place">
          <summary>
            Direction et distance
            {direction && ` : ${describeDirection(direction)}`}
            {draft.distance && ` · ${draft.distance} m`}
          </summary>
          <AimFields
            direction={direction}
            distance={draft.distance ?? ""}
            disabled={busy}
            onDirection={(next) =>
              // Effacer oublie aussi la direction lue dans les photos.
              turn(next ? { direction: next } : { direction: null, azimuths: [] })
            }
            onDistance={(distance) => void change({ distance }).catch(fail)}
          />
        </details>
      )}
      {draft && hasGallery(draft) ? (
        <>
          <label className="check">
            <input
              type="checkbox"
              checked={draft.joinPosition ?? false}
              disabled={busy}
              onChange={(event) => void change({ joinPosition: event.target.checked }).catch(fail)}
            />
            Joindre ma position actuelle
          </label>
          <p className="hint">
            Avec une photo de la galerie, le relevé part sans position. Dites dans la note ou le
            mémo où elle a été prise et vers où vous regardiez. Cochez la case seulement si vous
            êtes encore au même endroit.
          </p>
        </>
      ) : (
        <p className="hint">
          La position est prise à l'enregistrement : restez là où vous avez pris la photo. Une seule
          plante par relevé, c'est le mieux.
        </p>
      )}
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
        <a className="big-link" href={`#/trace/${projectId}`}>
          Contours et repères
        </a>
      </p>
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
                </p>
                <PlacementStatus observation={observation} garden={garden} onChange={replace} />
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
                          onChange={replace}
                        />
                      </div>
                    ))}
                  </div>
                )}
                {observation.audio && (
                  <audio controls preload="none" src={observationAudioUrl(observation)} />
                )}
                <ObservationPlace observation={observation} garden={garden} onChange={replace} />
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
