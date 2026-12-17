// Canvas rendering helpers for topographic scenes: muted elevation tint raster (explain mode only) and
// painter's-algorithm oblique 3D relief renderer, ported from Agent D's prototype (js/views.js).

import { grad, inLake, pointInPoly, type Land, type ResolvedLake } from "./terrainMath";

const RELIEF_HEX = ["#2f4b47", "#3b5a4a", "#4e6a4c", "#677853", "#83875d", "#9f9568", "#b7a57b", "#cbb994", "#ddd0b5"];

function hexToRgb(s: string): [number, number, number] {
  return [parseInt(s.slice(1, 3), 16), parseInt(s.slice(3, 5), 16), parseInt(s.slice(5, 7), 16)];
}

const RELIEF_RGB = RELIEF_HEX.map(hexToRgb);
const PAPER_RGB: [number, number, number] = [25, 27, 30]; // --map-paper (#191b1e)

const LIGHT = (() => {
  const v = [-0.55, -0.6, 0.58];
  const m = Math.hypot(...v);
  return [v[0] / m, v[1] / m, v[2] / m] as const;
})();

export function tintAt(z: number): [number, number, number] {
  const t = Math.max(0, Math.min(1, z / 1000)) * (RELIEF_RGB.length - 1);
  const i = Math.min(RELIEF_RGB.length - 2, Math.floor(t));
  const f = t - i;
  const a = RELIEF_RGB[i], b = RELIEF_RGB[i + 1];
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}

export function shadeAt(L: Land, x: number, y: number, exag = 1.6): number {
  const [gx, gy] = grad(L.h, x, y, L.W / 400);
  const nx = -gx * exag, ny = -gy * exag, nz = 1;
  const m = Math.hypot(nx, ny, nz);
  return Math.max(0, (nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2]) / m);
}

const rasterCache = new WeakMap<Land, Map<string, string>>();

