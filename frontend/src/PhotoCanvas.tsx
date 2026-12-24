import { type PointerEvent, useRef } from "react";
import type { Photo } from "./api";
import type { Point } from "./geometry";

export interface Shape {
  id: string;
  className: string;
  points: Point[];
  closed: boolean;
}

interface Props {
  photo: Photo;
  src: string;
  shapes: Shape[];
  activeId: string;
  onAdd: (point: Point) => void;
  onMove: (index: number, point: Point) => void;
}

/** Photo sur laquelle on trace : un clic ajoute un point, un glisser déplace un point actif. */
export function PhotoCanvas({ photo, src, shapes, activeId, onAdd, onMove }: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const active = shapes.find((shape) => shape.id === activeId);
  const radius = Math.max(photo.width_px, photo.height_px) / 90;

  function toPhoto(clientX: number, clientY: number): Point {
    const box = svg.current!.getBoundingClientRect();
    const clamp = (value: number) => Math.min(1, Math.max(0, value));
    return [
      clamp((clientX - box.left) / box.width) * photo.width_px,
      clamp((clientY - box.top) / box.height) * photo.height_px,
    ];
  }

  function drag(event: PointerEvent<SVGCircleElement>, index: number) {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      onMove(index, toPhoto(event.clientX, event.clientY));
    }
  }

  return (
    <div className="photo-canvas">
      <img src={src} alt="Photo du jardin" width={photo.width_px} height={photo.height_px} />
      <svg
        ref={svg}
        data-testid="photo-canvas"
        viewBox={`0 0 ${photo.width_px} ${photo.height_px}`}
        preserveAspectRatio="none"
        onClick={(event) => onAdd(toPhoto(event.clientX, event.clientY))}
      >
        {shapes.map(({ id, className, points, closed }) => {
          const Tag = closed ? "polygon" : "polyline";
          return <Tag key={id} className={className} points={points.join(" ")} />;
        })}
        {active?.points.map(([x, y], index) => (
          <circle
            key={index}
            className="handle"
            cx={x}
            cy={y}
            r={radius}
            onClick={(event) => event.stopPropagation()}
            onPointerDown={(event) => event.currentTarget.setPointerCapture(event.pointerId)}
            onPointerMove={(event) => drag(event, index)}
          />
        ))}
      </svg>
    </div>
  );
}
