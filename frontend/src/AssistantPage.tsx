import { useCallback, useEffect, useRef, useState } from "react";
import {
  type AssistantAction,
  type AssistantState,
  actOnAssistant,
  dictate,
  getAssistant,
  getProject,
  type Project,
  sendMessage,
  type Watercourse,
} from "./api";
import { type Recording, startRecording } from "./capture";
import { area } from "./geometry";
import { PlanView } from "./PlanView";
import { StreamPreview } from "./StreamPreview";

const STATUS = {
  idle: "",
  thinking: "Claude réfléchit…",
  implementing: "Claude écrit le code… Comptez plusieurs minutes.",
  checking: "Le Mac vérifie le code…",
  deploying: "Mise en service… L'application redémarre.",
};

interface PlanPreviewProps {
  projectId: string;
  revision: number;
  watercourses: Watercourse[];
}

/** Plan avec les ruisseaux proposés et le sens de l'eau. */
function PlanPreview({ projectId, revision, watercourses }: PlanPreviewProps) {
  const [project, setProject] = useState<Project>();
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    getProject(projectId, controller.signal)
      .then(setProject)
      .catch((cause: Error) => {
        if (!controller.signal.aborted) setError(cause.message);
      });
    return () => controller.abort();
  }, [projectId]);

  if (error) return <p role="alert">Aperçu indisponible. {error}</p>;
  if (!project?.plan) return <p>Chargement de l'aperçu…</p>;
  if (project.revision !== revision) {
    return <p role="alert">Le jardin a changé depuis cette proposition. Redemandez-la.</p>;
  }
  const { parcel } = project.plan;
  const arrow = Math.sqrt(area(parcel.boundary)) / 25;
  return (
    <PlanView parcel={{ ...parcel, watercourses }}>
      {watercourses.map(({ id, path, width_m }) => (
        <StreamPreview key={id} path={path} width={width_m} arrow={arrow} />
      ))}
    </PlanView>
  );
}

export function AssistantPage({ projectId }: { projectId: string }) {
  const [state, setState] = useState<AssistantState>();
  const [text, setText] = useState("");
  const [recording, setRecording] = useState<Recording>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [unreachable, setUnreachable] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  // Une réponse lente ne doit pas remplacer un état plus récent.
  const request = useRef(0);

  const refresh = useCallback(async () => {
    const current = ++request.current;
    try {
      const next = await getAssistant();
      if (current === request.current) setState(next);
      setUnreachable(false);
    } catch {
      // Normal pendant un déploiement ou une coupure : le travail continue sur le Mac.
      setUnreachable(true);
    }
  }, []);

  const working = state !== undefined && state.status !== "idle";
  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), working || unreachable ? 2000 : 15_000);
    return () => clearInterval(timer);
  }, [refresh, working, unreachable]);

  const count = state?.messages.length;
  useEffect(() => {
    if (count) end.current?.scrollIntoView({ block: "end" });
  }, [count, state?.status]);
  useEffect(() => () => void recording?.stop(), [recording]);

  async function guard(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function show(answer: Promise<AssistantState>) {
    const next = await answer;
    request.current += 1;
    setState(next);
  }

  const act = (action: AssistantAction) => () => guard(() => show(actOnAssistant(action)));
  const send = (message: string) =>
    guard(async () => {
      await show(sendMessage(projectId, message));
      setText("");
    });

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
      const { text: heard } = await dictate(await recording.stop());
      if (!heard) throw new Error("Rien entendu. Réessayez plus près du micro.");
      // Relu avant l'envoi : la transcription peut se tromper de plante.
      setText((written) => [written.trim(), heard].filter(Boolean).join(" "));
    });

  const blocked = busy || working || !state;
  const { change, garden } = state ?? {};
  const ready = change && Object.values(change.checks).every(Boolean);

  return (
    <div className="survey">
      <p>
        <a href={`#/survey/${projectId}`}>← Relevé</a> · <a href={`#/projects/${projectId}`}>Plan</a>
      </p>
      <h1 className="brand">
        <img src="/logo.svg" alt="" />
        <span>Parler à Claude</span>
      </h1>
      {state?.messages.length === 0 && (
        <p className="hint">
          Claude lit vos relevés, leurs photos et le code de l'application, sur le Mac. Il propose,
          et rien ne change sans votre appui sur un bouton.
        </p>
      )}

      <ul className="chat" aria-label="Conversation">
        {state?.messages.map((message) => (
          <li key={`${message.at}-${message.role}`} className={message.role}>
            {message.text}
          </li>
        ))}
      </ul>

      {garden && !working && (
        <section className="card" aria-label="Proposition pour le jardin">
          <strong>Changements proposés</strong>
          <ul>
            {garden.changes.map((line, index) => (
              <li key={index}>{line}</li>
            ))}
          </ul>
          {garden.watercourses && (
            <PlanPreview
              key={`${garden.project_id}-${garden.revision}`}
              projectId={garden.project_id}
              revision={garden.revision}
              watercourses={garden.watercourses}
            />
          )}
          <div className="toolbar">
            <button type="button" className="primary" disabled={blocked} onClick={act("apply")}>
              Appliquer au jardin
            </button>
            <button type="button" disabled={blocked} onClick={act("reject")}>
              Ignorer
            </button>
          </div>
        </section>
      )}

      {state?.plan_ready && !change && !working && (
        <p>
          <button type="button" className="primary" disabled={blocked} onClick={act("implement")}>
            Go, implémente
          </button>
        </p>
      )}

      {change && !working && (
        <section className="card" aria-label="Changement de l'application">
          <strong>{change.title}</strong>
          <span>
            {Object.entries(change.checks)
              .map(([name, passed]) => `${passed ? "✓" : "✗"} ${name}`)
              .join(" · ")}
          </span>
          <details>
            <summary>Fichiers modifiés</summary>
            <pre>{change.files}</pre>
          </details>
          {!ready && <p role="alert">La vérification échoue : ce changement ne peut pas être déployé.</p>}
          <div className="toolbar">
            {ready && (
              <button type="button" className="primary" disabled={blocked} onClick={act("deploy")}>
                Déployer
              </button>
            )}
            <button type="button" disabled={blocked} onClick={act("abandon")}>
              Abandonner ce changement
            </button>
          </div>
        </section>
      )}

      <p role="status">
        {unreachable
          ? "Mac injoignable pour l'instant. Un travail en cours continue sans vous."
          : state && STATUS[state.status]}
      </p>
      {working && state.status !== "deploying" && (
        <p>
          <button type="button" disabled={busy} onClick={act("stop")}>
            Arrêter Claude
          </button>
        </p>
      )}
      {(error || state?.error) && <p role="alert">{error || state?.error}</p>}

      <label>
        Votre demande
        <textarea
          rows={3}
          maxLength={8000}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </label>
      <div className="capture">
        <button
          type="button"
          className={recording ? "recording" : undefined}
          disabled={busy}
          onClick={toggleRecording}
        >
          {recording ? "Arrêter la dictée" : busy ? "Un instant…" : "Dicter"}
        </button>
        <button
          type="button"
          className="primary"
          disabled={blocked || Boolean(recording) || !text.trim()}
          onClick={() => send(text)}
        >
          Envoyer
        </button>
      </div>
      <div className="toolbar">
        <button type="button" disabled={blocked} onClick={() => send("Traite mes relevés.")}>
          Traite mes relevés
        </button>
        <button
          type="button"
          disabled={blocked || !state?.messages.length}
          onClick={act("reset")}
        >
          Nouvelle conversation
        </button>
      </div>
      <div ref={end} />
    </div>
  );
}
