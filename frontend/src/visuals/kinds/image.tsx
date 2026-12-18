// Digital image processing scenes ("image" kind, rendering contract Draft 3).
//
// Ported from Agent B's Luma prototype (model.mjs, visuals.mjs) and extended for Stage 1 neutral PNG exhibits,
// multi-frame "sequence" plays, multi-stage "pipeline" demonstrations, linked highlighting, and the shared player.
//
// situation mode (checks and practice stems): static only, given values or neutral exhibit only, no derived outputs.
// explain mode (lessons and revealed hints): beat-driven plays via useTimeline + PlayerControls.

import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { useAssetResolver, useAssetUrl, useAssetUrl as resolveSingleAsset } from "../assets";
import { LinkedText, useHighlight } from "../highlight";
import Magnifier from "../Magnifier";
import { PlayerControls, useMotion, useTimeline } from "../motion";
import { wrap } from "../PixelScene";
import type { FocusTarget, ImageScene as ImageSceneData, MagnifyRect, Play, SceneMode } from "../types";
import { addDust, filter, findFocalPatch, mean, median, patch, runPipeline, type FilterMethod } from "./imageModel";

function resolveMagnify(spec: boolean | MagnifyRect[] | undefined): { enabled: boolean; regions?: MagnifyRect[] } {
  if (spec === false) return { enabled: false };
  if (Array.isArray(spec)) {
    return spec.length > 0 ? { enabled: true, regions: spec } : { enabled: false };
  }
  return { enabled: true, regions: undefined };
}

