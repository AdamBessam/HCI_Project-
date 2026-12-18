// Topographic map scenes ("terrain" kind, rendering contract Draft 3).
//
// Ported from Agent D's prototype (js/views.js, js/plays.js) into React + the shared beat-driven timeline.
//
// situation mode (checks and practice stems): contour lines ONLY — no relief tint, no hillshade, no streams,
// no derived profiles on map stems, no animation controls.
// explain mode (lessons and revealed hints): 3D relief, animated transitions, profiles, flow, route evaluation.

import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { useHighlight } from "../highlight";
import Magnifier from "../Magnifier";
import { PlayerControls, useMotion, useTimeline } from "../motion";
import { wrap } from "../PixelScene";
import type { FocusTarget, Play, SceneMode, TerrainPoint, TerrainScene as TerrainSceneData } from "../types";
import { buildRasterDataUrl, drawReliefCanvas, reliefLevels, type ReliefDrawParams } from "./terrainCanvas";
import {
  buildLand,
  clamp,
  contourLevel,
  crossings,
  distAt,
  ease,
  flipFeatureSpec,
  flow,
  frontPoint,
  lakeCentre,
  lerp,
  piecesNear,
  pointAt,
  pointInPoly,
  polyLength,
  resample,
  sampleProfile,
  sampleRoute,
  sampleStraight,
  smoothPath,
  summitOf,
  upTo,
  type Crossing,
  type Land,
  type ProfilePoint,
} from "./terrainMath";

interface Props {
  scene: TerrainSceneData;
  mode: SceneMode;
  play?: Play;
  options?: Record<string, unknown>;
  focus?: FocusTarget[];
  autoPlay?: boolean;
  startAtEnd?: boolean;
  onPlayedThrough?: () => void;
  onReplay?: () => void;
  onSkip?: () => void;
  size?: "small" | "medium" | "large";
}

function pathD(pts: readonly [number, number][], close = false): string {
  if (!pts.length) return "";
  return "M" + pts.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("L") + (close ? "Z" : "");
}

function centroid(pts: readonly [number, number][]): [number, number] {
  let x = 0, y = 0;
  for (const p of pts) { x += p[0]; y += p[1]; }
  return [x / (pts.length || 1), y / (pts.length || 1)];
}

function resolvePointRef(ref: [number, number] | string, points?: TerrainPoint[]): [number, number] {
  if (Array.isArray(ref)) return ref;
  const pt = points?.find((p) => p.id === ref);
  return pt ? [pt.x, pt.y] : [0, 0];
}

export function terrainTargets(scene: TerrainSceneData): { id: string; label: string }[] {
  const out: { id: string; label: string }[] = [];
  const seen = new Set<string>();
  const add = (id: string, label: string) => {
    if (!seen.has(id)) { seen.add(id); out.push({ id, label }); }
  };
  for (const p of scene.marks?.points ?? []) add(`pt:${p.id}`, p.label ?? `point ${p.id}`);
  for (const s of scene.marks?.segments ?? []) add(`seg:${s.id}`, `stretch ${s.id}`);
  for (const r of scene.marks?.routes ?? []) add(`route:${r.id}`, `route ${r.id}`);
  for (const lk of scene.lakes ?? []) add(`lake:${lk.id}`, lk.name ?? `Lake ${lk.id}`);
  const interval = scene.interval ?? 50;
  for (let lv = 0; lv <= 1500; lv += interval) add(`line:${lv}`, `${lv} m contour`);
  const feats = scene.features ?? scene.relief?.features ?? [];
  for (const f of feats) {
    if ("id" in f && f.id) add(`feature:${f.id}`, f.id);
    if (f.type === "valley" || f.type === "ridge") add(`feature:${f.type}`, f.type);
  }
  if (scene.lessonMarks || scene.view === "relief" || scene.view === "section" || scene.view === "split") {
    add("pt:summit", "summit");
    add("feature:east", "east face");
    add("feature:west", "west side");
    if (scene.lessonMarks?.valley || scene.marks?.valley) add("feature:valley", "valley");
    if (scene.lessonMarks?.ridge || scene.marks?.ridge) add("feature:ridge", "ridge");
    if (scene.lessonMarks?.section || scene.marks?.section) add("path:section", "cross-section line");
    if (scene.lessonMarks?.walk) add("route:walk", "walking path");
  }
  return out;
}

export function describeTerrain(scene: TerrainSceneData, mode: SceneMode): string {
  if (scene.alt) return scene.alt;
  if (scene.view === "profile") return "Elevation profile showing height against distance.";
  if (scene.view === "method-climb" || scene.method === "method-climb") return "General method diagram for counting uphill contour crossings.";
  if (scene.view === "method-flow" || scene.method === "method-flow") return "General method diagram for water flowing downhill through a valley.";
  const [W, H] = scene.size ?? [4000, 3000];
  const iv = scene.interval ?? 50;
  const parts = [`Topographic map (${W} m by ${H} m, contour interval ${iv} m)`];
  const routes = scene.marks?.routes?.map((r) => r.id) ?? [];
  const lakes = scene.lakes?.map((l) => l.name ?? `Lake ${l.id}`) ?? [];
  if (routes.length) parts.push(`routes ${routes.join(", ")}`);
  if (lakes.length) parts.push(`lakes ${lakes.join(", ")}`);
  if (mode === "explain" && scene.view && scene.view !== "map") parts.push(`${scene.view} view`);
  return parts.join("; ") + ".";
}

// --- Contour Map SVG ---------------------------------------------------------------------------------

interface MapFxItem {
  kind: "path" | "dot" | "note";
  pts?: [number, number][];
  x?: number;
  y?: number;
  r?: number;
  text?: string;
  className: string;
  style?: CSSProperties;
  dataSpan?: "gentle" | "steep";
  dataCoords?: string;
}

interface ContourMapProps {
  land: Land;
  scene: TerrainSceneData;
  tint?: boolean;
  shade?: boolean;
  legend?: boolean;
  labels?: boolean;
  focus?: FocusTarget[];
  fx?: MapFxItem[];
  extraRoutes?: { id: string; via: [number, number][]; style?: number; labelAt?: number }[];
  opacity?: number;
  alt?: string;
  magnify?: boolean;
}

