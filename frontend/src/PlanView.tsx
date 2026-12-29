import { type ReactNode, useId, useMemo, useState } from "react";
import type { Parcel, Plant, PlantKind } from "./api";
import { area, centroid, gridStep, pathLength, type Point } from "./geometry";
import { formatNumber, KIND_LABEL, letter, zoneClass, zoneLabel } from "./labels";
import { contours, contourStep } from "./terrain";

const ticks = (from: number, to: number, step: number) =>
  Array.from({ length: Math.round((to - from) / step) + 1 }, (_, i) => from + i * step);

/** Coins du carré qui entoure une couronne. */
export function crownBounds({
  position_m: [x, y],
  crown_diameter_m: d,
}: Pick<Plant, "position_m" | "crown_diameter_m">): Point[] {
  return [
    [x - d / 2, y - d / 2],
    [x + d / 2, y + d / 2],
  ];
}

interface Props {
  parcel: Parcel;
  plants?: (Plant & { kind: PlantKind; shadow_offset_m?: Point })[];
  /** Points à garder dans le cadre, pour comparer plusieurs états à la même échelle. */
  frame?: Point[];
  /** Plantes à faire ressortir : sélectionnée ou survolée. */
  highlightedIds?: (string | undefined)[];
  /** Cadre sur la parcelle et les plantes ; les zones qui débordent sont coupées. */
  focusParcel?: boolean;
  /** Légende dépliée, à côté du plan si la largeur le permet. */
  wide?: boolean;
  onSelect?: (id: string) => void;
  onHover?: (id?: string) => void;
  /** Tracés SVG superposés, en mètres, ordonnées inversées. */
  children?: ReactNode;
}