interface Props {
  scene: ImageSceneData;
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

export function imageTargets(scene: ImageSceneData): { id: string; label: string }[] {
  const out: { id: string; label: string }[] = [];
  if (scene.values?.length) {
    const width = scene.width ?? 3;
    const rows = Math.max(1, Math.floor(scene.values.length / width));
    for (let r = 1; r <= rows; r++) {
      out.push({ id: `r:${r}`, label: `row ${r}` });
      for (let c = 1; c <= width; c++) {
        out.push({ id: `p:${r},${c}`, label: `pixel (${r}, ${c})` });
      }
    }
    for (let c = 1; c <= width; c++) {
      out.push({ id: `col:${c}`, label: `column ${c}` });
    }
  }
  if (scene.other?.length) {
    out.push({ id: "patch:A", label: "patch A" }, { id: "patch:B", label: "patch B" });
  }
  if (scene.regions?.length) {
    for (const region of scene.regions) {
      out.push({ id: `region:${region.id}`, label: region.label ?? region.id });
      if (/^[A-C]$/.test(region.id)) {
        out.push({ id: `patch:${region.id}`, label: region.label ?? `patch ${region.id}` });
      }
    }
  }
  if (scene.asset && !scene.values?.length && !scene.regions?.length) {
    // Allow Stage 1 exhibits and photo scenes to reference named patches or standard 3x3 coordinates in links/focus.
    out.push(
      { id: "patch:A", label: "patch A" },
      { id: "patch:B", label: "patch B" },
      { id: "patch:C", label: "patch C" },
    );
    for (let r = 1; r <= 3; r++) {
      out.push({ id: `r:${r}`, label: `row ${r}` });
      for (let c = 1; c <= 3; c++) out.push({ id: `p:${r},${c}`, label: `pixel (${r}, ${c})` });
    }
    for (let c = 1; c <= 3; c++) out.push({ id: `col:${c}`, label: `column ${c}` });
  }
  return out;
}

export function describeImage(scene: ImageSceneData, mode: SceneMode): string {
  if (scene.alt) return scene.alt;
  if (scene.values?.length) {
    const width = scene.width ?? 3;
    const rows = Math.floor(scene.values.length / width);
    const list = scene.values.join(", ");
    if (scene.other?.length) {
      return `Two ${rows} by ${width} grayscale patches. Patch A: ${list}. Patch B: ${scene.other.join(", ")}.`;
    }
    return `${rows} by ${width} grayscale patch: ${list}.`;
  }
  if (scene.frames?.length && mode === "explain") {
    return `Illustrated sequence with ${scene.frames.length} steps.`;
  }
  if (scene.asset) {
    return "Grayscale photograph exhibit.";
  }
  return "Image diagram.";
}

function cellTargets(target: string | null, rows: number, width: number): Set<number> {
  const cells = new Set<number>();
  if (!target) return cells;
  const p = /^p:(\d+),(\d+)$/.exec(target);
  if (p) {
    const r = Number(p[1]) - 1;
    const c = Number(p[2]) - 1;
    if (r >= 0 && r < rows && c >= 0 && c < width) cells.add(r * width + c);
    return cells;
  }
  const rMatch = /^r:(\d+)$/.exec(target);
  if (rMatch) {
    const r = Number(rMatch[1]) - 1;
    if (r >= 0 && r < rows) for (let c = 0; c < width; c++) cells.add(r * width + c);
    return cells;
  }
  const cMatch = /^col:(\d+)$/.exec(target);
  if (cMatch) {
    const c = Number(cMatch[1]) - 1;
    if (c >= 0 && c < width) for (let r = 0; r < rows; r++) cells.add(r * width + c);
  }
  return cells;
}

function focusToCells(focus: FocusTarget[] | undefined, rows: number, width: number): Set<number> {
  const out = new Set<number>();
  for (const item of focus ?? []) {
    if (typeof item === "number") {
      if (item >= 1 && item <= rows * width) out.add(item - 1);
    } else {
      for (const cell of cellTargets(item, rows, width)) out.add(cell);
    }
  }
  return out;
}

function focusHasPatch(focus: FocusTarget[] | undefined, name: string): boolean {
  return (focus ?? []).some((item) => item === `patch:${name}` || item === `region:${name}`);
}

function pixelStyle(value: number): CSSProperties {
  return {
    backgroundColor: `rgb(${value}, ${value}, ${value})`,
    color: value < 119 ? "#ffffff" : "#101619",
  };
}

function PixelMatrix({
  values,
  width = 3,
  marks,
  lit,
  focusCells,
  windowStart,
  patchName,
  compact,
}: {
  values: number[];
  width?: number;
  marks?: number[];
  lit?: Set<number> | null;
  focusCells?: Set<number>;
  windowStart?: number | null;
  patchName?: "A" | "B";
  compact?: boolean;
}) {
  const rows = Math.max(1, Math.floor(values.length / width));
  const { highlight, onTarget } = useHighlight();
  const hlCells = useMemo(() => cellTargets(highlight, rows, width), [highlight, rows, width]);
  const patchHl = patchName && highlight === `patch:${patchName}`;
  const defaultMarks = marks ?? (values.length === 9 && width === 3 ? [4] : []);

  return (
    <div
      className={`img-matrix${compact ? " compact" : ""}${patchHl ? " hl-patch" : ""}`}
      style={{ "--img-cols": width } as CSSProperties}
      onMouseLeave={onTarget ? () => onTarget(null) : undefined}
    >
      {values.map((v, i) => {
        const r = Math.floor(i / width) + 1;
        const c = (i % width) + 1;
        const markIndex = defaultMarks.indexOf(i);
        const isMarked = markIndex >= 0;
        const isDim = lit != null && !lit.has(i);
        const isFocus = focusCells?.has(i) ?? false;
        const isHl = hlCells.has(i);
        return (
          <span
            key={i}
            className={`img-pixel${isMarked ? " mark" : ""}${isDim ? " dim" : ""}${isFocus ? " focus" : ""}${isHl ? " hl" : ""}`}
            style={pixelStyle(v)}
            onMouseEnter={onTarget ? () => onTarget(patchName ? `patch:${patchName}` : `p:${r},${c}`) : undefined}
          >
            {v}
            {defaultMarks.length > 1 && isMarked && <strong className="img-tag">{"ABC"[markIndex]}</strong>}
          </span>
        );
      })}
      {windowStart != null && (
        <span className="img-window" style={{ "--win-col": windowStart } as CSSProperties} aria-hidden="true" />
      )}
    </div>
  );
}

function PixelChips({ values, picked = -1 }: { values: number[]; picked?: number }) {
  return (
    <div className="img-chips">
      {values.map((v, i) => (
        <span key={i} className={`img-chip${picked === i ? " pick" : ""}`} style={pixelStyle(v)}>
          {v}
        </span>
      ))}
    </div>
  );
}

interface PhotoLayers {
  width: number;
  height: number;
  original: Uint8ClampedArray;
  fx: number;
  fy: number;
  originalCanvas: HTMLCanvasElement;
  dustCanvas: HTMLCanvasElement;
  medianCanvas: HTMLCanvasElement;
  meanCanvas: HTMLCanvasElement;
}

function makeSurface(width: number, height: number, pixels?: Uint8ClampedArray): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  if (pixels) {
    const ctx = canvas.getContext("2d");
    if (ctx) {
      const img = ctx.createImageData(width, height);
      for (let i = 0; i < pixels.length; i++) {
        const v = pixels[i];
        const o = i * 4;
        img.data[o] = v;
        img.data[o + 1] = v;
        img.data[o + 2] = v;
        img.data[o + 3] = 255;
      }
      ctx.putImageData(img, 0, 0);
    }
  }
  return canvas;
}

