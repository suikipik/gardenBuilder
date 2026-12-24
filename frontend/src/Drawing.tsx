import type { Point } from "./geometry";

export interface Shape {
  id: string;
  className: string;
  points: Point[];
  closed: boolean;
  /** Largeur réelle du trait, en unités du dessin ; sinon trait fin constant à l'écran. */
  width?: number;
}

export function Drawing({ shapes }: { shapes: Shape[] }) {
  return shapes.map(({ id, className, points, closed, width }) => {
    const Tag = closed ? "polygon" : "polyline";
    return (
      <Tag
        key={id}
        className={className}
        points={points.join(" ")}
        style={width ? { strokeWidth: width, vectorEffect: "none" } : undefined}
      />
    );
  });
}