/** Plan métrique. Le SVG utilise y vers le bas : les ordonnées sont inversées à l'affichage. */
export function PlanView({
  parcel,
  plants = [],
  frame = [],
  highlightedIds = [],
  focusParcel = false,
  wide = false,
  onSelect,
  onHover,
  children,
}: Props) {
  const clipId = useId();
  const { terrain } = parcel;
  const [showContours, setShowContours] = useState(true);
  const lines = useMemo(() => (terrain ? contours(terrain) : []), [terrain]);
  const surroundings = focusParcel
    ? []
    : [
        ...parcel.zones.flatMap((zone) => zone.polygon),
        ...parcel.watercourses.flatMap((watercourse) => watercourse.path),
      ];
  const points = [
    ...parcel.boundary,
    ...surroundings,
    ...frame,
    ...plants.flatMap(crownBounds),
  ];
  const xs = points.map(([x]) => x);
  const ys = points.map(([, y]) => y);
  const extent = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
  const step = gridStep(extent);
  const minX = Math.floor(Math.min(...xs) / step) * step;
  const maxX = Math.ceil(Math.max(...xs) / step) * step;
  const minY = Math.floor(Math.min(...ys) / step) * step;
  const maxY = Math.ceil(Math.max(...ys) / step) * step;

  const unit = extent / 100;
  const margin = unit * 12;
  // Une zone peut avoir son centre hors du cadre : son repère reste au bord.
  const clampX = (x: number) => Math.min(maxX - unit * 3, Math.max(minX + unit * 3, x));
  const clampY = (y: number) => Math.min(maxY - unit * 3, Math.max(minY + unit * 3, y));
  const label = (value: number) => Number(value.toFixed(3)).toLocaleString("fr-FR");
  const path = (polygon: Point[]) => polygon.map(([x, y]) => `${x},${-y}`).join(" ");

  // Hauteur écrite une fois par courbe entière, là où elle passe le plus près du centre.
  const [centerX, centerY] = centroid(parcel.boundary);
  const heights = lines
    .filter(({ height_m }) => Number.isInteger(height_m))
    .map(({ height_m, segments }) => {
      const away = ([x, y]: Point) => Math.hypot(x - centerX, y - centerY);
      const nearest = segments.reduce((best, segment) =>
        away(segment[0]) < away(best[0]) ? segment : best,
      );
      return { height_m, point: nearest[0] };
    })
    .filter(({ point: [x, y] }) => x > minX && x < maxX && y > minY && y < maxY);

  const kinds = (Object.keys(KIND_LABEL) as PlantKind[]).filter((kind) =>
    plants.some((plant) => plant.kind === kind),
  );

  return (
    <figure className={wide ? "plan wide" : "plan"}>
      <svg
        role="img"
        aria-label="Plan 2D de la parcelle"
        viewBox={`${minX - margin} ${-maxY - margin} ${maxX - minX + 2 * margin} ${maxY - minY + 2 * margin}`}
        fontSize={unit * 3.5}
      >
        <g className="grid">
          {ticks(minX, maxX, step).map((x) => (
            <g key={x}>
              <line x1={x} x2={x} y1={-minY} y2={-maxY} />
              <text x={x} y={-minY + unit * 6} textAnchor="middle">
                {label(x)}
              </text>
            </g>
          ))}
          {ticks(minY, maxY, step).map((y) => (
            <g key={y}>
              <line x1={minX} x2={maxX} y1={-y} y2={-y} />
              <text x={minX - unit * 2} y={-y + unit * 1.2} textAnchor="end">
                {label(y)}
              </text>
            </g>
          ))}
        </g>
        <clipPath id={clipId}>
          <rect x={minX} y={-maxY} width={maxX - minX} height={maxY - minY} />
        </clipPath>
        <g clipPath={`url(#${clipId})`}>
          <polygon className="boundary" points={path(parcel.boundary)} />
          {showContours && terrain && (
            <g className="contours">
              {lines.map(({ height_m, segments }) => (
                <path
                  key={height_m}
                  className={Number.isInteger(height_m) ? "main" : undefined}
                  d={segments.map(([a, b]) => `M${a[0]} ${-a[1]}L${b[0]} ${-b[1]}`).join("")}
                />
              ))}
              {heights.map(({ height_m, point: [x, y] }) => (
                <text key={height_m} x={x} y={-y + unit} fontSize={unit * 2.4} textAnchor="middle">
                  {height_m}
                </text>
              ))}
            </g>
          )}
          {parcel.zones.map((zone) => (
            <polygon key={zone.id} className={`zone ${zoneClass(zone)}`} points={path(zone.polygon)}>
              <title>{zoneLabel(zone)}</title>
            </polygon>
          ))}
          {parcel.watercourses.map((watercourse) => (
            <polyline
              key={watercourse.id}
              className="stream"
              points={path(watercourse.path)}
              style={{ strokeWidth: watercourse.width_m, vectorEffect: "none" }}
            >
              <title>Ruisseau</title>
            </polyline>
          ))}
          <g className="shadows">
            {plants.map(
              ({ id, position_m: [x, y], crown_diameter_m, shadow_offset_m: offset }) =>
                offset && (
                  <line
                    key={id}
                    x1={x}
                    y1={-y}
                    x2={x + offset[0]}
                    y2={-y - offset[1]}
                    style={{ strokeWidth: crown_diameter_m, vectorEffect: "none" }}
                  />
                ),
            )}
          </g>
        </g>
        {parcel.zones.map((zone, index) => {
          const [x, y] = centroid(zone.polygon);
          return (
            <text
              key={zone.id}
              className="map-label"
              x={clampX(x)}
              y={-clampY(y) + unit * 1.3}
              textAnchor="middle"
            >
              {letter(index)}
              {zone.species_id && (
                <tspan x={clampX(x)} dy={unit * 2.8} fontSize={unit * 2.4}>
                  {zoneLabel(zone)}
                </tspan>
              )}
            </text>
          );
        })}
        {parcel.watercourses.map(({ id, path }, index) => {
          const [x, y] = path[Math.floor(path.length / 2)]!;
          return (
            <text
              key={id}
              className="map-label"
              x={clampX(x)}
              y={-clampY(y) - unit * 1.5}
              textAnchor="middle"
            >
              {letter(parcel.zones.length + index)}
            </text>
          );
        })}
        {plants.map((plant, index) => {
          const {
            id,
            kind,
            name,
            position_m: [x, y],
            crown_diameter_m,
          } = plant;
          const highlighted = highlightedIds.includes(id);
          return (
            <g
              key={id}
              className="plant"
              onClick={() => onSelect?.(id)}
              onPointerEnter={() => onHover?.(id)}
              onPointerLeave={() => onHover?.()}
            >
              <title>{`${index + 1}. ${name}`}</title>
              <circle
                className={`crown ${kind}${highlighted ? " selected" : ""}`}
                cx={x}
                cy={-y}
                r={crown_diameter_m / 2}
              />
              <text
                className={highlighted ? "map-label selected" : "map-label"}
                x={x}
                y={-y - crown_diameter_m / 2 - unit * 0.8}
                textAnchor="middle"
              >
                {index + 1}
              </text>
            </g>
          );
        })}
        {children}
        <g
          className="north"
          transform={`translate(${maxX + margin / 2} ${-maxY - margin / 2}) rotate(${parcel.north_angle_deg}) scale(${unit})`}
        >
          <path d="M0 -5 L3 4 L0 2 L-3 4 Z" />
        </g>
      </svg>
      <details open={wide}>
        <summary>Légende</summary>
        <p className="hint">
          Surface : {formatNumber(area(parcel.boundary))} m². Grille en mètres, un carreau ={" "}
          {label(step)} m. La flèche indique le nord.
        </p>
        {terrain && (
          <label className="check">
            <input
              type="checkbox"
              checked={showContours}
              onChange={(event) => setShowContours(event.target.checked)}
            />
            Courbes de niveau tous les {label(contourStep(terrain))} m, depuis le point le plus bas
            (relief indicatif)
          </label>
        )}
        <ul className="legend">
          {kinds.map((kind) => (
            <li key={kind} className={kind}>
              {KIND_LABEL[kind]}
            </li>
          ))}
          {plants.some((plant) => plant.shadow_offset_m) && (
            <li className="shadow">Ombre indicative</li>
          )}
          {parcel.zones.map((zone, index) => (
            <li key={zone.id} className={zoneClass(zone)}>
              {letter(index)}. {zoneLabel(zone)} : {formatNumber(area(zone.polygon))} m²
              {zone.height_m && `, ${formatNumber(zone.height_m)} m de haut`}
            </li>
          ))}
          {parcel.watercourses.map((watercourse, index) => (
            <li key={watercourse.id} className="stream">
              {letter(parcel.zones.length + index)}. Ruisseau :{" "}
              {formatNumber(pathLength(watercourse.path))} m de long
            </li>
          ))}
        </ul>
      </details>
    </figure>
  );
}