function useDevelopedPhoto(scene: ImageSceneData): { layers: PhotoLayers | null; error: string | null } {
  const assetUrl = useAssetUrl(scene.asset);
  const [layers, setLayers] = useState<PhotoLayers | null>(null);
  const [error, setError] = useState<string | null>(null);
  const cropKey = scene.crop?.join(",") ?? "";
  const sizeKey = scene.size?.join(",") ?? "";
  const dustSeed = scene.dust?.seed ?? 341;
  const dustRate = scene.dust?.rate ?? 0.06;

  useEffect(() => {
    if (!assetUrl) {
      setLayers(null);
      return;
    }
    let cancelled = false;
    setError(null);
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      if (cancelled) return;
      const width = scene.size?.[0] ?? 504;
      const height = scene.size?.[1] ?? 324;
      const photo = makeSurface(width, height);
      const ctx = photo.getContext("2d");
      if (!ctx) return;
      if (scene.crop) {
        const [sx, sy, sw, sh] = scene.crop;
        ctx.drawImage(img, sx, sy, sw, sh, 0, 0, width, height);
      } else {
        ctx.drawImage(img, 0, 0, img.naturalWidth, img.naturalHeight, 0, 0, width, height);
      }
      const rgba = ctx.getImageData(0, 0, width, height).data;
      const original = new Uint8ClampedArray(width * height);
      for (let i = 0; i < original.length; i++) {
        const o = i * 4;
        // True luminance for colour photos; exact channel value for grayscale scans.
        original[i] = Math.round(0.299 * rgba[o] + 0.587 * rgba[o + 1] + 0.114 * rgba[o + 2]);
      }
      const { fx, fy } = findFocalPatch(original, width, height);
      const dusty = addDust(original, dustSeed, dustRate);
      setLayers({
        width,
        height,
        original,
        fx,
        fy,
        originalCanvas: makeSurface(width, height, original),
        dustCanvas: makeSurface(width, height, dusty),
        medianCanvas: makeSurface(width, height, filter(dusty, width, "median")),
        meanCanvas: makeSurface(width, height, filter(dusty, width, "mean")),
      });
    };
    img.onerror = () => {
      if (!cancelled) setError(`Asset "${scene.asset}" is not loaded yet.`);
    };
    img.src = assetUrl;
    return () => {
      cancelled = true;
    };
  }, [assetUrl, cropKey, sizeKey, dustSeed, dustRate, scene.asset]);

  return { layers, error };
}

// --- Static situation renderer (checks, practice stems, L1 focus) ------------------------------------

function StaticImage({ scene, focus, size, pulse }: { scene: ImageSceneData; focus?: FocusTarget[]; size: "small" | "medium" | "large"; pulse?: boolean }) {
  const assetUrl = useAssetUrl(scene.asset);
  const { highlight, onTarget } = useHighlight();
  const [failed, setFailed] = useState(false);

  useEffect(() => setFailed(false), [assetUrl]);

  // Neutral bitmap exhibit (Stage 1 PNGs or static photograph): NEVER add dust or derived values here.
  if (scene.asset && !scene.values?.length) {
    const activeTargets = new Set<string>([...(focus ?? []).map(String), ...(highlight ? [highlight] : [])]);
    const matchedRegions = (scene.regions ?? []).filter(
      (r) => activeTargets.has(`region:${r.id}`) || activeTargets.has(`patch:${r.id}`),
    );
    const unmatchedFocusLabels = (focus ?? [])
      .map(String)
      .filter((f) => !matchedRegions.some((r) => f === `region:${r.id}` || f === `patch:${r.id}`))
      .map((f) => f.replace(/^patch:/, "Patch ").replace(/^region:/, ""));

    const mag = resolveMagnify(scene.magnify);
    return (
      <figure className={`scene image static ${size}${pulse ? " pulse-focus" : ""}`} role="img" aria-label={describeImage(scene, "situation")}>
        <div className="img-exhibit">
          {assetUrl && !failed ? (
            <Magnifier
              zoom={3}
              pixelated
              allowPin
              showAffordance={mag.enabled}
              enabled={mag.enabled}
              regions={mag.regions}
              contentKey={assetUrl}
              label={scene.alt ?? "photograph"}
            >
              <div className="img-media-box">
                <img src={assetUrl} alt={describeImage(scene, "situation")} className="img-bitmap" onError={() => setFailed(true)} />
                {scene.regions && scene.regions.length > 0 && (
                  <svg className="img-overlay" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                    {scene.regions.map((region) => {
                      const on = activeTargets.has(`region:${region.id}`) || activeTargets.has(`patch:${region.id}`);
                      return (
                        <rect
                          key={region.id}
                          x={region.x * 100}
                          y={region.y * 100}
                          width={region.w * 100}
                          height={region.h * 100}
                          rx={1.5}
                          className={`img-region${on ? " on" : ""}`}
                          onMouseEnter={onTarget ? () => onTarget(`region:${region.id}`) : undefined}
                          onMouseLeave={onTarget ? () => onTarget(null) : undefined}
                        />
                      );
                    })}
                  </svg>
                )}
              </div>
            </Magnifier>
          ) : (
            <div className="img-missing-asset">
              <span>Asset <code>{scene.asset}</code> not loaded</span>
              <small>In /kit, use "Load assets…" to select the topic's image folder.</small>
            </div>
          )}
        </div>
        {unmatchedFocusLabels.length > 0 && (
          <figcaption className="img-focus-note">Look closely at: <strong>{unmatchedFocusLabels.join(", ")}</strong></figcaption>
        )}
      </figure>
    );
  }

  // Numeric pixel patch (or A/B duo)
  const values = scene.values ?? [];
  const width = scene.width ?? 3;
  const rows = Math.max(1, Math.floor(values.length / width));
  const focusCells = focusToCells(focus, rows, width);
  const compact = size === "small";

  if (scene.other?.length) {
    return (
      <figure className={`scene image static duo ${size}${pulse ? " pulse-focus" : ""}`} role="img" aria-label={describeImage(scene, "situation")}>
        <div className="img-duo">
          <div className={`img-tagged${focusHasPatch(focus, "A") ? " focused-patch" : ""}`}>
            <span className="img-patch-label">Patch A</span>
            <PixelMatrix values={values} width={width} marks={scene.marks} focusCells={focusCells} patchName="A" compact={compact} />
          </div>
          <div className={`img-tagged${focusHasPatch(focus, "B") ? " focused-patch" : ""}`}>
            <span className="img-patch-label">Patch B</span>
            <PixelMatrix values={scene.other} width={width} marks={scene.marks} focusCells={focusCells} patchName="B" compact={compact} />
          </div>
        </div>
      </figure>
    );
  }

  return (
    <figure className={`scene image static ${size}${pulse ? " pulse-focus" : ""}`} role="img" aria-label={describeImage(scene, "situation")}>
      <PixelMatrix values={values} width={width} marks={scene.marks} focusCells={focusCells} compact={compact} />
    </figure>
  );
}

