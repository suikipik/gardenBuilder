import { type PointerEvent, type ReactNode, type RefObject, useEffect, useRef, useState } from "react";

/** Durée d'affichage des commandes après le dernier geste. */
const VISIBLE_MS = 4000;

/** Au-delà, un toucher est un regard qui tourne, pas un appui. */
const TAP_PX = 10;

interface Props {
  /** Élément mis en plein écran : la scène et ces commandes. */
  stage: RefObject<HTMLDivElement | null>;
  onMove: (right: number, ahead: number) => void;
  onQuit: () => void;
  children: ReactNode;
}

/** Commandes de la promenade : plein écran, écran allumé, manette et réglages qui s'effacent. */
export function WalkOverlay({ stage, onMove, onQuit, children }: Props) {
  const [visible, setVisible] = useState(true);
  const quit = useRef(onQuit);
  quit.current = onQuit;

  useEffect(() => {
    const element = stage.current!;
    const abort = new AbortController();
    const { signal } = abort;
    const before = document.activeElement;
    element.focus();

    let timer = 0;
    const show = () => {
      setVisible(true);
      clearTimeout(timer);
      timer = window.setTimeout(() => setVisible(false), VISIBLE_MS);
    };
    show();
    const downs = new Map<number, [number, number]>();
    const inControls = (event: Event) => (event.target as Element).closest(".walk-controls");
    element.addEventListener(
      "pointerdown",
      (event) => {
        downs.set(event.pointerId, [event.clientX, event.clientY]);
        if (inControls(event)) show();
      },
      { signal },
    );
    element.addEventListener(
      "pointermove",
      (event) => {
        if (inControls(event) || (event.pointerType === "mouse" && !event.buttons)) show();
      },
      { signal },
    );
    element.addEventListener(
      "pointerup",
      (event) => {
        const [x, y] = downs.get(event.pointerId) ?? [Infinity, Infinity];
        downs.delete(event.pointerId);
        if (Math.hypot(event.clientX - x, event.clientY - y) < TAP_PX) show();
      },
      { signal },
    );
    element.addEventListener("pointercancel", (event) => downs.delete(event.pointerId), { signal });
    // Après un réglage à la souris ou au doigt, les flèches font de nouveau marcher.
    element.addEventListener(
      "change",
      (event) => {
        show();
        const field = event.target as HTMLElement;
        if (!field.matches(":focus-visible")) element.focus();
      },
      { signal },
    );
    window.addEventListener(
      "keydown",
      (event) => {
        if (event.key === "Escape") quit.current();
        if (event.key === "Tab") show();
      },
      { signal },
    );

    // Refusé ou absent, comme sur certains iPhone : la vue remplit alors la page.
    element.requestFullscreen?.({ navigationUI: "hide" }).then(
      () => {
        if (signal.aborted) void document.exitFullscreen().catch(() => {});
      },
      () => {},
    );
    document.addEventListener(
      "fullscreenchange",
      () => {
        if (!document.fullscreenElement) quit.current();
      },
      { signal },
    );

    let lock: WakeLockSentinel | undefined;
    const keepAwake = async () => {
      if (document.visibilityState !== "visible") return;
      try {
        const granted = await navigator.wakeLock.request("screen");
        if (signal.aborted) await granted.release();
        else lock = granted;
      } catch {
        // Fonction absente ou refusée : l'écran suit ses réglages habituels.
      }
    };
    void keepAwake();
    // Le téléphone annule la demande dès que l'application passe en arrière-plan.
    document.addEventListener("visibilitychange", keepAwake, { signal });

    return () => {
      abort.abort();
      clearTimeout(timer);
      void lock?.release().catch(() => {});
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
      if (before instanceof HTMLElement) before.focus({ preventScroll: true });
    };
  }, [stage]);

  return (
    <>
      <Stick onMove={onMove} />
      <div className={visible ? "walk-controls" : "walk-controls faded"}>
        {children}
        <div className="toolbar">
          <button type="button" onClick={onQuit}>
            Quitter la promenade
          </button>
          <small>Marchez avec la manette, les flèches ou ZQSD ; glissez pour regarder.</small>
        </div>
      </div>
    </>
  );
}

/** Manette tactile, sous le pouce gauche. */
function Stick({ onMove }: { onMove: Props["onMove"] }) {
  const [knob, setKnob] = useState<[number, number]>([0, 0]);
  const held = useRef<number>(undefined);

  function move(event: PointerEvent<HTMLDivElement>) {
    if (held.current !== event.pointerId) return;
    const { left, top, width } = event.currentTarget.getBoundingClientRect();
    const radius = width / 2;
    const x = (event.clientX - left - radius) / radius;
    const y = (event.clientY - top - radius) / radius;
    const reach = Math.max(1, Math.hypot(x, y));
    setKnob([x / reach, y / reach]);
    onMove(x / reach, -y / reach);
  }
  function release(event: PointerEvent<HTMLDivElement>) {
    if (held.current !== event.pointerId) return;
    held.current = undefined;
    setKnob([0, 0]);
    onMove(0, 0);
  }
  return (
    <div
      className="stick"
      aria-hidden="true"
      onPointerDown={(event) => {
        if (held.current !== undefined) return;
        held.current = event.pointerId;
        event.currentTarget.setPointerCapture(event.pointerId);
        move(event);
      }}
      onPointerMove={move}
      onPointerUp={release}
      onPointerCancel={release}
    >
      <span style={{ translate: `${knob[0] * 2.5}rem ${knob[1] * 2.5}rem` }} />
    </div>
  );
}
