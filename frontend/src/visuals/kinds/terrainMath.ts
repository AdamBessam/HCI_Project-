// Procedural terrain mathematics ported directly from Agent D's prototype (js/terrain.js).
// Everything (contours, lakes, profiles, contour crossings, steepest-descent flow) is derived from one analytic
// height specification so maps, 3D views, elevation profiles and answer keys stay geometrically consistent.

import type { TerrainFeature, TerrainLake, TerrainScene } from "../types";

export interface Grid {
  nx: number;
  ny: number;
  W: number;
  H: number;
  sx: number;
  sy: number;
  z: Float64Array;
  min: number;
  max: number;
}

export interface ContourLine {
  pts: [number, number][];
  closed: boolean;
}

export interface ContourSet {
  level: number;
  lines: ContourLine[];
}

export interface SampledPoint {
  x: number;
  y: number;
  d: number;
}

export interface ProfilePoint extends SampledPoint {
  z: number;
}

export interface Crossing {
  level: number;
  dir: 1 | -1;
  d: number;
  x: number;
  y: number;
}

export interface ResolvedLake extends TerrainLake {
  level: number;
  poly: [number, number][] | null;
}

export interface Land {
  spec: TerrainScene;
  W: number;
  H: number;
  h: (x: number, y: number) => number;
  g: Grid;
  interval: number;
  lakes: ResolvedLake[];
  cs: ContourSet[];
}

// ---------- deterministic value noise ----------

function hash(ix: number, iy: number, seed: number): number {
  let h = (Math.imul(ix, 374761393) + Math.imul(iy, 668265263) + Math.imul(seed, 1442695041)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  h ^= h >>> 16;
  return (h >>> 0) / 4294967295;
}

export function vnoise(x: number, y: number, seed: number): number {
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = x - ix;
  const fy = y - iy;
  const sx = fx * fx * (3 - 2 * fx);
  const sy = fy * fy * (3 - 2 * fy);
  const a = hash(ix, iy, seed);
  const b = hash(ix + 1, iy, seed);
  const c = hash(ix, iy + 1, seed);
  const d = hash(ix + 1, iy + 1, seed);
  return (a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy) * 2 - 1;
}

// ---------- paths ----------

/** Centripetal Catmull-Rom through the given points, returned as a dense polyline. */
export function smoothPath(pts: readonly [number, number][], per = 24): [number, number][] {
  if (pts.length < 3) {
    const out: [number, number][] = [];
    for (let i = 0; i < pts.length - 1; i++) {
      for (let k = 0; k < per; k++) {
        const t = k / per;
        out.push([pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t]);
      }
    }
    if (pts.length) out.push([pts[pts.length - 1][0], pts[pts.length - 1][1]]);
    return out;
  }
  const P: [number, number][] = [
    [2 * pts[0][0] - pts[1][0], 2 * pts[0][1] - pts[1][1]],
    ...pts,
    [2 * pts[pts.length - 1][0] - pts[pts.length - 2][0], 2 * pts[pts.length - 1][1] - pts[pts.length - 2][1]],
  ];
  const out: [number, number][] = [];
  const tj = (ti: number, a: [number, number], b: [number, number]) =>
    ti + Math.pow(Math.hypot(b[0] - a[0], b[1] - a[1]) || 1e-6, 0.5);
  for (let i = 1; i < P.length - 2; i++) {
    const p0 = P[i - 1], p1 = P[i], p2 = P[i + 1], p3 = P[i + 2];
    const t0 = 0, t1 = tj(t0, p0, p1), t2 = tj(t1, p1, p2), t3 = tj(t2, p2, p3);
    for (let k = 0; k < per; k++) {
      const t = t1 + (t2 - t1) * (k / per);
      const calc = (d: 0 | 1) => {
        const A1 = ((t1 - t) * p0[d] + (t - t0) * p1[d]) / (t1 - t0);
        const A2 = ((t2 - t) * p1[d] + (t - t1) * p2[d]) / (t2 - t1);
        const A3 = ((t3 - t) * p2[d] + (t - t2) * p3[d]) / (t3 - t2);
        const B1 = ((t2 - t) * A1 + (t - t0) * A2) / (t2 - t0);
        const B2 = ((t3 - t) * A2 + (t - t1) * A3) / (t3 - t1);
        return ((t2 - t) * B1 + (t - t1) * B2) / (t2 - t1);
      };
      out.push([calc(0), calc(1)]);
    }
  }
  out.push([pts[pts.length - 1][0], pts[pts.length - 1][1]]);
  return out;
}

export function resample(line: readonly [number, number][], ds: number): SampledPoint[] {
  const cum = [0];
  for (let i = 1; i < line.length; i++) {
    cum.push(cum[i - 1] + Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]));
  }
  const total = cum[cum.length - 1];
  const n = Math.max(1, Math.round(total / ds));
  const out: SampledPoint[] = [];
  let k = 0;
  for (let s = 0; s <= n; s++) {
    const d = (total * s) / n;
    while (k < cum.length - 2 && cum[k + 1] < d) k++;
    const segLen = cum[k + 1] - cum[k] || 1e-9;
    const t = Math.min(1, Math.max(0, (d - cum[k]) / segLen));
    out.push({
      x: line[k][0] + (line[k + 1][0] - line[k][0]) * t,
      y: line[k][1] + (line[k + 1][1] - line[k][1]) * t,
      d,
    });
  }
  return out;
}

