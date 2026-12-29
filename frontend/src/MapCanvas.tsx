import {
  type PointerEvent,
  type ReactNode,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import type { Photo } from "./api";
import { distance, type Point } from "./geometry";
import { type Hover, Loupe } from "./Loupe";
import { type Handle, type Label, TARGET } from "./PhotoCanvas";

/** Pixels écran par pixel de photo : au-delà, zoomer ne montre plus rien de neuf. */
const MAX_SCALE = 8;
/** Au-delà, un toucher est un glisser, pas un appui. */
const TAP_PX = 8;
/** Rayon de la croix, et rayon où le doigt l'attrape, en pixels écran. */
const HANDLE_PX = 10;
const GRAB_PX = 20;
const LABEL_PX = 15;

/** Point de la photo au centre de l'écran, et pixels écran par pixel de photo. */
interface View {
  center: Point;
  scale: number;
}

interface Props {
  photo: Photo;
  src: string;
  /** Points de la photo à cadrer à l'ouverture. */
  frame: Point[];
  handles: Handle[];
  labels: Label[];
  onAdd: (point: Point) => void;
  onMove: (id: string, point: Point) => void;
  /** Tracés superposés, en pixels de la photo ; repris dans la loupe. */
  children: ReactNode;
}

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value));

/**
 * Photo sur tout l'écran, pour le doigt : un appui ajoute un point, glisser une croix la déplace,
 * glisser ailleurs déplace la photo, pincer zoome. Le parent doit remplir la fenêtre.
 */
