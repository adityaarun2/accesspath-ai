import campus from "@/lib/campus.json";

/** Campus building outlines, turned so Manhattan's avenues run straight up the page. */
const TURN = (-29 * Math.PI) / 180;
const CENTRE = [40.8078, -73.9621];

function project([lat, lon]: number[]): [number, number] {
  const x = (lon - CENTRE[1]) * 111320 * 0.757;
  const y = (lat - CENTRE[0]) * 111320;
  return [x * Math.cos(TURN) + y * Math.sin(TURN), -(-x * Math.sin(TURN) + y * Math.cos(TURN))];
}
const path = (points: number[][]) => points.map((p, i) => `${i ? "L" : "M"}${project(p).map((v) => v.toFixed(1)).join(" ")}`).join("");
const OUTLINES = (campus.outlines as [string, number[][]][]).map(([name, outline]) => ({ name, d: path(outline) + "Z" }));

type Props = { line?: number[][]; destination?: string; className?: string };

/** Decorative by default. With a destination it becomes a labelled figure; the page always gives the
    same information as text. */
export function CampusMap({ line = campus.route, destination, className = "" }: Props) {
  const points = line.map(project);
  const [start, end] = [points[0], points[points.length - 1]];
  const xs = points.map((p) => p[0]);
  const ys = points.map((p) => p[1]);
  const pad = 70;
  const box = destination && points.length
    ? [Math.min(...xs) - pad, Math.min(...ys) - pad, Math.max(...xs) - Math.min(...xs) + 2 * pad, Math.max(...ys) - Math.min(...ys) + 2 * pad]
    : [-215, -345, 430, 560];
  return (
    <svg viewBox={box.join(" ")} className={className} role={destination ? "img" : undefined} aria-hidden={destination ? undefined : true}
      aria-label={destination ? `Map of the step-free path to ${destination}. The same path is described in text.` : undefined}>
      {OUTLINES.map((o) => (
        <path key={o.name} d={o.d} fill="#eef2ec" stroke="#a9b8ae" strokeWidth="1" />
      ))}
      {points.length > 1 && (
        <>
          <path className="route" pathLength={1} d={path(line)} fill="none" stroke="#176b50" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
          <circle cx={start[0]} cy={start[1]} r="6" fill="#f8f9f6" stroke="#176b50" strokeWidth="3.5" />
          <circle cx={end[0]} cy={end[1]} r="7" fill="#176b50" />
        </>
      )}
    </svg>
  );
}