// --- Photo Zoom Play ---------------------------------------------------------------------------------

function ZoomPhoto({ scene, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const { layers, error } = useDevelopedPhoto(scene);
  const { highlight } = useHighlight();
  const timeline = useTimeline({ end: 3, speed: 0.72, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !layers) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const t = Math.max(0, Math.min(1, timeline.t / 3));
    const { width, height, fx, fy, original, originalCanvas } = layers;
    const cw = canvas.width;
    const ch = canvas.height;
    const scale = 56 ** t;
    const w = width / scale;
    const h = height / scale;
    const x = Math.max(0, Math.min(width - w, fx + 0.5 - w / 2));
    const y = Math.max(0, Math.min(height - h, fy + 0.5 - h / 2));

    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, cw, ch);
    ctx.drawImage(originalCanvas, x, y, w, h, 0, 0, cw, ch);

    const unit = (cw / width) * scale;
    if (t > 0.92) {
      ctx.fillStyle = "#15181d";
      ctx.fillRect(0, 0, cw, ch);
      const hl = cellTargets(highlight, 3, 3);
      for (let j = fy - 3; j <= fy + 3; j++) {
        for (let i = fx - 5; i <= fx + 5; i++) {
          if (j < 0 || j >= height || i < 0 || i >= width) continue;
          const v = original[j * width + i];
          const a = cw / 2 + (i - fx - 0.5) * unit;
          const b = ch / 2 + (j - fy - 0.5) * unit;
          ctx.fillStyle = `rgb(${v},${v},${v})`;
          ctx.fillRect(a + 1.5, b + 1.5, unit - 3, unit - 3);
          const inPatch = Math.abs(i - fx) <= 1 && Math.abs(j - fy) <= 1;
          const idx = (j - (fy - 1)) * 3 + (i - (fx - 1));
          if (inPatch && hl.has(idx)) {
            ctx.strokeStyle = "#5ed8c4";
            ctx.lineWidth = 4;
            ctx.strokeRect(a + 2, b + 2, unit - 4, unit - 4);
          }
          ctx.fillStyle = v < 120 ? "#ffffff" : "#101619";
          ctx.font = `600 ${Math.max(18, Math.round(unit * 0.28))}px "JetBrains Mono", ui-monospace, monospace`;
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          if (b > 0 && b + unit < ch && a >= 0 && a + unit <= cw) {
            ctx.fillText(String(v), a + unit / 2, b + unit / 2);
          }
        }
      }
    }
    const box = Math.max(28, unit * 3);
    ctx.lineWidth = 4.5;
    ctx.strokeStyle = "#ffbe68";
    ctx.strokeRect((fx + 0.5 - x) * unit - box / 2, (fy + 0.5 - y) * unit - box / 2, box, box);
  }, [layers, timeline.t, highlight]);

  const beat = Math.round(timeline.t);
  const caption = beat === 0
    ? "Full grayscale photograph — the gold box marks a 3 × 3 pixel area."
    : beat < 3
      ? "Zooming in toward the individual pixels."
      : "Each square stores one brightness number from 0 (black) to 255 (white).";

  return (
    <figure className={`scene image explain photo-stage ${size}`} aria-label={describeImage(scene, "explain")}>
      {error ? (
        <div className="img-missing-asset"><span>{error}</span><small>Load the photograph asset to view the zoom.</small></div>
      ) : (
        <div className="img-photo-frame">
          <canvas ref={canvasRef} width={1008} height={648} className="img-photo-canvas" role="img" aria-label={caption} />
        </div>
      )}
      <figcaption className="img-caption" aria-live="polite">{caption}</figcaption>
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Zoom in" />
    </figure>
  );
}

// --- Photo Wipe Comparison Play ----------------------------------------------------------------------

type WipeMode = "median" | "mean" | "both";

