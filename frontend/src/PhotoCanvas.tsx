import { type PointerEvent, type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Photo } from "./api";
import type { Point } from "./geometry";
import { type Hover, Loupe } from "./Loupe";

/** Croix que l'on peut glisser. */
export interface Handle {
  id: string;
  point: Point;
  selected?: boolean;
  /** Repère affiché au-dessus de la croix. */
  label?: string;
}

export interface Label {
  id: string;
  point: Point;
  text: string;
}

interface Props {
  photo: Photo;
  src: string;
  cursor?: "crosshair" | "default";
  handles: Handle[];
  labels?: Label[];
  onAdd: (point: Point) => void;
  onMove: (id: string, point: Point) => void;
  onSelect?: (id: string) => void;
  /** Tracés superposés, en pixels de la photo ; repris dans la loupe. */
  children: ReactNode;
}

const MAX_ZOOM = 16;
const ZOOM_STEP = 1.5;
/** Croix entourée, de rayon 1 : le point visé est à l'intersection. */
export const TARGET = "M-1 0A1 1 0 1 1 1 0A1 1 0 1 1 -1 0ZM-1 0H1M0 -1V1";
/** Déplacement (px écran) à partir duquel un clic devient un glisser de la photo. */
const PAN_THRESHOLD = 4;

/**
 * Photo sur laquelle on place des points : un clic en ajoute un, glisser une croix la déplace,
 * glisser ailleurs déplace la photo.
 */
