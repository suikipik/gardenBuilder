import type { ParcelInput, Plant, PlantKind } from "./api";
import { area, gridStep, pathLength, type Point } from "./geometry";
import { formatNumber, ZONE_LABELS } from "./labels";

const ticks = (from: number, to: number, step: number) =>
  Array.from({ length: Math.round((to - from) / step) + 1 }, (_, i) => from + i * step);

interface Props {
  parcel: ParcelInput;
  plants?: (Plant & { kind: PlantKind })[];
  selectedId?: string;
}

/** Plan métrique. Le SVG utilise y vers le bas : les ordonnées sont inversées à l'affichage. */
export function PlanView({ parcel, plants = [], selectedId }: Props) {
  const points = [
    ...parcel.boundary,
    ...parcel.zones.flatMap((zone) => zone.polygon),
    ...parcel.watercourses.flatMap((watercourse) => watercourse.path),
    ...plants.flatMap(({ position_m: [x, y], crown_diameter_m: d }): Point[] => [
      [x - d / 2, y - d / 2],
      [x + d / 2, y + d / 2],
    ]),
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
  const label = (value: number) => Number(value.toFixed(3)).toLocaleString("fr-FR");
  const path = (polygon: Point[]) => polygon.map(([x, y]) => `${x},${-y}`).join(" ");

  return (
    <figure className="plan">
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
        <polygon className="boundary" points={path(parcel.boundary)} />
        {parcel.zones.map((zone) => (
          <polygon key={zone.id} className={`zone ${zone.type}`} points={path(zone.polygon)}>
            <title>{ZONE_LABELS[zone.type]}</title>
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
        {plants.map((plant) => (
          <circle
            key={plant.id}
            className={`crown ${plant.kind}${plant.id === selectedId ? " selected" : ""}`}
            cx={plant.position_m[0]}
            cy={-plant.position_m[1]}
            r={plant.crown_diameter_m / 2}
          >
            <title>{plant.name}</title>
          </circle>
        ))}
        <g
          className="north"
          transform={`translate(${maxX + margin / 2} ${-maxY - margin / 2}) rotate(${parcel.north_angle_deg}) scale(${unit})`}
        >
          <path d="M0 -5 L3 4 L0 2 L-3 4 Z" />
        </g>
      </svg>
      <figcaption>
        Surface : {formatNumber(area(parcel.boundary))} m². Grille en mètres, un carreau ={" "}
        {label(step)} m. La flèche indique le nord.
      </figcaption>
      <ul className="legend">
        {parcel.zones.map((zone) => (
          <li key={zone.id} className={zone.type}>
            {ZONE_LABELS[zone.type]} : {formatNumber(area(zone.polygon))} m²
          </li>
        ))}
        {parcel.watercourses.map((watercourse) => (
          <li key={watercourse.id} className="stream">
            Ruisseau : {formatNumber(pathLength(watercourse.path))} m de long
          </li>
        ))}
      </ul>
    </figure>
  );
}