function ContourMap({
  land: L,
  scene,
  tint = false,
  shade = false,
  legend = true,
  labels = true,
  focus,
  fx = [],
  extraRoutes,
  opacity,
  alt,
  magnify = true,
}: ContourMapProps) {
  const svgRef = useRef<SVGSVGElement>(null);
  const { highlight, onTarget } = useHighlight();
  const [box, setBox] = useState({ width: 420, height: 280 });

  useLayoutEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const measure = () => {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) {
        setBox((old) => (Math.abs(old.width - r.width) > 1 || Math.abs(old.height - r.height) > 1
          ? { width: r.width, height: r.height } : old));
      }
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const k = Math.min(box.width / L.W, box.height / L.H) || 0.1;
  const u = 1 / k;

  const rasterUrl = useMemo(() => (tint || shade ? buildRasterDataUrl(L, tint, shade) : null), [L, tint, shade]);

  const marks = scene.marks ?? {};
  const routes = extraRoutes ?? marks.routes ?? [];
  const points = marks.points ?? [];
  const segments = marks.segments ?? [];

  const smoothRoutes = useMemo(
    () => routes.map((r) => ({ ...r, pts: smoothPath(r.via, 24) })),
    [routes],
  );

  // Contour labels with two-pass collision avoidance (matches D2 views.js: upright, every 100 m,
  // preferring straight sections away from routes, then falling back on shorter/curved loops so
  // compact summit and height-limit contours keep their labels).
  const contourLabels = useMemo(() => {
    if (!labels) return [];
    const boxes: [number, number, number, number][] = [];
    for (const p of points) boxes.push([p.x * k - 22, p.y * k - 22, p.x * k + 22, p.y * k + 22]);
    for (const lk of L.lakes) {
      if (lk.poly) {
        const c = centroid(lk.poly);
        boxes.push([c[0] * k - 30, c[1] * k - 15, c[0] * k + 30, c[1] * k + 15]);
      }
    }
    for (const s of segments) {
      const a = resolvePointRef(s.from, points);
      const b = resolvePointRef(s.to, points);
      for (let t = 0; t <= 1; t += 0.25) {
        const x = a[0] + (b[0] - a[0]) * t, y = a[1] + (b[1] - a[1]) * t;
        boxes.push([x * k - 14, y * k - 14, x * k + 14, y * k + 14]);
      }
    }
    const routeBoxes: [number, number, number, number][] = [];
    for (const r of smoothRoutes) {
      for (let i = 0; i < r.pts.length; i += 6) {
        routeBoxes.push([r.pts[i][0] * k - 10, r.pts[i][1] * k - 10, r.pts[i][0] * k + 10, r.pts[i][1] * k + 10]);
      }
    }
    const hits = (bx: [number, number, number, number], arr: [number, number, number, number][]) =>
      arr.some((bb) => bb[0] < bx[2] && bb[2] > bx[0] && bb[1] < bx[3] && bb[3] > bx[1]);

    const placed: { level: number; x: number; y: number; deg: number }[] = [];
    const every = L.interval * 2;
    for (const c of L.cs) {
      if (c.level % every !== 0) continue;
      for (const ln of c.lines) {
        if (L.lakes.some((lk) => lk.poly && c.level <= lk.level && pointInPoly(ln.pts[0][0], ln.pts[0][1], lk.poly))) {
          continue;
        }
        const len = polyLength(ln.pts) * k;
        if (len < 34) continue;
        const res = resample(ln.pts, 4 * u);
        const n = Math.max(1, Math.floor(len / 420));
        let count = 0;
        const tryPlace = (strict: boolean) => {
          const minChord = strict ? 0.86 : 0.65;
          const fracsBase = strict ? [0.5, 0.35, 0.65, 0.2, 0.8] : [0.5, 0.25, 0.75, 0.12, 0.88, 0.38, 0.62];
          for (let q = 0; q < n; q++) {
            const fracs = fracsBase.map((f) => (q + f) / n);
            for (const f of fracs) {
              const i = Math.round(f * (res.length - 1));
              const lw = (String(c.level).length * 7.6 + 8) * u;
              const half = Math.max(1, Math.ceil(lw / 2 / (4 * u)));
              if (i - half < 0 || i + half >= res.length) continue;
              const a = res[i - half], b = res[i + half], m = res[i];
              const chord = Math.hypot(b.x - a.x, b.y - a.y);
              if (chord < minChord * (b.d - a.d)) continue;
              const sx = m.x * k, sy = m.y * k;
              const bx: [number, number, number, number] = [sx - 15, sy - 15, sx + 15, sy + 15];
              if (hits(bx, boxes) || (strict && hits(bx, routeBoxes))) continue;
              if (sx < 18 || sy < 18 || sx > L.W * k - 18 || sy > L.H * k - 18) continue;
              let ang = Math.atan2(b.y - a.y, b.x - a.x);
              if (ang > Math.PI / 2 || ang < -Math.PI / 2) ang += Math.PI;
              placed.push({ level: c.level, x: m.x, y: m.y, deg: (ang * 180) / Math.PI });
              boxes.push(bx);
              count++;
              break;
            }
          }
        };
        if (len >= 70) tryPlace(true);
        if (!count) tryPlace(false);
      }
    }
    return placed;
  }, [L, labels, points, segments, smoothRoutes, k, u]);

  // Expand focus + linked highlight targets (including D's helpers area:above:N, ring:ID, around:ID)
  const focusList = useMemo(() => {
    const ids = (focus ?? []).map(String);
    if (highlight) ids.push(highlight);
    return ids;
  }, [focus, highlight]);

  const focusedSet = useMemo(() => {
    const s = new Set<string>();
    for (const id of focusList) {
      if (id.startsWith("around:")) {
        const ptId = id.slice(7);
        const pt = points.find((p) => p.id === ptId);
        if (pt) {
          const z = L.h(pt.x, pt.y);
          const lo = Math.floor(z / L.interval) * L.interval;
          s.add(`line:${lo}`);
          s.add(`line:${lo + L.interval}`);
        }
      } else {
        s.add(id);
      }
    }
    return s;
  }, [focusList, points, L]);

  // Scale bar length (~90 px)
  const scaleTarget = 90 / k;
  const scaleChoices = [100, 200, 250, 500, 1000, 2000];
  const scaleLen = scaleChoices.reduce((a, b) => (Math.abs(b - scaleTarget) < Math.abs(a - scaleTarget) ? b : a));
  const scalePx = scaleLen * k;
  const scaleText = scaleLen >= 1000 ? `${scaleLen / 1000} km` : `${scaleLen} m`;

  const renderBadge = (x: number, y: number, text: string, cls: string, target?: string) => {
    const w = (text.length > 1 ? 8 + text.length * 7.4 : 19) * u;
    const isFocused = target ? focusedSet.has(target) : false;
    return (
      <g
        className={`tm-badge ${cls}${isFocused ? " focus" : ""}`}
        transform={`translate(${x},${y})`}
        onMouseEnter={target && onTarget ? () => onTarget(target) : undefined}
        onMouseLeave={target && onTarget ? () => onTarget(null) : undefined}
      >
        <rect x={-w / 2} y={-9.5 * u} width={w} height={19 * u} rx={9.5 * u} />
        <text x={0} y={0.5 * u} dominantBaseline="middle" textAnchor="middle">{text}</text>
      </g>
    );
  };

  return (
    <div className="tm-wrap" style={opacity !== undefined ? { opacity } : undefined}>
      <Magnifier
        zoom={3}
        pixelated={false}
        allowPin
        showAffordance={magnify}
        enabled={magnify}
        contentKey={`${scene.alt ?? ""}:${L.W}x${L.H}:${L.cs.length}:${fx.length}:${focusList.join(",")}`}
        label={alt ?? "contour map"}
      >
      <svg
        ref={svgRef}
        className="tm-svg"
        viewBox={`0 0 ${L.W} ${L.H}`}
        preserveAspectRatio="xMidYMid meet"
        role="img"
        aria-label={alt ?? "Contour map"}
        style={{ "--u": u.toFixed(4) } as CSSProperties}
      >
        <rect x={0} y={0} width={L.W} height={L.H} className="tm-paper" />
        {rasterUrl && <image href={rasterUrl} x={0} y={0} width={L.W} height={L.H} preserveAspectRatio="none" />}

        <g className="tm-lakes">
          {L.lakes.map((lk) => lk.poly && (
            <path
              key={lk.id}
              d={pathD(lk.poly, true)}
              className={`tm-lake${focusedSet.has(`lake:${lk.id}`) ? " focus" : ""}`}
              onMouseEnter={onTarget ? () => onTarget(`lake:${lk.id}`) : undefined}
              onMouseLeave={onTarget ? () => onTarget(null) : undefined}
            />
          ))}
        </g>

        <g className={`tm-contours${tint ? " on-tint" : ""}`}>
          {L.cs.map((c) => {
            const idx = c.level % (L.interval * 2) === 0;
            const d = c.lines
              .filter((ln) => !L.lakes.some((lk) => lk.poly && c.level <= lk.level && pointInPoly(ln.pts[0][0], ln.pts[0][1], lk.poly)))
              .map((ln) => pathD(ln.pts, ln.closed))
              .join("");
            if (!d) return null;
            const isFocus = focusedSet.has(`line:${c.level}`);
            return (
              <path
                key={c.level}
                d={d}
                className={`tm-c${idx ? " idx" : ""}${isFocus ? " focus" : ""}`}
                onMouseEnter={onTarget ? () => onTarget(`line:${c.level}`) : undefined}
                onMouseLeave={onTarget ? () => onTarget(null) : undefined}
              />
            );
          })}
        </g>

        {/* Dynamic play overlays */}
        <g className="tm-fx">
          {fx.map((item, i) => {
            if (item.kind === "path" && item.pts) {
              return (
                <path
                  key={i}
                  d={pathD(item.pts)}
                  className={item.className}
                  style={item.style}
                  data-section-span={item.dataSpan}
                  data-section-coords={item.dataCoords}
                />
              );
            }
            if (item.kind === "dot" && item.x != null && item.y != null) {
              return <circle key={i} cx={item.x} cy={item.y} r={(item.r ?? 5) * u} className={item.className} />;
            }
            if (item.kind === "note" && item.x != null && item.y != null && item.text) {
              const padW = (item.text.length * 7.2 + 16) * u;
              const padH = 22 * u;
              return (
                <g key={i} className="fx-notebox" data-mag-exclude="true" data-section-span={item.dataSpan}>
                  <rect x={item.x - padW / 2} y={item.y - padH / 2} width={padW} height={padH} rx={6 * u} className="fx-notebg" />
                  <text x={item.x} y={item.y} className={item.className} dominantBaseline="middle" textAnchor="middle">{item.text}</text>
                </g>
              );
            }
            return null;
          })}
        </g>

        {/* Routes, segments, lake labels, points */}
        <g className="tm-marks">
          {smoothRoutes.map((r, ri) => {
            const st = r.style ?? ((ri % 3) + 1);
            const target = `route:${r.id}`;
            const at = r.pts[Math.round((r.pts.length - 1) * (r.labelAt ?? 0.5))];
            return (
              <g key={r.id}>
                <path d={pathD(r.pts)} className="tm-route-halo" />
                <path
                  d={pathD(r.pts)}
                  className={`tm-route s${st}${focusedSet.has(target) ? " focus" : ""}`}
                  onMouseEnter={onTarget ? () => onTarget(target) : undefined}
                  onMouseLeave={onTarget ? () => onTarget(null) : undefined}
                />
                {(r.labelAt ?? 0.5) >= 0 && r.id && at && renderBadge(at[0], at[1], r.id, `route s${st}`, target)}
              </g>
            );
          })}

          {segments.map((s) => {
            const a = resolvePointRef(s.from, points);
            const b = resolvePointRef(s.to, points);
            const dx = b[0] - a[0], dy = b[1] - a[1], m = Math.hypot(dx, dy) || 1;
            const nx = -dy / m, ny = dx / m;
            const side = s.side ?? 1;
            const target = `seg:${s.id}`;
            return (
              <g key={s.id}>
                <line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} className="tm-seg-halo" />
                <line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} className={`tm-seg${focusedSet.has(target) ? " focus" : ""}`} />
                {[a, b].map((pt, pi) => (
                  <line key={pi} x1={pt[0] + nx * 6 * u} y1={pt[1] + ny * 6 * u} x2={pt[0] - nx * 6 * u} y2={pt[1] - ny * 6 * u} className="tm-seg tick" />
                ))}
                {renderBadge((a[0] + b[0]) / 2 + nx * 17 * u * side, (a[1] + b[1]) / 2 + ny * 17 * u * side, s.id, "seg", target)}
              </g>
            );
          })}

          {L.lakes.map((lk) => lk.label !== false && lk.poly && (() => {
            const c = centroid(lk.poly);
            return (
              <text key={`lk-${lk.id}`} x={c[0]} y={c[1]} className="tm-lakelabel">
                {lk.name ?? `Lake ${lk.id}`}
              </text>
            );
          })())}

          {points.map((p) => {
            const target = `pt:${p.id}`;
            if (p.kind === "spot" || p.spot) {
              return (
                <g key={p.id}>
                  <path d={`M${p.x},${p.y - 5 * u}L${p.x + 4.5 * u},${p.y + 3.5 * u}L${p.x - 4.5 * u},${p.y + 3.5 * u}Z`} className="tm-spot" />
                  <text x={p.x + 8 * u} y={p.y + 4 * u} className="tm-spotlabel">{p.label ?? `${Math.round(L.h(p.x, p.y))} m`}</text>
                </g>
              );
            }
            const dir = p.dir ?? [1, -1];
            return (
              <g key={p.id}>
                {p.kind === "drop" ? (
                  <path
                    d={`M${p.x},${p.y - 9 * u}C${p.x + 6 * u},${p.y - 2 * u} ${p.x + 5 * u},${p.y + 5 * u} ${p.x},${p.y + 5 * u}C${p.x - 5 * u},${p.y + 5 * u} ${p.x - 6 * u},${p.y - 2 * u} ${p.x},${p.y - 9 * u}Z`}
                    className={`tm-drop${focusedSet.has(target) ? " focus" : ""}`}
                  />
                ) : (
                  <circle cx={p.x} cy={p.y} r={4.6 * u} className={`tm-pt ${p.kind ?? ""}${focusedSet.has(target) ? " focus" : ""}`} />
                )}
                {renderBadge(p.x + dir[0] * 15 * u, p.y + dir[1] * 15 * u, p.label ?? p.id, `pt ${p.kind ?? ""}`, target)}
              </g>
            );
          })}
        </g>

        <g className="tm-labels">
          {contourLabels.map((lb, i) => (
            <text
              key={i}
              x={lb.x}
              y={lb.y}
              transform={`rotate(${lb.deg.toFixed(1)} ${lb.x} ${lb.y})`}
              className="tm-clabel"
              dominantBaseline="middle"
              textAnchor="middle"
            >
              {lb.level}
            </text>
          ))}
        </g>

        {/* Top-layer focus overlays (L1 hints and linked highlights) */}
        <g className="tm-top">
          {focusList.map((id, idx) => {
            if (id.startsWith("area:above:")) {
              const lv = Number(id.split(":")[2]);
              const lines = contourLevel(L.g, lv);
              return (
                <g key={`ab-${idx}`}>
                  {lines.map((ln, j) => <path key={j} d={pathD(ln.pts, ln.closed)} className="fx-area-line" />)}
                </g>
              );
            }
            if (id.startsWith("ring:")) {
              const parts = id.split(":");
              if (parts.length === 2) {
                const pt = points.find((p) => p.id === parts[1]);
                if (!pt) return null;
                return <circle key={`rg-${idx}`} cx={pt.x} cy={pt.y} r={220} className="fx-ring" />;
              }
              const [, rx, ry, rr] = parts.map(Number);
              return <circle key={`rg-${idx}`} cx={rx} cy={ry} r={rr || 220} className="fx-ring" />;
            }
            if (id.startsWith("line:")) {
              const lv = Number(id.slice(5));
              const c = L.cs.find((entry) => entry.level === lv);
              if (!c) return null;
              return (
                <g key={`ln-${idx}`}>
                  {c.lines.map((ln, j) => <path key={j} d={pathD(ln.pts, ln.closed)} className="fx-line" />)}
                </g>
              );
            }
            return null;
          })}
          {Array.from(focusedSet)
            .filter((id) => id.startsWith("line:") && !focusList.includes(id))
            .map((id) => {
              const lv = Number(id.slice(5));
              const c = L.cs.find((entry) => entry.level === lv);
              if (!c) return null;
              return (
                <g key={`ar-${lv}`}>
                  {c.lines.map((ln, j) => <path key={j} d={pathD(ln.pts, ln.closed)} className="fx-line" />)}
                </g>
              );
            })}
        </g>

        <rect x={0} y={0} width={L.W} height={L.H} className="tm-frame" />
      </svg>
      </Magnifier>

      {legend && (
        <div className="tm-footer" aria-hidden="true">
          <div className="tm-legend">
            <span className="tm-scale">
              <i style={{ width: `${Math.max(24, Math.round(scalePx))}px` }} />
              <b>{scaleText}</b>
            </span>
            <span>Contour interval {L.interval} m</span>
          </div>
          <div className="tm-north">
            <svg viewBox="0 0 20 28"><path d="M10 2 L16 24 L10 19 L4 24Z" /></svg>
            <span>N</span>
          </div>
        </div>
      )}
    </div>
  );
}