export function PhotoCanvas({
  photo,
  src,
  cursor = "crosshair",
  handles,
  labels = [],
  onAdd,
  onMove,
  onSelect,
  children,
}: Props) {
  const viewport = useRef<HTMLDivElement>(null);
  const svg = useRef<SVGSVGElement>(null);
  const [zoom, setZoom] = useState(1);
  const [hover, setHover] = useState<Hover | null>(null);
  /** Point de la photo (fraction) à garder sous un point de la vue (px) après un zoom. */
  const anchor = useRef<{ fraction: Point; view: Point } | null>(null);
  const pan = useRef<{ x: number; y: number; left: number; top: number } | null>(null);
  const panned = useRef(false);

  const ratio = photo.width_px / photo.height_px;
  // Taille constante à l'écran quel que soit le zoom.
  const radius = Math.max(photo.width_px, photo.height_px) / 130 / zoom;

  function zoomBy(factor: number, clientX?: number, clientY?: number) {
    const view = viewport.current!.getBoundingClientRect();
    const content = svg.current!.getBoundingClientRect();
    const x = clientX ?? view.left + view.width / 2;
    const y = clientY ?? view.top + view.height / 2;
    anchor.current = {
      fraction: [(x - content.left) / content.width, (y - content.top) / content.height],
      view: [x - view.left, y - view.top],
    };
    setZoom((current) => Math.min(MAX_ZOOM, Math.max(1, current * factor)));
  }

  useLayoutEffect(() => {
    if (!anchor.current) return;
    const { fraction, view } = anchor.current;
    const content = svg.current!.getBoundingClientRect();
    viewport.current!.scrollLeft = fraction[0] * content.width - view[0];
    viewport.current!.scrollTop = fraction[1] * content.height - view[1];
    anchor.current = null;
  }, [zoom]);

  // Pincement du pavé tactile, ou Ctrl/Cmd + molette. React attache `wheel` en mode passif,
  // ce qui empêcherait de bloquer le zoom de la page.
  useEffect(() => {
    const element = viewport.current!;
    function onWheel(event: WheelEvent) {
      if (!event.ctrlKey && !event.metaKey) return;
      event.preventDefault();
      zoomBy(Math.exp(-event.deltaY / 200), event.clientX, event.clientY);
    }
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, []);

  function toPhoto(clientX: number, clientY: number): Point {
    const box = svg.current!.getBoundingClientRect();
    const clamp = (value: number) => Math.min(1, Math.max(0, value));
    return [
      clamp((clientX - box.left) / box.width) * photo.width_px,
      clamp((clientY - box.top) / box.height) * photo.height_px,
    ];
  }

  function trackHover(event: PointerEvent<SVGSVGElement>) {
    setHover({
      client: [event.clientX, event.clientY],
      point: toPhoto(event.clientX, event.clientY),
      scale: svg.current!.getBoundingClientRect().width / photo.width_px,
    });
  }

  function startPan(event: PointerEvent<SVGSVGElement>) {
    panned.current = false;
    // Au doigt, le défilement natif du navigateur suffit.
    if (event.pointerType !== "mouse" || event.button !== 0) return;
    const { scrollLeft: left, scrollTop: top } = viewport.current!;
    pan.current = { x: event.clientX, y: event.clientY, left, top };
  }

  function movePan(event: PointerEvent<SVGSVGElement>) {
    if (!pan.current) return trackHover(event);
    const dx = event.clientX - pan.current.x;
    const dy = event.clientY - pan.current.y;
    if (!panned.current && Math.hypot(dx, dy) < PAN_THRESHOLD) return;
    if (!panned.current) event.currentTarget.setPointerCapture(event.pointerId);
    panned.current = true;
    setHover(null);
    viewport.current!.scrollLeft = pan.current.left - dx;
    viewport.current!.scrollTop = pan.current.top - dy;
  }

  function endPan() {
    pan.current = null;
  }

  function dragHandle(event: PointerEvent<SVGGElement>, id: string) {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      onMove(id, toPhoto(event.clientX, event.clientY));
    }
  }

  return (
    <>
      <div className="toolbar" role="group" aria-label="Zoom">
        <button
          type="button"
          aria-label="Dézoomer"
          disabled={zoom <= 1}
          onClick={() => zoomBy(1 / ZOOM_STEP)}
        >
          −
        </button>
        <button
          type="button"
          aria-label="Zoomer"
          disabled={zoom >= MAX_ZOOM}
          onClick={() => zoomBy(ZOOM_STEP)}
        >
          +
        </button>
        <button type="button" disabled={zoom === 1} onClick={() => setZoom(1)}>
          Photo entière
        </button>
        <small>{Math.round(zoom * 100)} %</small>
      </div>
      {/* Taille fixe : si le cadre grandissait avec le zoom, le point visé s'échapperait. */}
      <div
        className="photo-viewport"
        ref={viewport}
        data-testid="photo-viewport"
        // Après un défilement ou un zoom, le curseur ne survole plus le même point.
        onScroll={() => setHover(null)}
        style={{
          aspectRatio: ratio,
          width: `min(100%, ${70 * ratio}vh)`,
          overflow: zoom > 1 ? "auto" : "hidden",
        }}
      >
        <div className="photo-canvas" style={{ width: `${zoom * 100}%` }}>
          <img
            src={src}
            alt="Photo du jardin"
            width={photo.width_px}
            height={photo.height_px}
            draggable={false}
          />
          <svg
            ref={svg}
            data-testid="photo-canvas"
            viewBox={`0 0 ${photo.width_px} ${photo.height_px}`}
            preserveAspectRatio="none"
            style={{ cursor }}
            onPointerDown={startPan}
            onPointerMove={movePan}
            onPointerUp={endPan}
            onPointerCancel={endPan}
            onPointerLeave={() => {
              endPan();
              setHover(null);
            }}
            onClick={(event) => {
              if (!panned.current) onAdd(toPhoto(event.clientX, event.clientY));
            }}
          >
            {children}
            {handles.map(({ id, point: [x, y], selected, label }) => (
              <g
                key={id}
                className={selected ? "handle selected" : "handle"}
                transform={`translate(${x} ${y}) scale(${radius})`}
                onClick={(event) => event.stopPropagation()}
                onPointerDown={(event) => {
                  event.stopPropagation();
                  event.currentTarget.setPointerCapture(event.pointerId);
                  onSelect?.(id);
                }}
                onPointerMove={(event) => dragHandle(event, id)}
              >
                <path className="outline" d={TARGET} />
                <path d={TARGET} />
                {label && (
                  <text className="map-label" y={-1.4} fontSize={1.7} textAnchor="middle">
                    {label}
                  </text>
                )}
              </g>
            ))}
            {labels.map(({ id, point: [x, y], text }) => (
              <text
                key={id}
                className="map-label"
                x={x}
                y={y}
                fontSize={radius * 2}
                textAnchor="middle"
              >
                {text}
              </text>
            ))}
          </svg>
        </div>
      </div>
      {hover && (
        <Loupe photo={photo} src={src} hover={hover}>
          {children}
        </Loupe>
      )}
    </>
  );
}