function WipePhoto({ scene, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const { layers, error } = useDevelopedPhoto(scene);
  const [compare, setCompare] = useState<WipeMode>("median");
  const [manual, setManual] = useState<number | null>(null);
  const timeline = useTimeline({ end: 2, speed: 0.65, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const canvasRef = useRef<HTMLCanvasElement>(null);

  // Beat sweeps divider from 0.85 -> 0.18 -> 0.5 so participant sees dusty, cleaned, and split view.
  const autoFraction = timeline.t <= 1 ? 0.85 - 0.67 * timeline.t : 0.18 + 0.32 * (timeline.t - 1);
  const fraction = manual ?? autoFraction;

  const leftKey = compare === "both" ? "mean" : "dust";
  const rightKey = compare === "mean" ? "mean" : "median";
  const leftLabel = leftKey === "dust" ? "Dust added" : "Mean filter";
  const rightLabel = rightKey === "mean" ? "Mean filter" : "Median filter";

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !layers) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const cw = canvas.width;
    const ch = canvas.height;
    const leftCanvas = leftKey === "dust" ? layers.dustCanvas : layers.meanCanvas;
    const rightCanvas = rightKey === "mean" ? layers.meanCanvas : layers.medianCanvas;

    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(rightCanvas, 0, 0, cw, ch);
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, cw * fraction, ch);
    ctx.clip();
    ctx.drawImage(leftCanvas, 0, 0, cw, ch);
    ctx.restore();
  }, [layers, fraction, leftKey, rightKey]);

  const wrapped = useMemo(() => {
    const base = wrap(timeline, onReplay, onSkip);
    return {
      ...base,
      play: () => { setManual(null); base.play(); },
      replay: () => { setManual(null); base.replay(); },
      step: () => { setManual(null); base.step(); },
      finish: () => { setManual(null); base.finish(); },
    };
  }, [timeline, onReplay, onSkip]);

  return (
    <figure className={`scene image explain photo-stage ${size}`} aria-label={`${leftLabel} on the left, ${rightLabel} on the right.`}>
      <div className="segmented" role="radiogroup" aria-label="Filter comparison">
        {([
          ["median", "Dust vs Median"],
          ["mean", "Dust vs Mean"],
          ["both", "Mean vs Median"],
        ] as const).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="radio"
            aria-checked={compare === id}
            className={compare === id ? "segment on" : "segment"}
            onClick={() => setCompare(id)}
          >
            {label}
          </button>
        ))}
      </div>
      {error ? (
        <div className="img-missing-asset"><span>{error}</span><small>Load the photograph asset to compare filters.</small></div>
      ) : (
        <div className="img-photo-frame wipe">
          <canvas
            ref={canvasRef}
            width={1008}
            height={648}
            className="img-photo-canvas"
            role="img"
            aria-label={`${leftLabel} on the left, ${rightLabel} on the right. Drag or use arrow keys on the divider slider to compare.`}
          />
          <div className="img-wipe-handle" style={{ left: `${fraction * 100}%` }} aria-hidden="true">
            <span>↔</span>
          </div>
          {fraction > 0.22 && <span className="img-wipe-badge left">{leftLabel}</span>}
          {fraction < 0.78 && <span className="img-wipe-badge right">{rightLabel}</span>}
          <input
            type="range"
            className="img-wipe-scrub"
            min={0}
            max={100}
            step={1}
            value={Math.round(fraction * 100)}
            aria-label="Move the before and after comparison divider"
            onChange={(e) => {
              timeline.pause();
              setManual(Number(e.target.value) / 100);
            }}
          />
        </div>
      )}
      <figcaption className="img-caption">Drag the divider or switch tabs to compare how mean blurs edges while median removes isolated specks.</figcaption>
      <PlayerControls timeline={wrapped} stepLabel="Move divider" />
    </figure>
  );
}

// --- Pool (Mean) Play --------------------------------------------------------------------------------

