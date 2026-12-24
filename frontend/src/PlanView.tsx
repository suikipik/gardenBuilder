import type { ParcelInput, ZoneType } from "./api";
import { area, gridStep, type Point } from "./geometry";

export const ZONE_LABELS: Record<ZoneType, string> = {
  terrace: "Terrasse",
  bed: "Massif",
  lawn: "Pelouse",
};

const formatNumber = (value: number) =>
  value.toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

const ticks = (from: number, to: number, step: number) =>
  Array.from({ length: Math.round((to - from) / step) + 1 }, (_, i) => from + i * step);

/** Plan métrique. Le SVG utilise y vers le bas : les ordonnées sont inversées à l'affichage. */
export function PlanView({ parcel }: { parcel: ParcelInput }) {
  const points = [parcel.boundary, ...parcel.zones.map((zone) => zone.polygon)].flat();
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
      {parcel.zones.length > 0 && (
        <ul className="legend">
          {parcel.zones.map((zone) => (
            <li key={zone.id} className={zone.type}>
              {ZONE_LABELS[zone.type]} : {formatNumber(area(zone.polygon))} m²
            </li>
          ))}
        </ul>
      )}
    </figure>
  );
}