export function MapCanvas({
  photo,
  src,
  frame,
  handles,
  labels,
  onAdd,
  onMove,
  children,
}: Props) {
  const { width_px: photoWidth, height_px: photoHeight } = photo;
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState<Point>([0, 0]);
  /** Absente tant que la personne n'a pas bougé la carte : le cadrage suit alors l'écran. */
  const [moved, setMoved] = useState<View>();
  const [hover, setHover] = useState<Hover | null>(null);
  /** Doigts posés, avec leur dernière position dans la fenêtre. */
  const fingers = useRef(new Map<number, Point>());
  /** Vrai dès que le geste n'est plus un simple appui. */
  const dragging = useRef(false);
  /** Croix tenue, et écart entre elle et le doigt, en pixels de la photo. */
  const held = useRef<{ id: string; offset: Point } | null>(null);

  useLayoutEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      setSize([entry!.contentRect.width, entry!.contentRect.height]);
    });
    observer.observe(box.current!);
    return () => observer.disconnect();
  }, []);

  const [width, height] = size;
  /** Garde la photo à l'écran, sans la réduire plus que nécessaire pour la voir entière. */
  const bounded = ({ center: [x, y], scale }: View): View => ({
    center: [clamp(x, 0, photoWidth), clamp(y, 0, photoHeight)],
    scale: Math.max(
      Math.min(scale, MAX_SCALE),
      Math.min(width / photoWidth, height / photoHeight),
    ),
  });

  function framed(): View {
    const xs = frame.map(([x]) => x);
    const ys = frame.map(([, y]) => y);
    const [left, right] = [Math.min(...xs), Math.max(...xs)];
    const [top, bottom] = [Math.min(...ys), Math.max(...ys)];
    return {
      center: [(left + right) / 2, (top + bottom) / 2],
      scale: Math.min(width / (right - left), height / (bottom - top)) * 0.85,
    };
  }

  const view = bounded(moved ?? framed());
  const {
    center: [centerX, centerY],
    scale,
  } = view;

  const toPhoto = ([x, y]: Point): Point => [
    centerX + (x - width / 2) / scale,
    centerY + (y - height / 2) / scale,
  ];
  const onPhoto = ([x, y]: Point): Point => [
    clamp(x, 0, photoWidth),
    clamp(y, 0, photoHeight),
  ];

  /** Le lieu affiché sous `from` passe sous `to`, après un zoom de `factor`. */
  function shift(from: Point, to: Point, factor = 1) {
    setMoved((current) => {
      const { center, scale: before } = bounded(current ?? view);
      const { scale: after } = bounded({ center, scale: before * factor });
      const along = (axis: 0 | 1) =>
        center[axis] +
        (from[axis] - size[axis] / 2) / before -
        (to[axis] - size[axis] / 2) / after;
      return bounded({ center: [along(0), along(1)], scale: after });
    });
  }

  // Molette ou pavé tactile, sur ordinateur. React attache `wheel` en mode passif, ce qui
  // empêcherait de bloquer le zoom de la page. Rattaché à chaque affichage pour rester à jour.
  useEffect(() => {
    const element = box.current!;
    function onWheel(event: WheelEvent) {
      event.preventDefault();
      const at: Point = [event.clientX, event.clientY];
      shift(at, at, Math.exp(-event.deltaY / 300));
    }
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  });

  function press(event: PointerEvent<SVGSVGElement>) {
    if (event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    const at: Point = [event.clientX, event.clientY];
    fingers.current.set(event.pointerId, at);
    if (fingers.current.size > 1) {
      // Un deuxième doigt : c'est un pincement, qui ne pose ni ne déplace de point.
      dragging.current = true;
      held.current = null;
      setHover(null);
      return;
    }
    dragging.current = false;
    const id = (event.target as Element).closest("[data-handle]")?.getAttribute("data-handle");
    const handle = handles.find((each) => each.id === id);
    const [x, y] = toPhoto(at);
    held.current = handle
      ? { id: handle.id, offset: [handle.point[0] - x, handle.point[1] - y] }
      : null;
  }

  function move(event: PointerEvent<SVGSVGElement>) {
    const from = fingers.current.get(event.pointerId);
    if (!from) return;
    const to: Point = [event.clientX, event.clientY];
    if (!dragging.current && distance(from, to) < TAP_PX) return;
    dragging.current = true;
    fingers.current.set(event.pointerId, to);

    if (held.current) {
      const { id, offset } = held.current;
      const [x, y] = toPhoto(to);
      const point = onPhoto([x + offset[0], y + offset[1]]);
      onMove(id, point);
      setHover({ client: to, point, scale });
      return;
    }
    const other = [...fingers.current].find(([id]) => id !== event.pointerId)?.[1];
    if (!other) return shift(from, to);
    const middle = (a: Point): Point => [(a[0] + other[0]) / 2, (a[1] + other[1]) / 2];
    // Deux doigts presque confondus donneraient un zoom démesuré.
    const spread = (a: Point) => Math.max(distance(a, other), 20);
    shift(middle(from), middle(to), spread(to) / spread(from));
  }

  function release(event: PointerEvent<SVGSVGElement>, tapped: boolean) {
    const at = fingers.current.get(event.pointerId);
    if (!at) return;
    fingers.current.delete(event.pointerId);
    if (tapped && !dragging.current && !held.current) onAdd(onPhoto(toPhoto(at)));
    held.current = null;
    setHover(null);
  }

  return (
    <div className="map-canvas" ref={box}>
      {width > 0 && height > 0 && (
        <>
          <img
            src={src}
            alt="Photo du jardin"
            width={photoWidth}
            height={photoHeight}
            draggable={false}
            style={{
              transform: `translate(${width / 2 - centerX * scale}px, ${height / 2 - centerY * scale}px) scale(${scale})`,
            }}
          />
          <svg
            viewBox={`${centerX - width / 2 / scale} ${centerY - height / 2 / scale} ${width / scale} ${height / scale}`}
            preserveAspectRatio="none"
            onPointerDown={press}
            onPointerMove={move}
            onPointerUp={(event) => release(event, true)}
            onPointerCancel={(event) => release(event, false)}
          >
            {children}
            {labels.map(({ id, point: [x, y], text }) => (
              <text
                key={id}
                className="map-label"
                x={x}
                y={y}
                fontSize={LABEL_PX / scale}
                textAnchor="middle"
              >
                {text}
              </text>
            ))}
            {handles.map(({ id, point: [x, y], label }) => (
              <g
                key={id}
                className="handle"
                data-handle={id}
                transform={`translate(${x} ${y}) scale(${HANDLE_PX / scale})`}
              >
                <circle r={GRAB_PX / HANDLE_PX} fill="transparent" />
                <path className="outline" d={TARGET} />
                <path d={TARGET} />
                {label && (
                  <text className="map-label" y={-1.4} fontSize={1.5} textAnchor="middle">
                    {label}
                  </text>
                )}
              </g>
            ))}
          </svg>
        </>
      )}
      {hover && (
        <Loupe photo={photo} src={src} hover={hover}>
          {children}
        </Loupe>
      )}
    </div>
  );
}
