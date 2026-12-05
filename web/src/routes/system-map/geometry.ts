import { nodeById, NODE_H, stageY, type MapEdge } from "@/domain/systemMap";

type Pt = readonly [number, number];

export function edgePoints(e: MapEdge): Pt[] {
  if (e.via) return [...e.via];
  const a = nodeById(e.from);
  const b = nodeById(e.to);
  if (!a || !b) return [];
  const ay = stageY(a.stage);
  const by = stageY(b.stage);
  if (ay === by) {
    const d = b.x > a.x ? 1 : -1;
    return [[a.x + (d * a.w) / 2, ay], [b.x - (d * b.w) / 2, by]];
  }
  const s: Pt = [a.x, ay + NODE_H / 2];
  const t: Pt = [b.x, by - NODE_H / 2];
  const my = (s[1] + t[1]) / 2;
  return s[0] === t[0] ? [s, t] : [s, [s[0], my], [t[0], my], t];
}

export function roundedPath(pts: readonly Pt[], r = 6): string {
  const first = pts[0];
  const z = pts[pts.length - 1];
  if (!first || !z) return "";
  let d = `M${first[0]} ${first[1]}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const [x0, y0] = pts[i - 1] ?? first;
    const [x1, y1] = pts[i] ?? first;
    const [x2, y2] = pts[i + 1] ?? z;
    const l1 = Math.hypot(x1 - x0, y1 - y0) || 1;
    const l2 = Math.hypot(x2 - x1, y2 - y1) || 1;
    const rr = Math.min(r, l1 / 2, l2 / 2);
    d += ` L${x1 - ((x1 - x0) / l1) * rr} ${y1 - ((y1 - y0) / l1) * rr} Q${x1} ${y1} ${x1 + ((x2 - x1) / l2) * rr} ${y1 + ((y2 - y1) / l2) * rr}`;
  }
  return `${d} L${z[0]} ${z[1]}`;
}