// --- Oblique 3D Relief Canvas React wrapper ----------------------------------------------------------

function ReliefView({ land, params, res = 84, opacity, className = "", alt = "3D terrain relief", magnify = false }: {
  land: Land;
  params: ReliefDrawParams;
  res?: number;
  opacity?: number;
  className?: string;
  alt?: string;
  magnify?: boolean;
}) {
  const hostRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [dims, setDims] = useState({ w: 360, h: 240 });

  useLayoutEffect(() => {
    const el = hostRef.current;
    if (!el) return;
    const measure = () => {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) {
        setDims((old) => (Math.abs(old.w - r.width) > 1 || Math.abs(old.h - r.height) > 1
          ? { w: r.width, h: r.height } : old));
      }
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const cv = canvasRef.current;
    if (!cv) return;
    drawReliefCanvas(cv, land, dims.w, dims.h, params, res);
  }, [land, dims.w, dims.h, params, res]);

  return (
    <div ref={hostRef} className={`tm-relief ${className}`} style={opacity !== undefined ? { opacity } : undefined}>
      <Magnifier zoom={3} pixelated={false} allowPin showAffordance={magnify} enabled={magnify} className="mag-fill" label={alt}>
        <canvas ref={canvasRef} style={{ width: "100%", height: "100%", display: "block" }} role="img" aria-label={alt} />
      </Magnifier>
    </div>
  );
}

// --- Elevation Profile SVG ---------------------------------------------------------------------------

interface CompareProfileSeries {
  id: string;
  data: ProfilePoint[];
  crossings?: Crossing[];
  cls: string;
}