function PoolPlay({ scene, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const values = scene.values ?? [];
  const timeline = useTimeline({ end: 3, speed: 0.75, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const beat = Math.floor(timeline.t + 1e-6);
  const count = [0, 3, 6, 9][Math.min(3, beat)];
  const sum = values.slice(0, count).reduce((a, b) => a + b, 0);
  const avg = values.length ? mean(values) : 0;
  const lit = count > 0 ? new Set(Array.from({ length: count }, (_, i) => i)) : null;

  return (
    <figure className={`scene image explain ${size}`} aria-label={describeImage(scene, "explain")}>
      <span className="img-caption">Illustrative patch · centre outlined</span>
      <PixelMatrix values={values} width={scene.width ?? 3} marks={scene.marks} lit={lit} compact={size === "small"} />
      <div className="img-readout" aria-live="polite">
        {beat === 0
          ? "Nine brightness values (include the centre)"
          : beat < 3
            ? `${count} values add up to ${sum}`
            : `${sum} ÷ 9 = ${avg}`}
      </div>
      <span className="img-caption">
        {beat >= 3 && values.length >= 5
          ? `The centre changes from ${values[4]} to ${avg}.`
          : "Add every pixel in the 3 × 3 square, including the centre."}
      </span>
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Add next row" />
    </figure>
  );
}

// --- Sort (Median) Play ------------------------------------------------------------------------------

function SortPlay({ scene, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const values = scene.values ?? [];
  const timeline = useTimeline({ end: 2, speed: 0.7, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const sorted = useMemo(() => [...values].sort((a, b) => a - b), [values]);
  const progress = Math.max(0, Math.min(1, timeline.t));
  const midPicked = timeline.t >= 1.5;

  // Map each original index to its target rank so chips stay ordered cleanly at beat >= 1.
  const displayed = progress >= 0.99 ? sorted : values;

  return (
    <figure className={`scene image explain ${size}`} aria-label={describeImage(scene, "explain")}>
      <span className="img-caption">Same illustrative patch</span>
      <PixelMatrix values={values} width={scene.width ?? 3} marks={scene.marks} compact={size === "small"} />
      <div className="img-sort-bar">
        <span className="img-sort-label">{progress >= 0.99 ? "Sorted darkest → brightest" : "Row order"}</span>
        <PixelChips values={displayed} picked={midPicked ? 4 : -1} />
      </div>
      <div className="img-readout" aria-live="polite">
        {timeline.t < 0.5
          ? "Read the nine values in row order."
          : !midPicked
            ? "Sort all nine values from darkest to brightest (keep repeats)."
            : `The 5th value is ${sorted[4] ?? 0} — the extreme speck sits at the end.`}
      </div>
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Step" />
    </figure>
  );
}

// --- Slide (Moving Window / Separate Copy) Play ------------------------------------------------------

function SlidePlay({ scene, options, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const values = scene.values ?? [];
  const width = scene.width ?? 5;
  const innerCount = Math.max(1, width - 2);
  const method: FilterMethod = options?.method === "mean" ? "mean" : "median";
  const timeline = useTimeline({ end: innerCount, speed: 0.75, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const completed = Math.min(innerCount, Math.floor(timeline.t + 1e-6));
  const calc = method === "mean" ? mean : median;

  const outputs = useMemo(
    () => Array.from({ length: innerCount }, (_, i) => calc(patch(values, width, i + 1, 1))),
    [values, width, innerCount, calc],
  );

  const activeCol = Math.min(innerCount, Math.max(1, completed || 1));
  const markCell = width + activeCol;

  return (
    <figure className={`scene image explain ${size}`} aria-label={describeImage(scene, "explain")}>
      <span className="img-caption">Original · window {activeCol} of {innerCount} (border unchanged)</span>
      <PixelMatrix
        values={values}
        width={width}
        marks={[markCell]}
        windowStart={timeline.atStart ? 0 : Math.min(innerCount - 1, Math.max(0, (completed || 1) - 1))}
        compact={size === "small"}
      />
      <span className="img-caption">Separate copy · centre row ({method})</span>
      <div className="img-copy-row" aria-live="polite">
        <span className="img-copy-cell border" title="Left border unchanged">{values[width]}</span>
        {outputs.map((val, i) => {
          const filled = i < completed;
          return (
            <span key={i} className={`img-copy-cell${filled ? " filled" : ""}`}>
              {filled ? val : "·"}
            </span>
          );
        })}
        <span className="img-copy-cell border" title="Right border unchanged">{values[width * 2 - 1]}</span>
      </div>
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Slide window" />
    </figure>
  );
}

// --- Multi-Stage Pipeline Play -----------------------------------------------------------------------

function PipelinePlay({ scene, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const values = scene.values ?? [];
  const width = scene.width ?? 5;
  const stages: FilterMethod[] = scene.stages?.length ? scene.stages : ["median", "mean"];
  const results = useMemo(() => runPipeline(values, width, stages), [values, width, stages]);
  const timeline = useTimeline({ end: stages.length, speed: 0.65, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const shown = Math.min(stages.length, Math.floor(timeline.t + 1e-6));

  return (
    <figure className={`scene image explain ${size}`} aria-label={`Multi-stage pipeline: original followed by ${stages.join(", ")}.`}>
      <div className="img-pipeline">
        {results.slice(0, shown + 1).map((grid, i) => (
          <div key={i} className="img-stage-card">
            <span className="img-patch-label">{i === 0 ? "Original" : `Pass ${i}: ${stages[i - 1]}`}</span>
            <PixelMatrix values={grid} width={width} marks={scene.marks} compact />
          </div>
        ))}
      </div>
      <span className="img-caption" aria-live="polite">
        {shown === 0
          ? "Start with the original grid before running pass 1."
          : `After pass ${shown} (${stages[shown - 1]}): each pass reads the previous copy and leaves the outer border unchanged.`}
      </span>
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Run next pass" />
    </figure>
  );
}

// --- Ordered Frame Sequence Play (Stage 1 multi-frame PNG exhibits) ----------------------------------

function SequencePlay({ scene, options, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const { highlight, onTarget } = useHighlight();
  const resolveAsset = useAssetResolver();
  const frames = useMemo(() => {
    if (scene.frames?.length) return scene.frames;
    return scene.asset ? [scene.asset] : [];
  }, [scene.frames, scene.asset]);
  const captions = Array.isArray(options?.captions) ? (options.captions as string[]) : null;
  const end = Math.max(1, frames.length - 1);
  // Captioned sequences run at ~5 s per frame (0.20 fps) so learners can read each step comfortably;
  // pause, step, replay, and skip remain available at all times with zero forced wait.
  const speed = captions ? 0.2 : 0.55;
  const timeline = useTimeline({ end, speed, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const frameIndex = frames.length <= 1 ? 0 : Math.min(frames.length - 1, Math.floor(timeline.t + 1e-6));
  const currentAsset = frames[frameIndex];
  const url = resolveSingleAsset(currentAsset);
  const [failed, setFailed] = useState(false);

  useEffect(() => setFailed(false), [url]);

  // Preload sibling frames so stepping and replay transitions stay smooth with zero decode lag.
  useEffect(() => {
    if (frames.length <= 1) return;
    for (const name of frames) {
      const targetUrl = resolveAsset(name);
      if (targetUrl) {
        const pre = new Image();
        pre.src = targetUrl;
      }
    }
  }, [frames, resolveAsset]);

  const activeCaption = captions && captions[frameIndex] ? captions[frameIndex] : null;
  const perFrameMagnify = Array.isArray(options?.magnify) ? (options.magnify as (boolean | MagnifyRect[])[]) : null;
  const mag = resolveMagnify(perFrameMagnify ? perFrameMagnify[frameIndex] : scene.magnify);
  const frameRegions = Array.isArray(options?.frameRegions) ? (options.frameRegions as string[][]) : null;
  const activeRegionIds = useMemo(() => {
    const set = new Set<string>(frameRegions?.[frameIndex] ?? []);
    if (highlight) {
      if (highlight.startsWith("region:")) set.add(highlight.slice(7));
      else if (highlight.startsWith("patch:")) set.add(highlight.slice(6));
    }
    return set;
  }, [frameRegions, frameIndex, highlight]);

  return (
    <figure className={`scene image explain sequence ${size}`} aria-label={describeImage(scene, "explain")}>
      <div className="img-exhibit">
        {url && !failed ? (
          <Magnifier
            zoom={3}
            pixelated
            allowPin
            showAffordance={mag.enabled}
            enabled={mag.enabled}
            regions={mag.regions}
            lensSize={size === "small" ? 172 : 196}
            contentKey={`${url}:${frameIndex}`}
            label={scene.alt ?? "image step"}
          >
            <div className="img-media-box">
              <img
                src={url}
                alt={activeCaption ? `${activeCaption} (Step ${frameIndex + 1} of ${frames.length})` : `${describeImage(scene, "explain")} (Step ${frameIndex + 1} of ${frames.length})`}
                className={`img-bitmap${!reduced && options?.transition !== "none" ? " img-frame-smooth" : ""}`}
                onError={() => setFailed(true)}
              />
              {scene.regions && scene.regions.length > 0 && (
                <svg className="img-overlay" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                  {scene.regions.map((region) => (
                    <rect
                      key={region.id}
                      x={region.x * 100}
                      y={region.y * 100}
                      width={region.w * 100}
                      height={region.h * 100}
                      rx={1.5}
                      className={`img-region${activeRegionIds.has(region.id) ? " on" : ""}`}
                    />
                  ))}
                </svg>
              )}
            </div>
          </Magnifier>
        ) : (
          <div className="img-missing-asset">
            <span>Frame <code>{currentAsset ?? "none"}</code> not loaded</span>
            <small>In /kit, use "Load assets…" to select the topic's image folder.</small>
          </div>
        )}
      </div>
      {activeCaption ? (
        <figcaption className="img-frame-caption" aria-live="polite">
          {frames.length > 1 && <span className="img-frame-step">Step {frameIndex + 1} of {frames.length}</span>}
          <span className="img-frame-copy">
            <LinkedText text={activeCaption} scene={scene} active={highlight} onTarget={onTarget ?? (() => {})} />
          </span>
        </figcaption>
      ) : frames.length > 1 ? (
        <figcaption className="img-caption" aria-live="polite">
          Frame {frameIndex + 1} of {frames.length}
        </figcaption>
      ) : null}
      {frames.length > 1 && (
        <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Next frame" />
      )}
    </figure>
  );
}

// --- L2 Generic Strategy Diagram (no exercise values) ------------------------------------------------

function StrategyPlay({ options, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const variant = String(options?.variant ?? "median");
  const timeline = useTimeline({ end: 2, speed: 0.65, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const beat = Math.min(2, Math.floor(timeline.t + 1e-6));

  const cells = Array.from({ length: 9 }, (_, i) => {
    if (beat === 0) return { label: String(i + 1), hot: i === 4 };
    if (variant === "mean") return { label: "+", hot: true };
    return { label: i < 5 ? "●" : "○", hot: i < 5 };
  });

  const caption = beat === 0
    ? "Count all nine positions in the 3 × 3 neighbourhood."
    : beat === 1
      ? (variant === "mean" ? "Every pixel pulls the total; divide by 9." : "Order the nine shades from dark to light.")
      : (variant === "mean" ? "Any mixed square gives grey between black and white." : "Five of nine decide the 5th (middle) position.");

  return (
    <figure className={`scene image explain strategy ${size}`} aria-label="General method diagram for a 3 by 3 filter.">
      <div className="img-minirow" aria-hidden="true">
        {cells.map((c, i) => (
          <span key={i} className={`img-minicell${c.hot ? " hot" : ""}`}>{c.label}</span>
        ))}
      </div>
      <figcaption className="img-caption" aria-live="polite">{caption}</figcaption>
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Step" />
    </figure>
  );
}

// --- L3/L4 Rank (before/after shift) and Compare (A/B median) Plays ---------------------------------

function RankPlay({ scene, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const values = scene.values ?? [];
  const change = scene.change ?? 255;
  const timeline = useTimeline({ end: 2, speed: 0.65, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const beat = Math.min(2, Math.floor(timeline.t + 1e-6));

  const sortedBefore = useMemo(() => [...values].sort((a, b) => a - b), [values]);
  const updated = useMemo(() => values.map((v, i) => (i === 4 ? change : v)), [values, change]);
  const sortedAfter = useMemo(() => [...updated].sort((a, b) => a - b), [updated]);
  const delta = mean(sortedAfter) - mean(sortedBefore);

  return (
    <figure className={`scene image explain ${size}`} aria-label="Before and after sorting comparison.">
      {beat === 0 ? (
        <PixelMatrix values={values} width={scene.width ?? 3} marks={scene.marks} compact={size === "small"} />
      ) : (
        <div className="img-compare-stack">
          <div className="img-sort-bar">
            <span className="img-sort-label">Before (median {sortedBefore[4]})</span>
            <PixelChips values={sortedBefore} picked={4} />
          </div>
          <div className="img-sort-bar">
            <span className="img-sort-label">After (median {sortedAfter[4]})</span>
            <PixelChips values={sortedAfter} picked={4} />
          </div>
          {beat >= 2 && (
            <div className="img-readout" aria-live="polite">
              Mean {delta >= 0 ? "rises" : "falls"} by {Math.abs(delta)} · median {sortedBefore[4] === sortedAfter[4] ? "stays unchanged" : `moves to ${sortedAfter[4]}`}
            </div>
          )}
        </div>
      )}
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Step" />
    </figure>
  );
}

function ComparePlay({ scene, autoPlay, startAtEnd, onPlayedThrough, onReplay, onSkip, size = "medium" }: Props) {
  const { reduced } = useMotion();
  const a = scene.values ?? [];
  const b = scene.other ?? a;
  const timeline = useTimeline({ end: 2, speed: 0.65, autoPlay, startAtEnd, reduced, onPlayedThrough });
  const beat = Math.min(2, Math.floor(timeline.t + 1e-6));
  const sortedA = useMemo(() => [...a].sort((x, y) => x - y), [a]);
  const sortedB = useMemo(() => [...b].sort((x, y) => x - y), [b]);

  return (
    <figure className={`scene image explain ${size}`} aria-label="Comparison of patches A and B sorted darkest to brightest.">
      {beat === 0 ? (
        <StaticImage scene={scene} size={size} />
      ) : (
        <div className="img-compare-stack">
          <div className="img-sort-bar">
            <span className="img-sort-label">A · {beat >= 2 ? `median ${sortedA[4]}` : "dark to bright"}</span>
            <PixelChips values={sortedA} picked={beat >= 2 ? 4 : -1} />
          </div>
          <div className="img-sort-bar">
            <span className="img-sort-label">B · {beat >= 2 ? `median ${sortedB[4]}` : "dark to bright"}</span>
            <PixelChips values={sortedB} picked={beat >= 2 ? 4 : -1} />
          </div>
        </div>
      )}
      <PlayerControls timeline={wrap(timeline, onReplay, onSkip)} stepLabel="Step" />
    </figure>
  );
}

// --- Entry point -------------------------------------------------------------------------------------

export default function ImageScene(props: Props) {
  const { scene, mode, play, focus, size = "medium" } = props;
  // Situation mode (checks, exercise stems, option pictures): strictly static, no derived outputs or motion.
  if (mode === "situation") {
    return <StaticImage scene={scene} focus={focus} size={size} />;
  }
  if (play === "spot") {
    return <StaticImage scene={scene} focus={focus} size={size} pulse />;
  }
  if (play === "zoom" && scene.asset) return <ZoomPhoto {...props} />;
  if (play === "wipe" && scene.asset) return <WipePhoto {...props} />;
  if (play === "sequence" && (scene.frames?.length || scene.asset)) return <SequencePlay {...props} />;
  if (play === "strategy") return <StrategyPlay {...props} />;
  if (play === "pipeline" && scene.values?.length) return <PipelinePlay {...props} />;
  if (play === "pool" && scene.values?.length) return <PoolPlay {...props} />;
  if (play === "sort" && scene.values?.length) return <SortPlay {...props} />;
  if (play === "slide" && scene.values?.length) return <SlidePlay {...props} />;
  if (play === "rank" && scene.values?.length) return <RankPlay {...props} />;
  if (play === "compare" && scene.values?.length) return <ComparePlay {...props} />;
  // Default explain fallback: if frames are present, play sequence; else static exhibit/patch.
  if (scene.frames?.length) return <SequencePlay {...props} />;
  return <StaticImage scene={scene} focus={focus} size={size} />;
}