function distToPolyline(px: number, py: number, line: readonly [number, number][]): [number, number, number] {
  let best = Infinity, bestT = 0, acc = 0;
  for (let i = 1; i < line.length; i++) {
    const ax = line[i - 1][0], ay = line[i - 1][1], bx = line[i][0], by = line[i][1];
    const vx = bx - ax, vy = by - ay, L2 = vx * vx + vy * vy || 1e-9, L = Math.sqrt(L2);
    let t = ((px - ax) * vx + (py - ay) * vy) / L2;
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    const qx = ax + vx * t - px, qy = ay + vy * t - py, d2 = qx * qx + qy * qy;
    if (d2 < best) { best = d2; bestT = acc + t * L; }
    acc += L;
  }
  return [Math.sqrt(best), bestT, acc];
}

// ---------- height function ----------

export function normalizedFeatures(spec: TerrainScene): TerrainFeature[] {
  if (spec.features?.length) return spec.features;
  if (spec.relief) {
    const out: TerrainFeature[] = [];
    const gx = spec.relief.tilt?.[0] ?? spec.relief.gx ?? 0;
    const gy = spec.relief.tilt?.[1] ?? spec.relief.gy ?? 0;
    if (spec.relief.base != null || gx !== 0 || gy !== 0) {
      out.push({ type: "plane", z: spec.relief.base ?? 0, gx, gy });
    }
    return [...out, ...(spec.relief.features ?? [])];
  }
  return [];
}