function ProfileView({
  data,
  progress = 1,
  interval = 50,
  ymin,
  ymax,
  xmax,
  limit,
  limitLabel,
  crossings: xs,
  marks,
  cls = "",
  small = false,
  xNorm = false,
  startLabel,
  endLabel,
  dot = false,
  compareSeries,
}: {
  data: ProfilePoint[];
  progress?: number;
  interval?: number;
  ymin?: number;
  ymax?: number;
  xmax?: number;
  limit?: number;
  limitLabel?: string;
  crossings?: Crossing[];
  marks?: { d: number; dEnd?: number; label?: string; cls?: string; anchor?: "start" | "middle" | "end"; span?: "gentle" | "steep" }[];
  cls?: string;
  small?: boolean;
  xNorm?: boolean;
  startLabel?: string;
  endLabel?: string;
  dot?: boolean;
  compareSeries?: CompareProfileSeries[];
}) {
  const hasCompare = Boolean(compareSeries && compareSeries.length > 0);
  if (!data.length && !hasCompare) return null;
  const W = small ? 240 : 520;
  const H = small ? 124 : 165;
  const ml = small ? 48 : 54, mr = 10, mt = 12, mb = small ? 22 : 26;
  const allPoints = hasCompare ? compareSeries!.flatMap((s) => s.data) : data;
  const zs = allPoints.map((p) => p.z);
  const lo = ymin ?? Math.floor((Math.min(...zs) - 10) / 100) * 100;
  const hi = ymax ?? Math.ceil((Math.max(...zs) + 10) / 100) * 100;
  const maxSeriesLen = hasCompare
    ? Math.max(...compareSeries!.map((s) => s.data[s.data.length - 1]?.d || 0), 1)
    : data[data.length - 1]?.d || 1;
  const len = xmax && xmax > 0 ? xmax : maxSeriesLen;
  const X = (d: number) => ml + ((W - ml - mr) * d) / len;
  const Y = (z: number) => mt + ((H - mt - mb) * (hi - z)) / (hi - lo || 1);

  const labStep = ((H - mt - mb) * 100) / (hi - lo || 1) < 16 ? 200 : 100;
  const gridLevels: number[] = [];
  for (let z = Math.ceil(lo / interval) * interval; z <= hi; z += interval) gridLevels.push(z);
  const topLabelLevel = [...gridLevels].reverse().find((z) => z % labStep === 0);

  const n = data.length ? Math.max(2, Math.round(data.length * clamp(progress, 0, 1))) : 0;
  const pts = data.length ? data.slice(0, n) : [];
  const lineD = pts.length ? "M" + pts.map((p) => `${X(p.d).toFixed(1)},${Y(p.z).toFixed(1)}`).join("L") : "";
  const areaD = pts.length
    ? `M${X(pts[0].d).toFixed(1)},${Y(lo).toFixed(1)}` + pts.map((p) => `L${X(p.d).toFixed(1)},${Y(p.z).toFixed(1)}`).join("") + `L${X(pts[pts.length - 1].d).toFixed(1)},${Y(lo).toFixed(1)}Z`
    : "";
  const tip = pts[pts.length - 1];

  const comparePaths = hasCompare
    ? compareSeries!.map((s) => {
        const sLine = "M" + s.data.map((p) => `${X(p.d).toFixed(1)},${Y(p.z).toFixed(1)}`).join("L");
        const sArea =
          `M${X(s.data[0].d).toFixed(1)},${Y(lo).toFixed(1)}` +
          s.data.map((p) => `L${X(p.d).toFixed(1)},${Y(p.z).toFixed(1)}`).join("") +
          `L${X(s.data[s.data.length - 1].d).toFixed(1)},${Y(lo).toFixed(1)}Z`;
        return { ...s, lineD: sLine, areaD: sArea };
      })
    : [];

  const km = len / 1000;
  const stepKm = km > 3 ? 1 : 0.5;
  const kmTicks: number[] = [];
  if (!xNorm) {
    for (let d = 0; d <= len + 1; d += stepKm * 1000) kmTicks.push(d);
  }

  const contentSig = hasCompare
    ? `${W}x${H}:cmp:${comparePaths.map((s) => s.id).join(",")}`
    : `${W}x${H}:${n}:${lineD}`;

  return (
    <div className={`tm-profile${small ? " small" : ""}${hasCompare ? " compare" : ""}`}>
      <Magnifier
        zoom={3}
        pixelated={false}
        lensSize={small ? 172 : 196}
        allowPin={!small}
        showAffordance={!small}
        contentKey={contentSig}
        label={hasCompare ? "route elevation comparison" : "elevation profile"}
      >
      <svg className="pf" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={hasCompare ? `Elevation profile comparing routes ${compareSeries!.map((s) => s.id).join(" and ")}` : `Elevation profile from ${startLabel ?? "start"} to ${endLabel ?? "end"}`}>
        {gridLevels.map((z) => (
          <g key={z}>
            <line x1={ml} x2={W - mr} y1={Y(z)} y2={Y(z)} className={z % (interval * 2) === 0 ? "pf-grid idx" : "pf-grid"} />
            {z % labStep === 0 && (
              <text x={z === topLabelLevel ? ml - 4 : ml - 6} y={Y(z)} className="pf-ylab" textAnchor="end" dominantBaseline="middle">
                {z === topLabelLevel ? `${z} m` : z}
              </text>
            )}
          </g>
        ))}

        {xNorm ? (
          <>
            {[0.25, 0.5, 0.75].map((f) => (
              <line key={f} x1={X(f * len)} x2={X(f * len)} y1={H - mb} y2={H - mb + 4} className="pf-tick" />
            ))}
            <text x={X(0)} y={H - 5} className="pf-xlab" textAnchor="start">{startLabel ?? "S"}</text>
          </>
        ) : (
          kmTicks.map((d) => {
            if (endLabel && d > 0 && X(len) - X(d) < 36) return null;
            return (
              <text key={d} x={X(d)} y={H - 5} className="pf-xlab" textAnchor={d === 0 ? "start" : "middle"}>
                {d === 0 ? (startLabel ?? "0") : `${String(d / 1000).replace(/\.0$/, "")} km`}
              </text>
            );
          })
        )}
        {endLabel && <text x={W - mr} y={H - 5} className="pf-xlab end" textAnchor="end">{endLabel}</text>}

        {hasCompare ? (
          <>
            {comparePaths.map((s) => (
              <g key={s.id} className="pf-compare-series" data-route={s.id}>
                <path d={s.areaD} className={`pf-area ${s.cls} compare`} />
                <path d={s.lineD} className={`pf-line ${s.cls}`} />
              </g>
            ))}
            {comparePaths.map((s) =>
              s.crossings?.filter((c) => c.dir > 0).map((c, i) => (
                <circle key={`${s.id}-up-${i}`} cx={X(c.d)} cy={Y(c.level)} r={3.6} className={`pf-x up ${s.cls}`} />
              )),
            )}
          </>
        ) : (
          <>
            <path d={areaD} className={`pf-area ${cls}`} />
            <path d={lineD} className={`pf-line ${cls}`} />

            {tip && xs?.filter((c) => c.d <= tip.d + 1e-6).map((c, i) => (
              <circle key={i} cx={X(c.d)} cy={Y(c.level)} r={3} className={`pf-x ${c.dir > 0 ? "up" : "down"}`} />
            ))}
          </>
        )}

        {marks?.map((m, i) => {
          const x0 = X(m.d);
          const x1 = m.dEnd != null ? X(m.dEnd) : null;
          const anchor = m.anchor ?? (x1 != null ? "middle" : "start");
          const labelX = x1 != null ? (x0 + x1) / 2 : x0 + 4;
          return (
            <g key={i}>
              {x1 != null && (
                <rect
                  x={Math.min(x0, x1)}
                  y={mt}
                  width={Math.abs(x1 - x0)}
                  height={H - mb - mt}
                  className={`pf-band ${m.cls ?? ""}`}
                />
              )}
              <line x1={x0} x2={x0} y1={mt} y2={H - mb} className={`pf-mark ${m.cls ?? ""}`} />
              {x1 != null && <line x1={x1} x2={x1} y1={mt} y2={H - mb} className={`pf-mark ${m.cls ?? ""}`} />}
              {m.label && (
                <text
                  x={labelX}
                  y={mt + 11}
                  textAnchor={anchor}
                  className="pf-marklab"
                  data-mag-exclude="true"
                  data-section-span={m.span}
                >
                  {m.label}
                </text>
              )}
            </g>
          );
        })}

        {limit != null && (
          <g>
            <line x1={ml} x2={W - mr} y1={Y(limit)} y2={Y(limit)} className="pf-limit" />
            <text x={W - mr - 4} y={Y(limit) - 5} className="pf-limitlab" textAnchor="end">{limitLabel ?? `${limit} m`}</text>
          </g>
        )}

        {!hasCompare && tip && (progress < 1 || dot) && <circle cx={X(tip.d)} cy={Y(tip.z)} r={4.5} className="pf-dot" />}
      </svg>
      </Magnifier>
    </div>
  );
}

