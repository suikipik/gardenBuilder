import type { ReactNode } from "react";
import type { Photo } from "./api";
import type { Point } from "./geometry";

const SIZE = 180;
const GAP = 28;
const MAGNIFICATION = 4;
/** Au-delà, agrandir ne montre plus que des pixels. */
const MAX_SCREEN_PX_PER_PHOTO_PX = 10;

export interface Hover {
  /** Position du curseur dans la fenêtre. */
  client: Point;
  /** Point de la photo sous le curseur. */
  point: Point;
  /** Pixels écran par pixel de photo. */
  scale: number;
}

interface Props {
  photo: Photo;
  src: string;
  hover: Hover;
  /** Tracés à superposer, en pixels de la photo. */
  children: ReactNode;
}

/** Bulle agrandie de ce qui se trouve sous le curseur, centrée sur le pixel visé. */
export function Loupe({ photo, src, hover, children }: Props) {
  const scale = Math.min(hover.scale * MAGNIFICATION, MAX_SCREEN_PX_PER_PHOTO_PX);
  if (scale < hover.scale * 1.5) return null;

  const [x, y] = hover.client;
  const [px, py] = hover.point;
  const left = x + GAP + SIZE > window.innerWidth ? x - GAP - SIZE : x + GAP;
  // Sur un téléphone en paysage, la loupe ne tient pas toujours au-dessus ni au-dessous.
  const top =
    y - GAP - SIZE < 0 ? Math.min(y + GAP, window.innerHeight - SIZE) : y - GAP - SIZE;
  const extent = SIZE / scale;

  return (
    <div
      className="loupe"
      data-testid="loupe"
      aria-hidden="true"
      style={{
        width: SIZE,
        height: SIZE,
        left,
        top,
        backgroundImage: `url("${src}")`,
        backgroundSize: `${photo.width_px * scale}px ${photo.height_px * scale}px`,
        backgroundPosition: `${SIZE / 2 - px * scale}px ${SIZE / 2 - py * scale}px`,
      }}
    >
      <svg viewBox={`${px - extent / 2} ${py - extent / 2} ${extent} ${extent}`}>{children}</svg>
      <svg className="crosshair" viewBox="-50 -50 100 100">
        <path className="outline" d="M-50 0H-4M4 0H50M0 -50V-4M0 4V50" />
        <path d="M-50 0H-4M4 0H50M0 -50V-4M0 4V50" />
      </svg>
    </div>
  );
}
