import { marksAlong, type Point } from "./geometry";

export const svgPoints = (points: Point[]) => points.map(([x, y]) => `${x},${-y}`).join(" ");

/** Ruisseau à sa largeur, avec des flèches de `arrow` mètres dans le sens de l'eau. */
export function StreamPreview({
  path,
  width,
  arrow,
}: {
  path: Point[];
  width: number;
  arrow: number;
}) {
  return (
    <>
      <polyline
        className="stream"
        points={svgPoints(path)}
        style={{ strokeWidth: width, vectorEffect: "none" }}
      />
      {marksAlong(path, arrow * 4).map(({ at: [x, y], angleDeg }, index) => (
        <path
          key={index}
          className="flow"
          transform={`translate(${x} ${-y}) rotate(${-angleDeg}) scale(${arrow / 2})`}
          d="M1 0L-1 0.8L-0.5 0L-1 -0.8Z"
        />
      ))}
    </>
  );
}