// --- Static profile helper (for visual answer options) ----------------------------------------------

function buildProfileOptionData(L: Land | null, scene: TerrainSceneData): ProfilePoint[] {
  const spec = scene.profile;
  if (spec?.samples?.length) {
    return spec.samples.map(([t, z]) => ({ x: t, y: 0, d: t * 1000, z }));
  }
  if (!L) return [];
  const via = spec?.via ?? scene.marks?.routes?.[0]?.via ?? [[0, L.H / 2], [L.W, L.H / 2]];
  const base = sampleProfile(L.h, sampleRoute(via, 8));
  if (!spec || spec.mode === "true" || spec.mode === "path") return base;
  if (spec.mode === "reverse") {
    const len = base[base.length - 1]?.d ?? 0;
    return [...base].reverse().map((p) => ({ ...p, d: len - p.d }));
  }
  if (spec.mode === "raise" && spec.bump) {
    const { at, dz, w } = spec.bump;
    const len = base[base.length - 1]?.d || 1;
    return base.map((p) => {
      const u = p.d / len;
      const delta = dz * Math.exp(-0.5 * Math.pow((u - at) / w, 2));
      return { ...p, z: p.z + delta };
    });
  }
  return base;
}

// --- L2 Generic Method Diagrams (no exercise numbers) -----------------------------------------------

