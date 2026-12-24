// Lays out the process map: which boxes and lines to show, and where.
import dagre from "@dagrejs/dagre";
import type { Flow, ProcessMap } from "./types.ts";

export const BOX = { width: 176, height: 46 };
const COMMON = 0.05; // lines used by fewer cases are hidden at first

export interface Line extends Flow {
  id: string;
  marked: boolean;
  /** More than half of all cases go this way. */
  usual: boolean;
  points: { x: number; y: number }[];
  thickness: number;
  label: { x: number; y: number };
}

export interface Layout {
  boxes: { id: string; count: number; marked: boolean; x: number; y: number }[];
  lines: Line[];
  hidden: number;
}

const PROBLEMS = ["paid_before_receipt", "duplicate_payment", "late_payment"];

/** The parts of the map where a problem becomes visible. */
export function isMarked(problem: string | undefined, flow: Flow): boolean {
  switch (problem) {
    case "paid_before_receipt":
      return flow.from === "Pay Invoice" && flow.to === "Receive Goods";
    case "duplicate_payment":
      return flow.from === "Pay Invoice" && /Invoice$/.test(flow.to);
    case "late_payment":
      return flow.from === "Approve Invoice" && flow.to === "Pay Invoice";
    case "repeated_step":
      return flow.from === flow.to;
    default:
      return false;
  }
}

export function layout(map: ProcessMap, problem: string | undefined, all: boolean): Layout {
  const most = Math.max(1, ...map.flows.map((f) => f.count));
  const shown = map.flows.filter(
    (f) => all || f.count >= COMMON * map.orders || isMarked(problem, f),
  );
  const graph = new dagre.graphlib.Graph({ multigraph: true });
  graph.setGraph({ rankdir: "TB", nodesep: 50, ranksep: 52, edgesep: 26, marginx: 12, marginy: 12, acyclicer: "greedy" });
  graph.setDefaultEdgeLabel(() => ({}));
  for (const { activity } of map.activities) graph.setNode(activity, { ...BOX });
  // The same lines count whichever problem is chosen, so the boxes stay put.
  for (const f of map.flows) {
    const counts = f.count >= COMMON * map.orders || PROBLEMS.some((p) => isMarked(p, f));
    if (counts && f.from !== f.to) {
      graph.setEdge(f.from, f.to, { weight: Math.ceil((10 * f.count) / most) });
    }
  }
  dagre.layout(graph);

  const at = (name: string) => graph.node(name) as { x: number; y: number };
  const marked = new Set<string>();
  const lines = shown.map((f): Line => {
    const mark = isMarked(problem, f);
    if (mark) marked.add(f.from).add(f.to);
    const edge = f.from !== f.to && graph.edge(f.from, f.to);
    const points = edge ? edge.points : detour(at(f.from), at(f.to));
    const paired = shown.some((o) => o.from === f.to && o.to === f.from && o.from !== o.to);
    return {
      ...f,
      id: `${f.from} > ${f.to}`,
      marked: mark,
      usual: f.count > map.orders / 2,
      points,
      label: along(points, paired ? 0.3 : 0.5), // so that two opposite lines keep their numbers apart
      thickness: mark ? 6 : 1.5 + 5 * Math.sqrt(f.count / most), // marked ones carry dots, so they need room
    };
  });
  return {
    boxes: map.activities.map(({ activity, count }) => ({
      id: activity, count, marked: marked.has(activity), ...at(activity),
    })),
    lines: lines.sort((a, b) => rank(a) - rank(b)), // usual ones over rare ones, marked ones on top
    hidden: map.flows.length - shown.length + map.flows_not_shown,
  };
}

const rank = (line: Line) => (line.marked ? 2 : line.usual ? 1 : 0);

type Point = { x: number; y: number };

/** Rare lines are drawn around the right side, so they never run through other boxes' text. */
function detour(from: Point, to: Point): Point[] {
  const right = { x: from.x + BOX.width / 2, y: from.y + (from.y === to.y ? -9 : 0) };
  const end = { x: to.x + BOX.width / 2, y: to.y + (from.y === to.y ? 9 : 0) };
  const out = Math.max(right.x, end.x) + 34 + Math.abs(from.y - to.y) * 0.12;
  return [right, { x: out, y: right.y }, { x: out, y: end.y }, end];
}

/** A line through all points with rounded corners. */
export function path(points: Point[]): string {
  const [first, ...rest] = points;
  if (!first) return "";
  let d = `M${first.x},${first.y}`;
  rest.forEach((point, i) => {
    const next = rest[i + 1];
    d += next
      ? ` Q${point.x},${point.y} ${(point.x + next.x) / 2},${(point.y + next.y) / 2}`
      : ` L${point.x},${point.y}`;
  });
  return d;
}

/** The point at this share of a line's length. */
function along(points: Point[], share: number): Point {
  const lengths = points.slice(1).map((p, i) => Math.hypot(p.x - points[i]!.x, p.y - points[i]!.y));
  let left = share * lengths.reduce((a, b) => a + b, 0);
  for (const [i, length] of lengths.entries()) {
    if (left <= length) {
      const [a, b] = [points[i]!, points[i + 1]!];
      const t = length ? left / length : 0;
      return { x: a.x + t * (b.x - a.x), y: a.y + t * (b.y - a.y) };
    }
    left -= length;
  }
  return points.at(-1)!;
}