export function makeHeightFn(spec: TerrainScene): (x: number, y: number) => number {
  const [W, H] = spec.size ?? [4000, 3000];
  const rawFeatures = normalizedFeatures(spec);
  const feats = rawFeatures.map((f) => {
    if (f.type === "ridge" || f.type === "valley") {
      const line = smoothPath(f.path, 16);
      let total = 0;
      for (let i = 1; i < f.path.length; i++) {
        total += Math.hypot(f.path[i][0] - f.path[i - 1][0], f.path[i][1] - f.path[i - 1][1]);
      }
      return { ...f, line, total };
    }
    return f;
  });
  const deg = Math.PI / 180;
  return function h(x: number, y: number): number {
    let z = 0;
    for (const f of feats) {
      switch (f.type) {
        case "plane":
        case "tilt":
          z += (f.z ?? f.base ?? 0) + (f.gx ?? 0) * (x - W / 2) + (f.gy ?? 0) * (y - H / 2);
          break;
        case "hill":
        case "basin": {
          const a = (f.rot ?? 0) * deg, c = Math.cos(a), s = Math.sin(a);
          const dx = x - f.at[0], dy = y - f.at[1];
          const u = dx * c + dy * s, v = -dx * s + dy * c;
          const r = Array.isArray(f.r) ? f.r : [f.r, f.r, f.r, f.r];
          const rx = u < 0 ? r[0] : r[1], ry = v < 0 ? r[2] : r[3];
          const q = (u / rx) * (u / rx) + (v / ry) * (v / ry);
          const val = Math.exp(-0.5 * Math.pow(q, f.p ?? 1));
          z += (f.type === "basin" ? -1 : 1) * f.h * val;
          break;
        }
        case "ridge":
        case "valley": {
          const rf = f as Extract<TerrainFeature, { type: "ridge" | "valley" }> & { line: [number, number][] };
          const [d, t, total] = distToPolyline(x, y, rf.line);
          const u = Math.min(1, Math.max(0, t / (total || 1)));
          const hs = Array.isArray(rf.h) ? rf.h : [rf.h, rf.h];
          const pos = u * (hs.length - 1), k = Math.min(hs.length - 2, Math.floor(pos)), fr = pos - k;
          const amp = hs[k] + (hs[k + 1] - hs[k]) * fr;
          z += (rf.type === "valley" ? -1 : 1) * amp * Math.exp(-0.5 * (d / rf.w) * (d / rf.w));
          break;
        }
        case "noise": {
          let amp = 1, fq = 1 / f.scale, sum = 0, norm = 0;
          for (let o = 0; o < (f.oct ?? 3); o++) {
            sum += amp * vnoise(x * fq, y * fq, f.seed + o * 101);
            norm += amp; amp *= 0.5; fq *= 2.03;
          }
          z += (f.amp * sum) / norm;
          break;
        }
      }
    }
    return z;
  };
}

export function grad(h: (x: number, y: number) => number, x: number, y: number, e = 2): [number, number] {
  return [(h(x + e, y) - h(x - e, y)) / (2 * e), (h(x, y + e) - h(x, y - e)) / (2 * e)];
}

// ---------- grids and contours ----------

export function makeGrid(h: (x: number, y: number) => number, W: number, H: number, step: number): Grid {
  const nx = Math.round(W / step) + 1, ny = Math.round(H / step) + 1;
  const z = new Float64Array(nx * ny);
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      z[j * nx + i] = h((i * W) / (nx - 1), (j * H) / (ny - 1));
    }
  }
  let min = Infinity, max = -Infinity;
  for (let i = 0; i < z.length; i++) {
    if (z[i] < min) min = z[i];
    if (z[i] > max) max = z[i];
  }
  return { nx, ny, W, H, sx: W / (nx - 1), sy: H / (ny - 1), z, min, max };
}

type GridEdge = [0 | 1, number, number];