/** Muted elevation tint + non-brightening hillshade raster (explain mode ONLY; never called in situation mode). */
export function buildRasterDataUrl(L: Land, tint: boolean, shade: boolean): string {
  const key = `${tint ? 1 : 0}${shade ? 1 : 0}`;
  const perLand = rasterCache.get(L) ?? new Map<string, string>();
  const hit = perLand.get(key);
  if (hit) return hit;

  const w = 420;
  const hgt = Math.round((420 * L.H) / L.W);
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = hgt;
  const ctx = canvas.getContext("2d");
  if (!ctx) return "";
  const img = ctx.createImageData(w, hgt);
  for (let j = 0; j < hgt; j++) {
    for (let i = 0; i < w; i++) {
      const x = ((i + 0.5) * L.W) / w;
      const y = ((j + 0.5) * L.H) / hgt;
      const z = L.h(x, y);
      // Muted toward paper and hillshade <= 1.0 so light contour lines keep >= 3.1:1 thin / >= 4.2:1 index.
      let col: [number, number, number] = tint
        ? (() => {
            const t = tintAt(z);
            return [t[0] * 0.45 + PAPER_RGB[0] * 0.55, t[1] * 0.45 + PAPER_RGB[1] * 0.55, t[2] * 0.45 + PAPER_RGB[2] * 0.55];
          })()
        : [27, 29, 32];
      if (shade) {
        const s = shadeAt(L, x, y);
        const f = 0.55 + 0.45 * s;
        col = [col[0] * f, col[1] * f, col[2] * f];
      }
      if (inLake(L.lakes, x, y, L.h)) col = [33, 62, 86];
      const o = (j * w + i) * 4;
      img.data[o] = col[0];
      img.data[o + 1] = col[1];
      img.data[o + 2] = col[2];
      img.data[o + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  const url = canvas.toDataURL();
  perLand.set(key, url);
  rasterCache.set(L, perLand);
  return url;
}

// ---------- Oblique 3D Relief painter's algorithm ----------

export interface ReliefLevelStyle {
  level: number;
  color: string;
  width: number;
  halo?: string;
}

export interface ReliefOverlay {
  pts: [number, number][];
  color: string;
  width?: number;
  halo?: string;
  progress?: number;
}

export interface ReliefMark {
  x: number;
  y: number;
  z?: number;
  lift?: number;
  label?: string;
  dot?: boolean;
  stem?: boolean;
  color?: string;
  border?: string;
  bg?: string;
  dx?: number;
  dy?: number;
  r?: number;
  size?: number;
}

export interface ReliefDrawParams {
  az?: number;
  tilt?: number;
  exag?: number;
  water?: number | null;
  levels?: ReliefLevelStyle[];
  overlays?: ReliefOverlay[];
  marks?: ReliefMark[];
  lakes?: boolean;
  clay?: boolean;
  pad?: number;
}

interface ReliefMesh {
  nx: number;
  ny: number;
  xs: Float64Array;
  ys: Float64Array;
  zs: Float64Array;
  zmin: number;
  zmax: number;
  cols: [[number, number, number], number][];
  lakeOf: (ResolvedLake | null)[];
}

const meshCache = new WeakMap<Land, Map<string, ReliefMesh>>();

function getReliefMesh(L: Land, res: number, clay: boolean): ReliefMesh {
  const key = `${res}-${clay ? 1 : 0}`;
  const perLand = meshCache.get(L) ?? new Map<string, ReliefMesh>();
  const hit = perLand.get(key);
  if (hit) return hit;

  const nx = res;
  const ny = Math.round((res * L.H) / L.W);
  const xs = new Float64Array((nx + 1) * (ny + 1));
  const ys = new Float64Array(xs.length);
  const zs = new Float64Array(xs.length);
  for (let j = 0; j <= ny; j++) {
    for (let i = 0; i <= nx; i++) {
      const o = j * (nx + 1) + i;
      const x = (i * L.W) / nx;
      const y = (j * L.H) / ny;
      xs[o] = x;
      ys[o] = y;
      zs[o] = L.h(x, y);
    }
  }
  let zmin = Infinity, zmax = -Infinity;
  for (let i = 0; i < zs.length; i++) {
    if (zs[i] < zmin) zmin = zs[i];
    if (zs[i] > zmax) zmax = zs[i];
  }
  const cols: [[number, number, number], number][] = [];
  const lakeOf: (ResolvedLake | null)[] = new Array(nx * ny).fill(null);
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      const x = ((i + 0.5) * L.W) / nx;
      const y = ((j + 0.5) * L.H) / ny;
      const z = L.h(x, y);
      const s = shadeAt(L, x, y, 1.6);
      cols.push([clay ? [176, 168, 154] : tintAt(z), clay ? 0.42 + 0.78 * s : 0.5 + 0.66 * s]);
      for (const lk of L.lakes) {
        if (lk.poly && z < lk.level && pointInPoly(x, y, lk.poly)) lakeOf[j * nx + i] = lk;
      }
    }
  }
  const mesh: ReliefMesh = { nx, ny, xs, ys, zs, zmin, zmax, cols, lakeOf };
  perLand.set(key, mesh);
  meshCache.set(L, perLand);
  return mesh;
}

function roundRect(c: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  c.beginPath();
  c.moveTo(x + r, y);
  c.arcTo(x + w, y, x + w, y + h, r);
  c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r);
  c.arcTo(x, y, x + w, y, r);
  c.closePath();
}