function MethodClimbPlay({ autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const timeline = useTimeline({ end: 4, speed: 0.75, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const b = timeline.t;
  const levels = [100, 150, 200, 250];
  const xs = [60, 120, 180, 240];
  const tags: [number, number, string, number, number, boolean][] = [
    [60, 92, "+50", 0, -12, true],
    [120, 82, "+50", 0, -12, true],
    [178, 70, "+50", 0, -12, true],
    [178, 96, "+0", -4, 18, false],
  ];

  return (
    <figure className={`scene terrain explain method ${size}`} aria-label="General method: count +50 m for each uphill crossing, +0 for downhill.">
      <svg viewBox="0 0 320 132" className="tm-method-svg" aria-hidden="true">
        {xs.map((x, i) => (
          <g key={x}>
            <path d={`M${x},12 C${x - 10},50 ${x + 10},80 ${x},118`} className="md-line" />
            <text x={x + 4} y={24} className="md-lab">{levels[i]}</text>
          </g>
        ))}
        <path d="M20,96 C80,90 150,70 205,64 C225,62 225,88 165,96" className="md-path" />
        {tags.map(([x, y, label, dx, dy, up], i) => b >= i + 0.5 && (
          <g key={i}>
            <circle cx={x} cy={y} r={4.5} className={up ? "md-up" : "md-down"} />
            <text x={x + dx} y={y + dy} className={`md-tag${up ? " up" : ""}`} textAnchor="middle">{label}</text>
          </g>
        ))}
      </svg>
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Next crossing" />
    </figure>
  );
}

function MethodFlowPlay({ autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const timeline = useTimeline({ end: 3, speed: 0.7, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const b = timeline.t;
  const lines: [number, number, number][] = [[300, 46, 14], [250, 86, 54], [200, 126, 94]];

  return (
    <figure className={`scene terrain explain method ${size}`} aria-label="General method: water crosses contours at right angles toward lower numbers and follows valley floors.">
      <svg viewBox="0 0 320 152" className="tm-method-svg" aria-hidden="true">
        {lines.map(([z, y, tip]) => (
          <g key={z}>
            <path d={`M30,${y} Q120,${y - 6} 160,${tip} Q200,${y - 6} 290,${y}`} className="md-line" />
            <text x={30} y={y - 7} className="md-lab">{z}</text>
          </g>
        ))}
        <text x={176} y={16} className="md-tag">V points uphill</text>
        {b >= 0.4 && <circle cx={80} cy={26} r={4.5} className="md-drop" />}
        {b >= 1.2 && <path d="M80,28 C86,50 120,70 158,80" className="md-flow" />}
        {b >= 2.2 && (
          <g>
            <path d="M158,80 L160,146" className="md-flow" />
            <text x={168} y={138} className="md-tag">valley floor</text>
          </g>
        )}
      </svg>
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Step" />
    </figure>
  );
}

// --- Animated Terrain Plays --------------------------------------------------------------------------

function AnimatedTerrain(props: Props) {
  const { scene, play, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" } = props;
  const { reduced } = useMotion();
  const { highlight } = useHighlight();
  const L = useMemo(() => buildLand(scene), [scene]);
  const M = scene.lessonMarks;
  const summit = useMemo(() => summitOf(L), [L]);
  const hlOn = (t: string) => highlight === t;

  // Derived data per play (computed once per landscape)
  const riseLevels = useMemo(() => {
    const firstLake = L.lakes[0];
    const startZ = firstLake ? firstLake.level : L.g.min;
    return L.cs.map((c) => c.level).filter((lv) => lv > startZ + 10);
  }, [L]);

  const secData = useMemo(() => {
    const seg = M?.section ?? scene.marks?.section ?? [[L.W * 0.08, L.H * 0.45], [L.W * 0.92, L.H * 0.45]];
    const prof = sampleProfile(L.h, sampleStraight(seg[0], seg[1], 12));
    const len = prof[prof.length - 1]?.d || 1;
    let peakIdx = 0;
    for (let i = 1; i < prof.length; i++) {
      if (prof[i].z > prof[peakIdx].z) peakIdx = i;
    }
    const peakD = prof[peakIdx]?.d ?? len * 0.5;

    // Identify the steepest 400 m window along the cross-section (eastern face: 7 crossings).
    let bestSteep = [0, 400] as [number, number], maxRange = -1;
    for (let i = 0; i < prof.length; i++) {
      const targetD = prof[i].d + 400;
      if (targetD > len) break;
      let loZ = prof[i].z;
      let hiZ = prof[i].z;
      for (let k = i + 1; k < prof.length && prof[k].d <= targetD; k++) {
        if (prof[k].z < loZ) loZ = prof[k].z;
        if (prof[k].z > hiZ) hiZ = prof[k].z;
      }
      const q = pointAt(prof, targetD);
      if (q.z < loZ) loZ = q.z;
      if (q.z > hiZ) hiZ = q.z;
      const rangeZ = hiZ - loZ;
      if (rangeZ > maxRange) { maxRange = rangeZ; bestSteep = [prof[i].d, targetD]; }
    }

    // Verified western 400 m gentle-slope section (x=1005..1405 at y=1250: strictly ascending 675.5 -> 762.2 m,
    // crossing +700 m and +750 m in order, well west of the summit) when the cross-section covers it;
    // otherwise fall back to the gentlest strictly ascending western 400 m span with >= 2 contour crossings.
    let bestGentle: [number, number] | null = null;
    const isHorizontal = Math.abs(seg[0][1] - seg[1][1]) < 1e-3;
    if (isHorizontal && seg[0][0] <= 1005 && seg[1][0] >= 1405) {
      const d0 = 1005 - seg[0][0];
      const d1 = 1405 - seg[0][0];
      if (d1 <= peakD - 150) {
        bestGentle = [d0, d1];
      }
    }
    if (!bestGentle) {
      let minRange = Infinity;
      for (let i = 0; i < prof.length; i++) {
        const targetD = prof[i].d + 400;
        if (prof[i].d <= 200 || targetD > peakD - 150) continue;
        const q = pointAt(prof, targetD);
        const slice = [prof[i], ...prof.filter((pt) => pt.d > prof[i].d && pt.d < targetD), q];
        let monoUp = true;
        for (let k = 1; k < slice.length; k++) {
          if (slice[k].z < slice[k - 1].z) { monoUp = false; break; }
        }
        if (!monoUp) continue;
        const xs = crossings(slice, L.interval);
        const rangeZ = q.z - prof[i].z;
        if (xs.length >= 2 && rangeZ < minRange) {
          minRange = rangeZ;
          bestGentle = [prof[i].d, targetD];
        }
      }
      if (!bestGentle) bestGentle = [Math.min(200, len * 0.1), Math.min(600, len * 0.35)];
    }
    return { seg, prof, len, steep: bestSteep, gentle: bestGentle };
  }, [L, M]);

  const walkData = useMemo(() => {
    const via = M?.walk ?? scene.marks?.routes?.[0]?.via ?? [[L.W * 0.8, L.H * 0.8], [L.W * 0.3, L.H * 0.7]];
    const rawProf = sampleProfile(L.h, sampleRoute(via, 8));
    // Clamp points inside a lake polygon to the water surface so a walk starting at a lake never counts submerged contours.
    const prof = rawProf.map((pt) => {
      let z = pt.z;
      for (const lk of L.lakes) {
        if (lk.poly && z < lk.level && pointInPoly(pt.x, pt.y, lk.poly)) {
          z = lk.level;
        }
      }
      return z === pt.z ? pt : { ...pt, z };
    });
    const xs = crossings(prof, L.interval);
    return { via, prof, xs, len: prof[prof.length - 1]?.d || 1 };
  }, [L, M, scene.marks?.routes]);

  const dropData = useMemo(() => {
    const markedDrop = scene.marks?.points?.find((p) => p.kind === "drop");
    const start: [number, number] = scene.start ?? M?.drop ?? (markedDrop ? [markedDrop.x, markedDrop.y] : [L.W * 0.65, L.H * 0.45]);
    const fl = flow(L.h, start, L.lakes, L.W, L.H);
    const prof = sampleProfile(L.h, resample(fl.pts, 8));
    const xs = crossings(prof, L.interval);
    return { start, prof, xs, end: fl.end, len: prof[prof.length - 1]?.d || 1 };
  }, [L, M, scene.start, scene.marks?.points]);

  const routesData = useMemo(() => {
    const list = (scene.marks?.routes ?? []).map((r) => {
      const prof = sampleProfile(L.h, sampleRoute(r.via, 8));
      const xs = crossings(prof, L.interval);
      return { ...r, prof, xs, len: prof[prof.length - 1]?.d || 1 };
    });
    let zmin = Infinity, zmax = -Infinity, maxLen = 1;
    for (const r of list) {
      if (r.len > maxLen) maxLen = r.len;
      for (const p of r.prof) { if (p.z < zmin) zmin = p.z; if (p.z > zmax) zmax = p.z; }
    }
    const ymin = Number.isFinite(zmin) ? Math.floor((zmin - 20) / 100) * 100 : 100;
    const ymax = Number.isFinite(zmax) ? Math.ceil((zmax + 20) / 100) * 100 : 700;
    return { list, ymin, ymax, maxLen };
  }, [L, scene.marks?.routes]);

  const beats = play === "rise" ? Math.max(2, riseLevels.length + 1)
    : play === "trace" ? Math.max(2, walkData.xs.length + 1)
      : play === "flow" || play === "flowsolve" ? Math.max(2, dropData.xs.length + 1)
        : play === "routes" ? Math.max(1, routesData.list.length)
          : play === "sync" ? 2
            : 3;

  const speed = play === "rise" ? 1.0 : play === "trace" || play === "flow" || play === "flowsolve" ? 1.25 : 0.72;
  const timeline = useTimeline({ end: beats, speed, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const b = timeline.t;

  const stepLabel = play === "rise" ? "Next contour level"
    : play === "trace" || play === "flow" || play === "flowsolve" ? "Next contour"
      : play === "routes" ? "Next route"
        : "Step";

  let content: ReactNode = null;

  if (play === "turn") {
    const lk = L.lakes[0] ? lakeCentre(L, L.lakes[0].id) : null;
    const az = lerp(-38, -10, ease(clamp(b / 3, 0, 1)));
    const mk = (on: boolean, mark: NonNullable<ReliefDrawParams["marks"]>[number], target: string) =>
      on ? [{ ...mark, border: hlOn(target) ? "#ffffff" : undefined, bg: hlOn(target) ? "rgba(255,255,255,.18)" : undefined }] : [];
    const params: ReliefDrawParams = {
      az, tilt: 54, water: null, levels: [], overlays: [],
      marks: [
        ...(lk ? mk(true, { x: lk.x, y: lk.y, z: lk.z, label: "Lake", dot: false, dx: -18, dy: -11 }, `lake:${L.lakes[0].id}`) : []),
        ...mk(b >= 0.6 || hlOn("pt:summit"), { x: summit.x, y: summit.y, label: `Summit ${Math.round(summit.z / 10) * 10} m`, stem: true, lift: 120 }, "pt:summit"),
        ...(M?.east ? mk(b >= 1.6 || hlOn("feature:east"), { x: M.east[0], y: M.east[1], label: "Steep east face", dot: false, dx: 6, dy: -10 }, "feature:east") : []),
        ...(M?.westLabel ? mk(b >= 2.6 || hlOn("feature:west"), { x: M.westLabel[0], y: M.westLabel[1], label: "Gentle west side", dot: false, dx: -70, dy: -11 }, "feature:west") : []),
      ],
    };
    content = <div className="tm-stage single"><ReliefView land={L} params={params} alt="Oblique 3D view of the landscape." /></div>;
  } else if (play === "rise") {
    const n = riseLevels.length;
    const lk = L.lakes[0];
    let water: number | null = null;
    let passed: number[] = [];
    if (b > 0 && b <= n) {
      water = b < 1 ? lerp(lk?.level ?? L.g.min, riseLevels[0], ease(b)) : riseLevels[0] + (b - 1) * L.interval;
      passed = riseLevels.filter((x) => x <= (water as number) + 1e-6);
    } else if (b > n) {
      passed = riseLevels;
    }
    const cur = passed[passed.length - 1];
    const on = (x: number) => (b <= n && x === cur) || hlOn(`line:${x}`);
    const levels = passed.map((x) => ({
      level: x,
      color: on(x) ? "#ffffff" : x % (L.interval * 2) === 0 ? "rgba(20,16,10,.7)" : "rgba(20,16,10,.38)",
      width: on(x) ? 2.6 : x % (L.interval * 2) === 0 ? 1.2 : 0.8,
      halo: on(x) ? "rgba(12,12,14,.78)" : undefined,
    }));
    const front = cur != null ? frontPoint(L, cur) : null;
    const endMarks = [200, 500, 800]
      .filter((lv) => riseLevels.includes(lv))
      .map((lv) => {
        const pt = frontPoint(L, lv);
        return pt ? { x: pt[0], y: pt[1], z: lv, label: `${lv} m`, dot: false, dx: 12, dy: -6 } : null;
      })
      .filter((m): m is NonNullable<typeof m> => m !== null);
    const marks = front && b <= n
      ? [{ x: front[0], y: front[1], z: cur, label: `Horizontal plane: ${cur} m`, dot: false, dx: 12, dy: -6 }]
      : b > n
        ? endMarks
        : [];
    content = <div className="tm-stage single"><ReliefView land={L} params={{ az: -14, tilt: 50, water, levels, marks }} alt="Rising water forming contour shorelines." /></div>;
  } else if (play === "flatten") {
    const t = ease(clamp(b / 2, 0, 1));
    const hi = 500;
    const fade = clamp(b - 2, 0, 1);
    const params: ReliefDrawParams = {
      az: lerp(-14, 0, t),
      tilt: lerp(50, 0, t),
      water: null,
      levels: reliefLevels(L, b >= 2.4 || hlOn(`line:${hi}`) ? hi : null),
    };
    const insetOpacity = clamp((b - 2.3) / 0.7, 0, 1);
    content = (
      <div className="tm-stage stack-fade">
        <div className="tm-layer" style={{ opacity: 1 - fade }}>
          <ReliefView land={L} params={params} alt="Landscape tilting down to plan view." />
        </div>
        <div className="tm-layer" style={{ opacity: fade }}>
          <ContourMap land={L} scene={scene} tint shade magnify={false} focus={fade > 0.3 || hlOn(`line:${hi}`) ? [`line:${hi}`] : []} />
        </div>
        {insetOpacity > 0.02 && (
          <div className="tm-inset" style={{ opacity: insetOpacity }}>
            <ReliefView land={L} res={48} params={{ az: -14, tilt: 50, levels: reliefLevels(L, hi), pad: 8 }} alt="3D inset" />
          </div>
        )}
      </div>
    );
  } else if (play === "section") {
    const p = ease(clamp(b / 2, 0, 1));
    const d = p * secData.len;
    const q = pointAt(secData.prof, d);
    const fx: MapFxItem[] = [{ kind: "path", pts: secData.seg, className: "fx-section" }];
    if (p > 0) fx.push({ kind: "path", pts: upTo(secData.prof, d), className: "fx-trace" });
    fx.push({ kind: "dot", x: q.x, y: q.y, className: "fx-dot", r: 5 });
    const profMarks: { d: number; dEnd?: number; label?: string; cls?: string; anchor?: "start" | "middle" | "end"; span?: "gentle" | "steep" }[] = [];
    const ann = b >= 2.3 || hlOn("feature:east") || hlOn("feature:west");
    if (ann) {
      const countWindowLines = (win: readonly [number, number]) => {
        const s0 = pointAt(secData.prof, win[0]);
        const s1 = pointAt(secData.prof, win[1]);
        const slice = [s0, ...secData.prof.filter((pt) => pt.d > win[0] && pt.d < win[1]), s1];
        return crossings(slice, L.interval).length;
      };
      const steepN = countWindowLines(secData.steep);
      const gentleN = countWindowLines(secData.gentle);
      for (const [key, span, win, label] of [
        ["feature:west", "gentle", secData.gentle, `400 m gentle (${gentleN} lines)`],
        ["feature:east", "steep", secData.steep, `400 m steep (${steepN} lines)`],
      ] as const) {
        if (highlight && highlight.startsWith("feature:") && !hlOn(key)) continue;
        const s0 = pointAt(secData.prof, win[0]), s1 = pointAt(secData.prof, win[1]);
        fx.push({
          kind: "path",
          pts: [[s0.x, s0.y], [s1.x, s1.y]],
          className: "fx-trace",
          style: { stroke: "#ffd166", strokeWidth: 5 },
          dataSpan: span,
          dataCoords: `${s0.x.toFixed(1)},${s0.y.toFixed(1)}:${s1.x.toFixed(1)},${s1.y.toFixed(1)}`,
        });
        fx.push({
          kind: "note",
          x: (s0.x + s1.x) / 2,
          y: Math.min(s0.y, s1.y) - 260,
          text: label,
          className: "fx-note",
          dataSpan: span,
        });
        profMarks.push({ d: win[0], dEnd: win[1], label, cls: "steep", anchor: "middle", span });
      }
    }
    content = (
      <div className="tm-stage map-profile">
        <ContourMap land={L} scene={scene} tint shade fx={fx} />
        <ProfileView data={secData.prof} progress={Math.max(0.01, p)} interval={L.interval} marks={profMarks} dot startLabel="West" endLabel="East" />
      </div>
    );
  } else if (play === "trace") {
    const d = distAt(walkData.xs, walkData.len, b);
    const q = pointAt(walkData.prof, d);
    const fx: MapFxItem[] = [];
    if (d > 0) fx.push({ kind: "path", pts: upTo(walkData.prof, d), className: "fx-trace" });
    for (const c of walkData.xs) {
      if (c.d <= d + 0.01) fx.push({ kind: "dot", x: c.x, y: c.y, r: 4.2, className: `fx-x ${c.dir > 0 ? "up" : "down"}` });
    }
    fx.push({ kind: "dot", x: q.x, y: q.y, r: 5, className: "fx-dot" });
    const last = walkData.xs.filter((c) => c.d <= d + 0.01).pop();
    if (last) fx.push({ kind: "note", x: q.x - 60, y: q.y + 150, text: `${last.dir > 0 ? "above" : "below"} ${last.level} m`, className: "fx-note" });
    const walkRoute = scene.marks?.routes?.length ? undefined : [{ id: "walk", via: walkData.via, style: 2, labelAt: -1 }];
    content = (
      <div className="tm-stage map-profile">
        <ContourMap land={L} scene={scene} tint shade fx={fx} extraRoutes={walkRoute} />
        <ProfileView data={walkData.prof} progress={Math.max(0.01, d / walkData.len)} interval={L.interval} crossings={walkData.xs} dot startLabel="Lake" endLabel="End" />
      </div>
    );
  } else if (play === "sync") {
    const showV = hlOn("feature:valley") || (!String(highlight ?? "").startsWith("feature:") && b > 0.05);
    const showR = hlOn("feature:ridge") || (!String(highlight ?? "").startsWith("feature:") && b > 1.05);
    const vt = hlOn("feature:valley") ? 1 : clamp(b, 0, 1);
    const rt = hlOn("feature:ridge") ? 1 : clamp(b - 1, 0, 1);
    const vPath = M?.valley ?? scene.marks?.valley ?? [[L.W * 0.65, L.H * 0.5], [L.W * 0.85, L.H * 0.85]];
    const rPath = M?.ridge ?? scene.marks?.ridge ?? [[L.W * 0.5, L.H * 0.45], [L.W * 0.2, L.H * 0.85]];
    const vMid = vPath[Math.floor(vPath.length / 2)];
    const rMid = rPath[Math.floor(rPath.length / 2)];
    const fx: MapFxItem[] = [];
    const overlays: NonNullable<ReliefDrawParams["overlays"]> = [];
    const marks: NonNullable<ReliefDrawParams["marks"]> = [];
    if (showV) {
      for (const lv of L.cs.map((c) => c.level).filter((x) => x >= 250 && x <= 550)) {
        for (const pc of piecesNear(L, lv, vMid, 420)) {
          fx.push({ kind: "path", pts: pc, className: "fx-v valley", style: { opacity: vt } });
        }
      }
      const sm = smoothPath(vPath, 12);
      fx.push({ kind: "path", pts: sm, className: "fx-arrow", style: { stroke: "#8ec5ff", strokeDasharray: "6 6", opacity: vt } });
      fx.push({ kind: "note", x: Math.min(L.W - 760, vMid[0] + 60), y: vMid[1] - 420, text: "Valley: V points uphill ↑", className: "fx-note" });
      overlays.push({ pts: sm, color: "#8ec5ff", width: 3.4, progress: vt });
      marks.push({ x: vMid[0], y: vMid[1], label: "valley", dot: false, color: "#8ec5ff", dx: 8, dy: -12 });
    }
    if (showR) {
      for (const lv of L.cs.map((c) => c.level).filter((x) => x >= 250 && x <= 550)) {
        for (const pc of piecesNear(L, lv, rMid, 420)) {
          fx.push({ kind: "path", pts: pc, className: "fx-v ridge", style: { opacity: rt } });
        }
      }
      const sm = smoothPath(rPath, 12);
      fx.push({ kind: "path", pts: sm, className: "fx-arrow", style: { stroke: "#ff8a65", strokeDasharray: "6 6", opacity: rt } });
      fx.push({ kind: "note", x: Math.max(760, rMid[0] - 520), y: rMid[1] - 220, text: "Ridge: V points downhill ↓", className: "fx-note" });
      overlays.push({ pts: sm, color: "#ff8a65", width: 3.4, progress: rt });
      marks.push({ x: rMid[0], y: rMid[1], label: "ridge", dot: false, color: "#ff8a65", dx: -50, dy: -30 });
    }
    content = (
      <div className="tm-stage split">
        <ContourMap land={L} scene={scene} tint shade fx={fx} />
        <ReliefView land={L} params={{ az: 18, tilt: 50, levels: reliefLevels(L, null), overlays, marks }} alt="3D view synchronized with the contour map." />
      </div>
    );
  } else if (play === "flow" || play === "flowsolve") {
    const d = distAt(dropData.xs, dropData.len, b);
    const pts = upTo(dropData.prof, d);
    const q = pointAt(dropData.prof, d);
    const fx: MapFxItem[] = [];
    if (d > 0) {
      fx.push({ kind: "path", pts, className: "fx-flow-halo" });
      fx.push({ kind: "path", pts, className: "fx-flow" });
    }
    for (const c of dropData.xs) {
      if (c.d <= d + 0.01) fx.push({ kind: "dot", x: c.x, y: c.y, r: 4.2, className: "fx-x down" });
    }
    fx.push({ kind: "dot", x: q.x, y: q.y, r: 5, className: "fx-dot" });
    const crossedCount = dropData.xs.filter((c) => c.d <= d + 0.01).length;
    const isSplit = play === "flow" && size === "large";
    content = isSplit ? (
      <div className="tm-stage split">
        <ContourMap land={L} scene={scene} tint shade fx={fx} />
        <ReliefView
          land={L}
          params={{
            az: 18, tilt: 50, levels: reliefLevels(L, null),
            overlays: d > 0 ? [{ pts, color: "#8ec5ff", width: 3.2 }] : [],
            marks: [
              { x: dropData.start[0], y: dropData.start[1], label: "Rain", color: "#8ec5ff", dx: 8, dy: -26 },
              { x: q.x, y: q.y, dot: true, color: "#8ec5ff", r: 4 },
            ],
          }}
          alt="3D view of water running downhill."
        />
      </div>
    ) : (
      <div className="tm-stage single">
        <ContourMap land={L} scene={scene} tint={false} shade={false} fx={fx} />
        <p className="tm-tally" aria-live="polite">
          {crossedCount === 0
            ? "Starts downhill perpendicular to the nearest lower contour."
            : `Crossed ${crossedCount} of ${dropData.xs.length} lines downhill${b >= beats - 0.05 && dropData.end.startsWith("lake:") ? ` → Lake ${dropData.end.slice(5)}` : ""}.`}
        </p>
      </div>
    );
  } else if (play === "routes" && routesData.list.length > 0) {
    const list = routesData.list;
    const limit = scene.limit;
    const isLessonCompare = size === "large" && limit == null && list.length >= 2;
    const atCompletedEnd = b >= list.length - 1e-4;
    // Manual stepping (paused at an exact integer beat 0, 1, ...) shows that route's COMPLETED state
    // rather than an almost-empty 1% stub profile, while continuous playback traces each route smoothly.
    const cur = clamp(Math.floor(b), 0, list.length - 1);
    const frac = clamp(b - cur, 0, 1);
    const manualCompletedStill = !timeline.playing && !atCompletedEnd && frac < 0.02;
    const showSimultaneous = isLessonCompare && atCompletedEnd;
    const fx: MapFxItem[] = [];
    const colours = ["#ff8a65", "#8ec5ff", "#e3cf6a"];
    const tally: { id: string; cls: string; ups: number; broke: boolean }[] = [];

    list.forEach((r, i) => {
      if (i > cur && !atCompletedEnd) return;
      const p = atCompletedEnd || i < cur || (i === cur && manualCompletedStill) ? 1 : ease(frac);
      const d = p * r.len;
      const cls = `r${(i % 3) + 1}`;
      if (d <= 0) {
        tally.push({ id: r.id, cls, ups: 0, broke: false });
        return;
      }
      fx.push({ kind: "path", pts: upTo(r.prof, d), className: "fx-trace", style: { stroke: colours[i % 3], strokeWidth: 4.5 } });
      for (const c of r.xs) {
        if (c.d <= d + 0.01) fx.push({ kind: "dot", x: c.x, y: c.y, r: 4, className: `fx-x ${c.dir > 0 ? "up" : "down"}` });
      }
      const over = limit != null ? r.xs.find((c) => c.level === limit && c.dir > 0) : undefined;
      let broke = false;
      if (over && over.d <= d) {
        broke = true;
        fx.push({ kind: "dot", x: over.x, y: over.y, r: 6.5, className: "fx-x bad" });
        fx.push({ kind: "note", x: over.x + 160, y: over.y + 90, text: `above ${limit} m`, className: "fx-note" });
      }
      tally.push({ id: r.id, cls, ups: r.xs.filter((c) => c.dir > 0 && c.d <= d).length, broke });
    });

    const active = list[cur];
    const progress = atCompletedEnd || manualCompletedStill ? 1 : Math.max(0.01, ease(frac));
    const startPt = scene.marks?.points?.[0]?.id ?? "S";
    const endPt = scene.marks?.points?.[1]?.id ?? "H";
    const compareSeries: CompareProfileSeries[] | undefined = showSimultaneous
      ? list.map((r, i) => ({
          id: r.id,
          data: r.prof,
          crossings: r.xs,
          cls: `r${(i % 3) + 1}`,
        }))
      : undefined;

    content = (
      <div className="tm-stage map-profile">
        <ContourMap land={L} scene={scene} fx={fx} />
        <ProfileView
          data={active.prof}
          progress={progress}
          interval={L.interval}
          ymin={routesData.ymin}
          ymax={routesData.ymax}
          xmax={isLessonCompare ? routesData.maxLen : undefined}
          limit={limit}
          crossings={active.xs}
          cls={`r${(cur % 3) + 1}`}
          small={size === "small"}
          startLabel={startPt}
          endLabel={showSimultaneous ? `${endPt} · all routes` : `${endPt} · route ${active.id}`}
          dot={!showSimultaneous}
          compareSeries={compareSeries}
        />
        <div className="tm-tally-row" aria-live="polite">
          {tally.map((item) => (
            <span key={item.id} className={`tm-tally-chip ${item.cls}${item.broke ? " bad" : ""}`}>
              <i className={`tm-swatch ${item.cls}`} aria-hidden="true" />
              Route {item.id}: {item.ups * L.interval} m climb ({item.ups} up){item.broke && limit ? ` · breaks ${limit} m` : ""}
            </span>
          ))}
        </div>
      </div>
    );
  } else {
    content = <div className="tm-stage single"><ContourMap land={L} scene={scene} tint={!!scene.tint} shade={!!scene.shade} focus={props.focus} /></div>;
  }

  return (
    <figure className={`scene terrain explain ${size}`} aria-label={describeTerrain(scene, "explain")}>
      {content}
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel={stepLabel} />
    </figure>
  );
}

// --- Static Terrain Views (situation mode & static explain) ------------------------------------------

function StaticTerrain({ scene, mode, focus, size }: { scene: TerrainSceneData; mode: SceneMode; focus?: FocusTarget[]; size: "small" | "medium" | "large" }) {
  const hasRelief = Boolean(scene.features?.length || scene.relief?.features?.length);
  const L = useMemo(() => (hasRelief ? buildLand(scene) : null), [scene, hasRelief]);
  const flippedLand = useMemo(() => {
    if (!scene.recon) return null;
    if (scene.recon.model) return buildLand(scene.recon.model);
    if (scene.recon.flip != null && scene.recon.to) return buildLand(flipFeatureSpec(scene, scene.recon.flip, scene.recon.to));
    return null;
  }, [scene]);

  // Visual answer option: static elevation profile
  if (scene.view === "profile") {
    const prof = useMemo(() => buildProfileOptionData(L, scene), [L, scene]);
    return (
      <figure className={`scene terrain profile-opt ${size}`} aria-label={describeTerrain(scene, mode)}>
        <ProfileView
          data={prof}
          interval={scene.interval ?? L?.interval ?? 50}
          ymin={scene.profile?.ymin}
          ymax={scene.profile?.ymax}
          limit={scene.profile?.limit}
          limitLabel={scene.profile?.limitLabel}
          xNorm={scene.profile?.xNorm ?? true}
          startLabel={scene.profile?.startLabel ?? "S"}
          endLabel={scene.profile?.endLabel ?? "F"}
          small
        />
      </figure>
    );
  }

  if (!L) return null;

  // 3D reconstruction diagnostic item: contour map (no tint/shade) beside clay 3D model seen from the south
  if (scene.view === "recon" && flippedLand) {
    const cam = scene.recon?.camera;
    return (
      <figure className={`scene terrain recon ${size}`} aria-label={describeTerrain(scene, mode)}>
        <div className="tm-stage recon-split">
          <div className="tm-pane">
            <span className="tm-pane-cap">Contour map</span>
            <ContourMap land={L} scene={scene} tint={false} shade={false} legend={scene.legend !== false} labels={scene.labels !== false} focus={focus} />
          </div>
          <div className="tm-pane">
            <span className="tm-pane-cap">3D model (seen from south)</span>
            <ReliefView
              land={flippedLand}
              res={72}
              magnify
              params={{
                az: cam?.az ?? 0,
                tilt: cam?.tilt ?? 54,
                exag: cam?.exag ?? 1.6,
                clay: scene.recon?.clay !== false,
                levels: [],
                lakes: true,
              }}
              alt="3D model built from the map, seen from the south."
            />
          </div>
        </div>
      </figure>
    );
  }

  // Situation mode MUST NEVER show relief tint or hillshade (rendering contract §4).
  const allowTint = mode === "explain" && Boolean(scene.tint);
  const allowShade = mode === "explain" && Boolean(scene.shade);

  return (
    <figure className={`scene terrain static ${size}`} aria-label={describeTerrain(scene, mode)}>
      <div className="tm-stage single">
        <ContourMap
          land={L}
          scene={scene}
          tint={allowTint}
          shade={allowShade}
          legend={scene.legend !== false}
          labels={scene.labels !== false}
          focus={focus}
          alt={describeTerrain(scene, mode)}
        />
      </div>
    </figure>
  );
}

// --- Entry point -------------------------------------------------------------------------------------

export default function TerrainScene(props: Props) {
  const { scene, mode, play, focus, size = "medium" } = props;
  if (mode === "situation") {
    return <StaticTerrain scene={scene} mode="situation" focus={focus} size={size} />;
  }
  if (play === "method-climb" || scene.view === "method-climb" || scene.method === "method-climb") return <MethodClimbPlay {...props} />;
  if (play === "method-flow" || scene.view === "method-flow" || scene.method === "method-flow") return <MethodFlowPlay {...props} />;
  if (play) return <AnimatedTerrain {...props} />;
  return <StaticTerrain scene={scene} mode="explain" focus={focus} size={size} />;
}