export function contourLevel(g: Grid, L: number): ContourLine[] {
  const { nx, ny, z, sx, sy } = g;
  const segs: [GridEdge, GridEdge][] = [];
  const P = (i: number, j: number) => z[j * nx + i];
  const edgePt = (e: GridEdge): [number, number] => {
    const [k, i, j] = e;
    if (k === 0) {
      const a = P(i, j), b = P(i + 1, j), t = (L - a) / (b - a);
      return [(i + t) * sx, j * sy];
    }
    const a = P(i, j), b = P(i, j + 1), t = (L - a) / (b - a);
    return [i * sx, (j + t) * sy];
  };
  const key = (e: GridEdge) => (e[0] === 0 ? (e[2] * nx + e[1]) * 2 : (e[2] * nx + e[1]) * 2 + 1);
  for (let j = 0; j < ny - 1; j++) {
    for (let i = 0; i < nx - 1; i++) {
      const a = P(i, j) >= L, b = P(i + 1, j) >= L, c = P(i + 1, j + 1) >= L, d = P(i, j + 1) >= L;
      const idx = (a ? 8 : 0) | (b ? 4 : 0) | (c ? 2 : 0) | (d ? 1 : 0);
      if (idx === 0 || idx === 15) continue;
      const T: GridEdge = [0, i, j], R: GridEdge = [1, i + 1, j], B: GridEdge = [0, i, j + 1], Lf: GridEdge = [1, i, j];
      const add = (e1: GridEdge, e2: GridEdge) => segs.push([e1, e2]);
      switch (idx) {
        case 1: case 14: add(Lf, B); break;
        case 2: case 13: add(B, R); break;
        case 3: case 12: add(Lf, R); break;
        case 4: case 11: add(T, R); break;
        case 6: case 9: add(T, B); break;
        case 7: case 8: add(Lf, T); break;
        case 5: case 10: {
          const centre = (P(i, j) + P(i + 1, j) + P(i + 1, j + 1) + P(i, j + 1)) / 4 >= L;
          if ((idx === 5) === centre) { add(Lf, T); add(B, R); } else { add(T, R); add(Lf, B); }
          break;
        }
      }
    }
  }
  const byEdge = new Map<number, number[]>();
  segs.forEach((s, si) => s.forEach((e) => {
    const k = key(e);
    const list = byEdge.get(k);
    if (list) list.push(si); else byEdge.set(k, [si]);
  }));
  const used = new Uint8Array(segs.length);
  const lines: ContourLine[] = [];
  for (let s0 = 0; s0 < segs.length; s0++) {
    if (used[s0]) continue;
    used[s0] = 1;
    const chain: GridEdge[] = [segs[s0][0], segs[s0][1]];
    for (const dir of [1, -1] as const) {
      for (;;) {
        const end = dir === 1 ? chain[chain.length - 1] : chain[0];
        const nb = (byEdge.get(key(end)) ?? []).find((si) => !used[si]);
        if (nb === undefined) break;
        used[nb] = 1;
        const [e1, e2] = segs[nb];
        const nxt = key(e1) === key(end) ? e2 : e1;
        if (dir === 1) chain.push(nxt); else chain.unshift(nxt);
      }
    }
    const closed = chain.length > 2 && key(chain[0]) === key(chain[chain.length - 1]);
    lines.push({ pts: chain.map(edgePt), closed });
  }
  return lines;
}

export function contours(g: Grid, interval: number): ContourSet[] {
  const lo = Math.ceil((g.min + 1e-6) / interval) * interval;
  const hi = Math.floor((g.max - 1e-6) / interval) * interval;
  const out: ContourSet[] = [];
  for (let L = lo; L <= hi; L += interval) {
    out.push({ level: L, lines: contourLevel(g, L) });
  }
  return out;
}

export function polyLength(pts: readonly [number, number][]): number {
  let s = 0;
  for (let i = 1; i < pts.length; i++) s += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
  return s;
}