export function drawReliefCanvas(
  canvas: HTMLCanvasElement,
  L: Land,
  cssW: number,
  cssH: number,
  params: ReliefDrawParams,
  res = 88,
): void {
  if (cssW < 4 || cssH < 4) return;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const pxW = Math.max(1, Math.round(cssW * dpr));
  const pxH = Math.max(1, Math.round(cssH * dpr));
  if (canvas.width !== pxW || canvas.height !== pxH) {
    canvas.width = pxW;
    canvas.height = pxH;
  }
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const az = params.az ?? 0;
  const tilt = params.tilt ?? 54;
  const exag = params.exag ?? 1.6;
  const water = params.water ?? null;
  const levels = params.levels ?? [];
  const overlays = params.overlays ?? [];
  const marks = params.marks ?? [];
  const showLakes = params.lakes ?? true;
  const clay = params.clay ?? false;
  const pad = params.pad ?? 16;

  const mesh = getReliefMesh(L, res, clay);
  const { nx, ny, xs, ys, zs, zmin, zmax, cols, lakeOf } = mesh;

  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, cssW, cssH);

  const a = (az * Math.PI) / 180, ca = Math.cos(a), sa = Math.sin(a);
  const t = (tilt * Math.PI) / 180, ct = Math.cos(t), stt = Math.sin(t);
  const cx = L.W / 2, cy = L.H / 2, zref = (zmin + zmax) / 2;
  const base = zmin - (zmax - zmin) * 0.12 - 40;

  const proj = (x: number, y: number, z: number): [number, number, number] => {
    const dx = x - cx, dy = y - cy;
    const xr = dx * ca - dy * sa, yr = dx * sa + dy * ca;
    return [xr, yr * ct - (z - zref) * exag * stt, yr];
  };

  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const [x, y] of [[0, 0], [L.W, 0], [0, L.H], [L.W, L.H]]) {
    for (const z of [zmax, base]) {
      const q = proj(x, y, z);
      if (q[0] < x0) x0 = q[0];
      if (q[0] > x1) x1 = q[0];
      if (q[1] < y0) y0 = q[1];
      if (q[1] > y1) y1 = q[1];
    }
  }
  const k = Math.min((cssW - 2 * pad) / (x1 - x0 || 1), (cssH - 2 * pad) / (y1 - y0 || 1));
  const ox = cssW / 2 - ((x0 + x1) / 2) * k;
  const oy = cssH / 2 - ((y0 + y1) / 2) * k;
  const S = (x: number, y: number, z: number): [number, number] => {
    const q = proj(x, y, z);
    return [ox + q[0] * k, oy + q[1] * k];
  };

  const zAt = (o: number, cell: ResolvedLake | null) => {
    let z = zs[o];
    if (water != null && z < water) z = water;
    if (showLakes && cell && cell.level > z) z = cell.level;
    return z;
  };

  const order: [number, number, number][] = [];
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      const x = ((i + 0.5) * L.W) / nx - cx;
      const y = ((j + 0.5) * L.H) / ny - cy;
      order.push([x * sa + y * ca, i, j]);
    }
  }
  order.sort((p1, p2) => p1[0] - p2[0]);

  const buckets = new Map<number, [number, number][]>();
  overlays.forEach((ov, oi) => {
    const pts = ov.pts;
    const nUse = Math.max(1, Math.floor((pts.length - 1) * (ov.progress ?? 1)));
    for (let s = 0; s < nUse; s++) {
      const mx = (pts[s][0] + pts[s + 1][0]) / 2;
      const my = (pts[s][1] + pts[s + 1][1]) / 2;
      const ci = Math.min(nx - 1, Math.max(0, Math.floor((mx / L.W) * nx)));
      const cj = Math.min(ny - 1, Math.max(0, Math.floor((my / L.H) * ny)));
      const key = cj * nx + ci;
      const list = buckets.get(key);
      if (list) list.push([oi, s]); else buckets.set(key, [[oi, s]]);
    }
  });

  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  for (const [, i, j] of order) {
    const c = j * nx + i;
    const lake = showLakes ? lakeOf[c] : null;
    const o00 = j * (nx + 1) + i, o10 = o00 + 1, o01 = o00 + nx + 1, o11 = o01 + 1;
    const z00 = zAt(o00, lake), z10 = zAt(o10, lake), z01 = zAt(o01, lake), z11 = zAt(o11, lake);
    const p00 = S(xs[o00], ys[o00], z00);
    const p10 = S(xs[o10], ys[o10], z10);
    const p11 = S(xs[o11], ys[o11], z11);
    const p01 = S(xs[o01], ys[o01], z01);
    const zc = (zs[o00] + zs[o10] + zs[o01] + zs[o11]) / 4;
    const flooded = (water != null && zc < water) || Boolean(lake);
    let fill: string;
    if (flooded) {
      fill = "rgb(38,74,102)";
    } else {
      const [tc, sh] = cols[c];
      fill = `rgb(${(tc[0] * sh) | 0},${(tc[1] * sh) | 0},${(tc[2] * sh) | 0})`;
    }
    ctx.beginPath();
    ctx.moveTo(p00[0], p00[1]);
    ctx.lineTo(p10[0], p10[1]);
    ctx.lineTo(p11[0], p11[1]);
    ctx.lineTo(p01[0], p01[1]);
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.strokeStyle = fill;
    ctx.lineWidth = 0.7;
    ctx.stroke();

    if (!flooded || levels.some((lv) => lv.halo)) {
      for (const lv of levels) {
        if (flooded && !lv.halo) continue;
        const L0 = lv.level;
        const a0 = zs[o00] >= L0, a1 = zs[o10] >= L0, a2 = zs[o11] >= L0, a3 = zs[o01] >= L0;
        const id = (a0 ? 8 : 0) | (a1 ? 4 : 0) | (a2 ? 2 : 0) | (a3 ? 1 : 0);
        if (id === 0 || id === 15) continue;
        const E = (oa: number, ob: number) => {
          const tt = (L0 - zs[oa]) / (zs[ob] - zs[oa]);
          return S(xs[oa] + (xs[ob] - xs[oa]) * tt, ys[oa] + (ys[ob] - ys[oa]) * tt, L0);
        };
        const Tt = () => E(o00, o10), R = () => E(o10, o11), B = () => E(o01, o11), Lf = () => E(o00, o01);
        const segTable: Record<number, (() => [number, number])[][][] | [() => [number, number], () => [number, number]][]> = {
          1: [[Lf, B]], 14: [[Lf, B]], 2: [[B, R]], 13: [[B, R]], 3: [[Lf, R]], 12: [[Lf, R]],
          4: [[Tt, R]], 11: [[Tt, R]], 6: [[Tt, B]], 9: [[Tt, B]], 7: [[Lf, Tt]], 8: [[Lf, Tt]],
          5: [[Lf, Tt], [B, R]], 10: [[Tt, R], [Lf, B]],
        };
        const segs = segTable[id] as [() => [number, number], () => [number, number]][];
        const pts = segs.map(([f1, f2]) => [f1(), f2()] as const);
        if (lv.halo) {
          ctx.strokeStyle = lv.halo;
          ctx.lineWidth = lv.width + 2.6;
          ctx.lineCap = "butt";
          ctx.beginPath();
          for (const [q1, q2] of pts) { ctx.moveTo(q1[0], q1[1]); ctx.lineTo(q2[0], q2[1]); }
          ctx.stroke();
          ctx.lineCap = "round";
        }
        ctx.strokeStyle = lv.color;
        ctx.lineWidth = lv.width;
        ctx.beginPath();
        for (const [q1, q2] of pts) { ctx.moveTo(q1[0], q1[1]); ctx.lineTo(q2[0], q2[1]); }
        ctx.stroke();
      }
    }

    const bk = buckets.get(c);
    if (bk) {
      for (const [oi, s] of bk) {
        const ov = overlays[oi];
        const pa = ov.pts[s], pb = ov.pts[s + 1];
        const q1 = S(pa[0], pa[1], L.h(pa[0], pa[1]) + 4);
        const q2 = S(pb[0], pb[1], L.h(pb[0], pb[1]) + 4);
        ctx.strokeStyle = ov.halo ?? "rgba(10,10,12,.55)";
        ctx.lineWidth = (ov.width ?? 2.6) + 2.2;
        ctx.beginPath(); ctx.moveTo(q1[0], q1[1]); ctx.lineTo(q2[0], q2[1]); ctx.stroke();
        ctx.strokeStyle = ov.color;
        ctx.lineWidth = ov.width ?? 2.6;
        ctx.beginPath(); ctx.moveTo(q1[0], q1[1]); ctx.lineTo(q2[0], q2[1]); ctx.stroke();
      }
    }
  }

  // Block skirts on near sides
  const edges: [[number, number], [number, number]][] = [
    [[0, L.H], [L.W, L.H]],
    [[L.W, 0], [L.W, L.H]],
    [[0, 0], [0, L.H]],
    [[0, 0], [L.W, 0]],
  ];
  for (const [A, B] of edges) {
    const mx = (A[0] + B[0]) / 2 - cx, my = (A[1] + B[1]) / 2 - cy;
    const nrm = Math.abs(A[1] - B[1]) < 1 ? [0, Math.sign(my)] : [Math.sign(mx), 0];
    const facing = nrm[0] * sa + nrm[1] * ca;
    if (facing <= 0.05) continue;
    const steps = 48;
    ctx.beginPath();
    for (let s = 0; s <= steps; s++) {
      const x = A[0] + ((B[0] - A[0]) * s) / steps;
      const y = A[1] + ((B[1] - A[1]) * s) / steps;
      let z = L.h(Math.min(L.W - 1e-6, x), Math.min(L.H - 1e-6, y));
      if (water != null && z < water) z = water;
      const q = S(x, y, z);
      if (s === 0) ctx.moveTo(q[0], q[1]); else ctx.lineTo(q[0], q[1]);
    }
    const qb = S(B[0], B[1], base), qa = S(A[0], A[1], base);
    ctx.lineTo(qb[0], qb[1]);
    ctx.lineTo(qa[0], qa[1]);
    ctx.closePath();
    const gradFill = ctx.createLinearGradient(0, qa[1] - 80, 0, qa[1]);
    gradFill.addColorStop(0, facing > 0.7 ? "#4a3f33" : "#3a3229");
    gradFill.addColorStop(1, "#211d19");
    ctx.fillStyle = gradFill;
    ctx.fill();
    ctx.strokeStyle = "rgba(0,0,0,.35)";
    ctx.lineWidth = 1;
    ctx.stroke();
  }

  // Markers and floating pills
  for (const m of marks) {
    const z = (m.z ?? L.h(m.x, m.y)) + (m.lift ?? 0);
    const q = S(m.x, m.y, z);
    if (m.stem) {
      const q0 = S(m.x, m.y, L.h(m.x, m.y));
      ctx.strokeStyle = "rgba(243,239,230,.7)";
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(q0[0], q0[1]); ctx.lineTo(q[0], q[1]); ctx.stroke();
    }
    if (m.dot !== false) {
      ctx.fillStyle = m.color ?? "#f3efe6";
      ctx.strokeStyle = "#111214";
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(q[0], q[1], m.r ?? 4.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    }
    if (m.label) {
      ctx.font = `600 ${m.size ?? 13}px Figtree, system-ui, sans-serif`;
      const w = ctx.measureText(m.label).width + 14;
      const hh = 22;
      const bx = Math.max(4, Math.min(cssW - w - 4, q[0] + (m.dx ?? 10)));
      const by = Math.max(4, Math.min(cssH - hh - 4, q[1] + (m.dy ?? -26)));
      ctx.fillStyle = m.bg ?? "rgba(17,18,20,.88)";
      roundRect(ctx, bx, by, w, hh, 11);
      ctx.fill();
      ctx.strokeStyle = m.border ?? "rgba(243,239,230,.32)";
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillStyle = m.color ?? "#f3efe6";
      ctx.textBaseline = "middle";
      ctx.fillText(m.label, bx + 7, by + hh / 2 + 0.5);
    }
  }
}

export function reliefLevels(L: Land, highlightedLevel: number | null): ReliefLevelStyle[] {
  return L.cs.map((c) => ({
    level: c.level,
    color: c.level === highlightedLevel
      ? "#ffffff"
      : c.level % 100 === 0
        ? "rgba(20,16,10,.62)"
        : "rgba(20,16,10,.34)",
    width: c.level === highlightedLevel ? 2.6 : c.level % 100 === 0 ? 1.1 : 0.8,
    halo: c.level === highlightedLevel ? "rgba(12,12,14,.78)" : undefined,
  }));
}