export function pointInPoly(x: number, y: number, pts: readonly [number, number][]): boolean {
  let inside = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [xi, yi] = pts[i], [xj, yj] = pts[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

// ---------- routes, profiles, crossings ----------

export function sampleRoute(via: readonly [number, number][], ds = 5): SampledPoint[] {
  return resample(smoothPath(via, 24), ds);
}

export function sampleStraight(a: [number, number], b: [number, number], ds = 2): SampledPoint[] {
  return resample([a, b], ds);
}

export function sampleProfile(h: (x: number, y: number) => number, pts: readonly SampledPoint[]): ProfilePoint[] {
  return pts.map((p) => ({ ...p, z: h(p.x, p.y) }));
}

/** Contour crossings along a sampled profile, using D's symmetric touch/endpoint-safe rule. */
export function crossings(prof: readonly ProfilePoint[], interval: number): Crossing[] {
  let lo = Infinity, hi = -Infinity;
  for (const p of prof) { if (p.z < lo) lo = p.z; if (p.z > hi) hi = p.z; }
  const out: Crossing[] = [];
  for (let L = Math.ceil(lo / interval) * interval; L <= hi; L += interval) {
    let prevSide = 0, prevIdx = -1, onStart = -1;
    for (let i = 0; i < prof.length; i++) {
      const dz = prof[i].z - L;
      const s = dz > 0 ? 1 : dz < 0 ? -1 : 0;
      if (s === 0) { if (onStart < 0) onStart = i; continue; }
      if (prevSide !== 0 && s !== prevSide) {
        let at: { d: number; x: number; y: number };
        if (onStart >= 0) {
          const a = prof[onStart], b = prof[i - 1];
          at = { d: (a.d + b.d) / 2, x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
        } else {
          const a = prof[prevIdx], b = prof[i], t = (L - a.z) / (b.z - a.z);
          at = { d: a.d + (b.d - a.d) * t, x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
        }
        out.push({ level: L, dir: s as 1 | -1, ...at });
      }
      prevSide = s; prevIdx = i; onStart = -1;
    }
  }
  return out.sort((p, q) => p.d - q.d);
}

// ---------- water ----------

export function lakePolygons(h: (x: number, y: number) => number, g: Grid, lakes?: TerrainLake[]): ResolvedLake[] {
  return (lakes ?? []).map((lk) => {
    let level = lk.level;
    let at = lk.at;
    if (level == null) {
      let best = Infinity;
      for (let dy = -350; dy <= 350; dy += 10) {
        for (let dx = -350; dx <= 350; dx += 10) {
          if (dx * dx + dy * dy > 350 * 350) continue;
          const z = h(lk.at[0] + dx, lk.at[1] + dy);
          if (z < best) { best = z; at = [lk.at[0] + dx, lk.at[1] + dy]; }
        }
      }
      for (let d = lk.depth ?? 25; d >= 4; d -= 2) {
        const lines = contourLevel(g, best + d).filter((l) => l.closed && pointInPoly(at[0], at[1], l.pts));
        if (lines.length) {
          lines.sort((a, b) => polyLength(a.pts) - polyLength(b.pts));
          return { ...lk, at, level: best + d, poly: lines[0].pts };
        }
      }
      return { ...lk, at, level: best, poly: null };
    }
    const lines = contourLevel(g, level).filter((l) => l.closed && pointInPoly(at[0], at[1], l.pts));
    lines.sort((a, b) => polyLength(a.pts) - polyLength(b.pts));
    return { ...lk, at, level, poly: lines.length ? lines[0].pts : null };
  });
}

export function inLake(lakes: readonly ResolvedLake[], x: number, y: number, h: (x: number, y: number) => number): string | null {
  for (const lk of lakes) {
    if (lk.poly && h(x, y) <= lk.level + 0.01 && pointInPoly(x, y, lk.poly)) return lk.id;
  }
  return null;
}

export function flow(
  h: (x: number, y: number) => number,
  start: [number, number],
  lakes: readonly ResolvedLake[],
  W: number,
  H: number,
  opts: { step?: number; max?: number } = {},
): { pts: [number, number][]; end: string } {
  const step = opts.step ?? 6, max = opts.max ?? 6000;
  let [x, y] = start;
  const pts: [number, number][] = [[x, y]];
  for (let n = 0; n < max; n++) {
    const lk = inLake(lakes, x, y, h);
    if (lk) return { pts, end: `lake:${lk}` };
    const [gx, gy] = grad(h, x, y);
    const m = Math.hypot(gx, gy);
    if (m < 1e-4) return { pts, end: "pit" };
    x -= (gx / m) * step;
    y -= (gy / m) * step;
    if (x < 0 || y < 0 || x > W || y > H) return { pts, end: "edge" };
    pts.push([x, y]);
  }
  return { pts, end: "unfinished" };
}

// ---------- land builder with cache ----------

const landCache = new Map<string, Land>();

export function buildLand(spec: TerrainScene): Land {
  const size: [number, number] = spec.size ?? [4000, 3000];
  const key = JSON.stringify({
    size,
    interval: spec.interval ?? 50,
    features: normalizedFeatures(spec),
    lakes: spec.lakes ?? [],
  });
  const cached = landCache.get(key);
  if (cached) return cached;
  const [W, H] = size;
  const h = makeHeightFn(spec);
  const g = makeGrid(h, W, H, Math.max(W, H) / 220);
  const interval = spec.interval ?? 50;
  const lakes = lakePolygons(h, g, spec.lakes);
  const cs = contours(g, interval);
  const land: Land = { spec, W, H, h, g, interval, lakes, cs };
  if (landCache.size > 48) landCache.clear();
  landCache.set(key, land);
  return land;
}

// ---------- play helpers ----------

export const clamp = (x: number, a: number, b: number) => Math.max(a, Math.min(b, x));
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
export const ease = (t: number) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);

export function distAt(xs: readonly Crossing[], len: number, beat: number): number {
  const stops = [0, ...xs.map((c) => c.d), len];
  const k = clamp(Math.floor(beat), 0, stops.length - 2);
  const f = clamp(beat - k, 0, 1);
  return lerp(stops[k], stops[k + 1], ease(f));
}

export function pointAt(prof: readonly ProfilePoint[], d: number): ProfilePoint {
  let i = 1;
  while (i < prof.length - 1 && prof[i].d < d) i++;
  const a = prof[i - 1], c = prof[i];
  const t = clamp((d - a.d) / (c.d - a.d || 1), 0, 1);
  return { x: lerp(a.x, c.x, t), y: lerp(a.y, c.y, t), d: lerp(a.d, c.d, t), z: lerp(a.z, c.z, t) };
}

export function upTo(prof: readonly ProfilePoint[], d: number): [number, number][] {
  const out: [number, number][] = [];
  for (const p of prof) {
    if (p.d > d) break;
    out.push([p.x, p.y]);
  }
  const q = pointAt(prof, d);
  out.push([q.x, q.y]);
  return out;
}

export function summitOf(L: Land): { x: number; y: number; z: number } {
  let best = -Infinity;
  let at: [number, number] = [L.W / 2, L.H / 2];
  for (let j = 0; j < L.g.ny; j++) {
    for (let i = 0; i < L.g.nx; i++) {
      const z = L.g.z[j * L.g.nx + i];
      if (z > best) { best = z; at = [i * L.g.sx, j * L.g.sy]; }
    }
  }
  return { x: at[0], y: at[1], z: best };
}

export function lakeCentre(L: Land, id: string): { x: number; y: number; z: number } | null {
  const lk = L.lakes.find((l) => l.id === id);
  if (!lk?.poly?.length) return null;
  let x = 0, y = 0;
  for (const p of lk.poly) { x += p[0]; y += p[1]; }
  return { x: x / lk.poly.length, y: y / lk.poly.length, z: lk.level };
}

export function piecesNear(L: Land, level: number, at: [number, number], r: number): [number, number][][] {
  const out: [number, number][][] = [];
  for (const ln of contourLevel(L.g, level)) {
    let cur: [number, number][] = [];
    for (const p of ln.pts) {
      if (Math.hypot(p[0] - at[0], p[1] - at[1]) <= r) cur.push(p);
      else if (cur.length) { if (cur.length > 2) out.push(cur); cur = []; }
    }
    if (cur.length > 2) out.push(cur);
  }
  return out;
}

export function frontPoint(L: Land, level: number): [number, number] | null {
  let best: [number, number] | null = null;
  for (const ln of contourLevel(L.g, level)) {
    for (const p of ln.pts) if (!best || p[1] > best[1]) best = p;
  }
  return best;
}

/** Build a flipped landscape spec for 3D reconstruction diagnostic items (e.g. valley flipped to ridge). */
export function flipFeatureSpec(spec: TerrainScene, flipIndex: number, to: "ridge" | "valley"): TerrainScene {
  const feats: TerrainFeature[] = normalizedFeatures(spec).map((f, i) =>
    i === flipIndex && (f.type === "ridge" || f.type === "valley") ? { ...f, type: to } : f,
  );
  return { ...spec, features: feats, relief: undefined };
}
