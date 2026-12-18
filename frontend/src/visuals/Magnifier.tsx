// Interactive 3x viewing magnifier for photographs, pixel grids, contour maps, elevation profiles, and 3D terrain.
//
// Pure viewing aid: magnifies only visual evidence already rendered in the DOM (original natural resolution for
// bitmaps with nearest-neighbour crispness; native vector scaling for SVGs; DPR canvas sampling for 3D relief).
// When explicit magnifiable regions are provided, pointer activation and source pixel sampling are strictly
// bounded to those regions so surrounding explanatory text, headings, or margins can never enter the lens.
// Never computes brightness values, never reveals hidden data, and never pauses or resets any timer.

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import type { MagnifyRect } from "./types";

export type MagnifierTrigger = "hover" | "pin" | "keyboard";

export interface MagnifierLogEvent {
  trigger: MagnifierTrigger;
  question_index: number | null;
}

export type MagnifierLogger = (event: MagnifierLogEvent) => void;

const MagnifierContext = createContext<{
  onUse?: MagnifierLogger;
  questionIndex?: number | null;
}>({});

export function MagnifierProvider({
  onUse,
  questionIndex = null,
  children,
}: {
  onUse?: MagnifierLogger;
  questionIndex?: number | null;
  children: ReactNode;
}) {
  return (
    <MagnifierContext.Provider value={{ onUse, questionIndex }}>
      {children}
    </MagnifierContext.Provider>
  );
}

interface MagnifierProps {
  children: ReactNode;
  zoom?: number;
  lensSize?: number;
  /** Preserve crisp nearest-neighbour pixel boundaries on bitmap images (default true). */
  pixelated?: boolean;
  /** Allow click-to-pin on the surface (disable inside radio labels so click selects the option). */
  allowPin?: boolean;
  /** Show the discreet 3x inspect button & affordance cue. */
  showAffordance?: boolean;
  /** Disable magnification (e.g. over interactive comparison sliders or text-only diagrams). */
  enabled?: boolean;
  /** Explicit normalized [0, 1] magnifiable sub-regions. Empty array disables magnification. */
  regions?: MagnifyRect[];
  /** Optional class forwarded to the wrapper. */
  className?: string;
  /** Key that invalidates SVG/canvas lens snapshot when underlying content changes (e.g. frame or map switch). */
  contentKey?: string | number;
  /** Accessible label describing the visual being inspected. */
  label?: string;
}

interface LensState {
  mode: "off" | "hover" | "pin" | "keyboard";
  u: number; // normalized [0, 1] across target media
  v: number;
  regionIndex: number;
}

const FULL_REGION: readonly MagnifyRect[] = [{ x: 0, y: 0, w: 1, h: 1 }];
const OFF: LensState = { mode: "off", u: 0.5, v: 0.5, regionIndex: 0 };
const MIN_HOVER_LOG_MS = 350;
const EPS = 1e-6;

function clamp(value: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, value));
}

function findMedia(root: HTMLElement | null): HTMLImageElement | HTMLCanvasElement | SVGSVGElement | null {
  if (!root) return null;
  return root.querySelector("img, canvas, svg");
}

function inRect(u: number, v: number, r: MagnifyRect): boolean {
  return u >= r.x - EPS && u <= r.x + r.w + EPS && v >= r.y - EPS && v <= r.y + r.h + EPS;
}

function findRegionAt(u: number, v: number, regions: readonly MagnifyRect[]): number {
  for (let i = 0; i < regions.length; i++) {
    if (inRect(u, v, regions[i])) return i;
  }
  return -1;
}

function regionCenter(r: MagnifyRect): { u: number; v: number } {
  return { u: clamp(r.x + r.w / 2, 0, 1), v: clamp(r.y + r.h / 2, 0, 1) };
}

function clampToRect(u: number, v: number, r: MagnifyRect): { u: number; v: number } {
  return {
    u: clamp(u, r.x, r.x + r.w),
    v: clamp(v, r.y, r.y + r.h),
  };
}

function findAdjacentRegion(
  currentIdx: number,
  dx: number,
  dy: number,
  u: number,
  v: number,
  regions: readonly MagnifyRect[],
): { regionIndex: number; u: number; v: number } | null {
  if (regions.length <= 1) return null;
  const cur = regions[currentIdx];
  const curCx = cur.x + cur.w / 2;
  const curCy = cur.y + cur.h / 2;
  let bestIdx = -1;
  let bestScore = Infinity;

  for (let i = 0; i < regions.length; i++) {
    if (i === currentIdx) continue;
    const r = regions[i];
    const cx = r.x + r.w / 2;
    const cy = r.y + r.h / 2;
    const primary = dx !== 0 ? (cx - curCx) * Math.sign(dx) : (cy - curCy) * Math.sign(dy);
    if (primary <= 1e-4) continue;
    const secondary = dx !== 0 ? Math.abs(cy - v) : Math.abs(cx - u);
    const score = primary + secondary * 0.5;
    if (score < bestScore) {
      bestScore = score;
      bestIdx = i;
    }
  }
  if (bestIdx < 0) return null;
  const next = regions[bestIdx];
  const padX = Math.min(0.02, next.w * 0.15);
  const padY = Math.min(0.02, next.h * 0.15);
  const nextU = dx > 0 ? next.x + padX : dx < 0 ? next.x + next.w - padX : clamp(u, next.x, next.x + next.w);
  const nextV = dy > 0 ? next.y + padY : dy < 0 ? next.y + next.h - padY : clamp(v, next.y, next.y + next.h);
  return { regionIndex: bestIdx, u: clamp(nextU, next.x, next.x + next.w), v: clamp(nextV, next.y, next.y + next.h) };
}

function placeLens(anchorX: number, anchorY: number, size: number, pinned: boolean) {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const pad = 12;
  const gap = 22;
  const extraH = pinned ? 34 : 0;
  const totalH = size + extraH;

  let left = anchorX + gap;
  if (left + size + pad > vw) {
    left = anchorX - size - gap;
  }
  left = clamp(left, pad, Math.max(pad, vw - size - pad));

  let top = anchorY - size * 0.55;
  if (top + totalH + pad > vh) {
    top = anchorY - totalH - gap;
  }
  if (top < pad) {
    top = anchorY + gap;
  }
  top = clamp(top, pad, Math.max(pad, vh - totalH - pad));

  return { left: Math.round(left), top: Math.round(top) };
}

export default function Magnifier({
  children,
  zoom = 3,
  lensSize = 196,
  pixelated = true,
  allowPin = true,
  showAffordance = true,
  enabled = true,
  regions,
  className = "",
  contentKey,
  label = "diagram",
}: MagnifierProps) {
  const { onUse, questionIndex = null } = useContext(MagnifierContext);
  const surfaceRef = useRef<HTMLDivElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const portalRef = useRef<HTMLDivElement>(null);
  const reticleRef = useRef<HTMLSpanElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const svgHostRef = useRef<HTMLDivElement>(null);
  const [lens, setLens] = useState<LensState>(OFF);
  const [inRegion, setInRegion] = useState(false);
  const [layoutTick, setLayoutTick] = useState(0);

  const hasExplicitRegions = regions !== undefined;
  const isEnabled = enabled && (!hasExplicitRegions || regions.length > 0);
  const regionsSig = useMemo(
    () => (regions ? regions.map((r) => `${r.x.toFixed(4)},${r.y.toFixed(4)},${r.w.toFixed(4)},${r.h.toFixed(4)}`).join("|") : "full"),
    [regions],
  );
  const effectiveRegions = useMemo<readonly MagnifyRect[]>(
    () => (regions && regions.length > 0 ? regions : FULL_REGION),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [regionsSig],
  );

  // Log only the first qualifying activation per step/item (no trajectory, dwell or coordinates).
  const loggedKeysRef = useRef<Set<string>>(new Set());
  const hoverTimerRef = useRef<number | null>(null);

  const clearHoverTimer = useCallback(() => {
    if (hoverTimerRef.current !== null) {
      window.clearTimeout(hoverTimerRef.current);
      hoverTimerRef.current = null;
    }
  }, []);

  const recordFirstActivation = useCallback(
    (trigger: MagnifierTrigger) => {
      if (!onUse) return;
      const key = String(questionIndex ?? "step");
      if (loggedKeysRef.current.has(key)) return;
      loggedKeysRef.current.add(key);
      onUse({ trigger, question_index: questionIndex ?? null });
    },
    [onUse, questionIndex],
  );

  const scheduleHoverLog = useCallback(() => {
    if (!onUse || hoverTimerRef.current !== null) return;
    const key = String(questionIndex ?? "step");
    if (loggedKeysRef.current.has(key)) return;
    hoverTimerRef.current = window.setTimeout(() => {
      hoverTimerRef.current = null;
      recordFirstActivation("hover");
    }, MIN_HOVER_LOG_MS);
  }, [onUse, questionIndex, recordFirstActivation]);

  const dismiss = useCallback(
    (returnFocus = false) => {
      clearHoverTimer();
      setLens((old) => (old.mode === "off" ? old : OFF));
      if (returnFocus) {
        toggleRef.current?.focus({ preventScroll: true });
      }
    },
    [clearHoverTimer],
  );

  useEffect(() => () => clearHoverTimer(), [clearHoverTimer]);
  useEffect(() => {
    if (!isEnabled) {
      dismiss(false);
      setInRegion((old) => (old ? false : old));
      return;
    }
    // Keep any active/pinned lens inside valid regions when frame regions change.
    setLens((old) => {
      if (old.mode === "off") return old;
      const idx = clamp(old.regionIndex, 0, effectiveRegions.length - 1);
      const reg = effectiveRegions[idx];
      if (inRect(old.u, old.v, reg)) {
        return idx === old.regionIndex ? old : { ...old, regionIndex: idx };
      }
      const hit = findRegionAt(old.u, old.v, effectiveRegions);
      if (hit >= 0) {
        return { ...old, regionIndex: hit };
      }
      const center = regionCenter(reg);
      return { ...old, regionIndex: idx, u: center.u, v: center.v };
    });
  }, [isEnabled, effectiveRegions, dismiss]);

  // Escape dismisses any active or pinned lens from anywhere on the page.
  useEffect(() => {
    if (lens.mode === "off") return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        dismiss(lens.mode === "keyboard");
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [lens.mode, dismiss]);

  // Listen to scroll/resize and async image loads while active.
  useEffect(() => {
    if (lens.mode === "off") return;
    const bump = () => setLayoutTick((n) => n + 1);
    window.addEventListener("scroll", bump, true);
    window.addEventListener("resize", bump);
    const media = findMedia(surfaceRef.current);
    const img = media instanceof HTMLImageElement ? media : null;
    if (img) img.addEventListener("load", bump);
    return () => {
      window.removeEventListener("scroll", bump, true);
      window.removeEventListener("resize", bump);
      if (img) img.removeEventListener("load", bump);
    };
  }, [lens.mode, contentKey]);

  // Single-phase layout effect: positions portal + reticle and renders lens pixels directly onto DOM refs
  // before first paint, with ZERO setState calls (immune to React #185 and first-frame blank canvases).
  const active = isEnabled && lens.mode !== "off";
  useLayoutEffect(() => {
    if (!active) return;
    const surface = surfaceRef.current;
    const portal = portalRef.current;
    const media = findMedia(surface);
    if (!surface || !portal || !media) return;

    const rect = media.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) {
      portal.style.visibility = "hidden";
      if (reticleRef.current) reticleRef.current.style.visibility = "hidden";
      return;
    }

    const surfRect = surface.getBoundingClientRect();
    const anchorX = rect.left + lens.u * rect.width;
    const anchorY = rect.top + lens.v * rect.height;
    const pinned = lens.mode === "pin" || lens.mode === "keyboard";
    const pos = placeLens(anchorX, anchorY, lensSize, pinned);

    portal.style.left = `${pos.left}px`;
    portal.style.top = `${pos.top}px`;
    portal.style.visibility = "visible";

    if (reticleRef.current) {
      reticleRef.current.style.left = `${anchorX - surfRect.left}px`;
      reticleRef.current.style.top = `${anchorY - surfRect.top}px`;
      reticleRef.current.style.visibility = "visible";
    }

    const activeReg = effectiveRegions[clamp(lens.regionIndex, 0, effectiveRegions.length - 1)];
    const outCanvas = canvasRef.current;
    const svgHost = svgHostRef.current;

    if (media instanceof SVGSVGElement) {
      if (outCanvas) outCanvas.style.display = "none";
      if (!svgHost) return;
      svgHost.style.display = "block";
      let clone = svgHost.firstElementChild as SVGSVGElement | null;
      const sig = `${contentKey ?? ""}:${regionsSig}:${Math.round(rect.width)}x${Math.round(rect.height)}:${media.childElementCount}:${media.innerHTML.length}`;
      if (!clone || svgHost.dataset.sig !== sig) {
        clone = media.cloneNode(true) as SVGSVGElement;
        clone.removeAttribute("id");
        clone.querySelectorAll("[id]").forEach((el) => el.removeAttribute("id"));
        // Strip explanatory callout elements marked non-magnifiable so they never appear inside the lens.
        clone.querySelectorAll('[data-mag-exclude="true"]').forEach((el) => el.remove());
        clone.setAttribute("aria-hidden", "true");
        clone.style.width = `${rect.width}px`;
        clone.style.height = `${rect.height}px`;
        clone.style.maxWidth = "none";
        clone.style.display = "block";
        clone.style.pointerEvents = "none";
        svgHost.innerHTML = "";
        svgHost.appendChild(clone);
        svgHost.dataset.sig = sig;
      }
      if (hasExplicitRegions) {
        const topPct = (activeReg.y * 100).toFixed(3);
        const rightPct = (Math.max(0, 1 - activeReg.x - activeReg.w) * 100).toFixed(3);
        const bottomPct = (Math.max(0, 1 - activeReg.y - activeReg.h) * 100).toFixed(3);
        const leftPct = (activeReg.x * 100).toFixed(3);
        clone.style.clipPath = `inset(${topPct}% ${rightPct}% ${bottomPct}% ${leftPct}%)`;
      } else {
        clone.style.clipPath = "";
      }
      const tx = lensSize / 2 - lens.u * rect.width * zoom;
      const ty = lensSize / 2 - lens.v * rect.height * zoom;
      clone.style.transformOrigin = "0 0";
      clone.style.transform = `translate(${tx.toFixed(2)}px, ${ty.toFixed(2)}px) scale(${zoom})`;
      return;
    }

    if (svgHost) svgHost.style.display = "none";
    if (!outCanvas) return;
    outCanvas.style.display = "block";

    const dpr = Math.min(3, window.devicePixelRatio || 1);
    const pxSize = Math.round(lensSize * dpr);
    if (outCanvas.width !== pxSize || outCanvas.height !== pxSize) {
      outCanvas.width = pxSize;
      outCanvas.height = pxSize;
    }
    const ctx = outCanvas.getContext("2d");
    if (!ctx) return;

    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#121316";
    ctx.fillRect(0, 0, pxSize, pxSize);

    let natW = 0;
    let natH = 0;
    if (media instanceof HTMLImageElement) {
      if (!media.complete || media.naturalWidth === 0) {
        ctx.restore();
        return;
      }
      natW = media.naturalWidth;
      natH = media.naturalHeight;
    } else if (media instanceof HTMLCanvasElement) {
      natW = media.width;
      natH = media.height;
      if (natW === 0 || natH === 0) {
        ctx.restore();
        return;
      }
    }

    // Nearest-neighbour rendering for bitmap exhibits preserves exact pixel values without blur.
    ctx.imageSmoothingEnabled = !(pixelated && media instanceof HTMLImageElement);

    const srcSpanCss = lensSize / zoom;
    const sw = srcSpanCss * (natW / rect.width);
    const sh = srcSpanCss * (natH / rect.height);
    const sx = lens.u * natW - sw / 2;
    const sy = lens.v * natH - sh / 2;

    // Strict region clipping: never sample surrounding explanatory text or empty margins even near region edges.
    const regLeft = activeReg.x * natW;
    const regTop = activeReg.y * natH;
    const regRight = (activeReg.x + activeReg.w) * natW;
    const regBottom = (activeReg.y + activeReg.h) * natH;

    const csx = Math.max(regLeft, sx);
    const csy = Math.max(regTop, sy);
    const cex = Math.min(regRight, sx + sw);
    const cey = Math.min(regBottom, sy + sh);
    if (cex > csx && cey > csy) {
      const dx = ((csx - sx) / sw) * pxSize;
      const dy = ((csy - sy) / sh) * pxSize;
      const dw = ((cex - csx) / sw) * pxSize;
      const dh = ((cey - csy) / sh) * pxSize;
      ctx.drawImage(media, csx, csy, cex - csx, cey - csy, dx, dy, dw, dh);
    }
    ctx.restore();
  }, [active, lens, lensSize, zoom, pixelated, contentKey, layoutTick, effectiveRegions, hasExplicitRegions, regionsSig]);

  function coordsFromPointer(event: ReactMouseEvent<HTMLDivElement>): { u: number; v: number; regionIndex: number } | null {
    const targetEl = event.target as Element | null;
    if (targetEl?.closest?.(".mag-bar") || targetEl?.closest?.('[data-mag-exclude="true"]')) {
      return null;
    }
    const media = findMedia(surfaceRef.current);
    if (!media) return null;
    const rect = media.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return null;
    if (
      event.clientX < rect.left ||
      event.clientX > rect.right ||
      event.clientY < rect.top ||
      event.clientY > rect.bottom
    ) {
      return null;
    }
    const u = clamp((event.clientX - rect.left) / rect.width, 0, 1);
    const v = clamp((event.clientY - rect.top) / rect.height, 0, 1);
    const regionIndex = findRegionAt(u, v, effectiveRegions);
    if (regionIndex < 0) return null;
    return { u, v, regionIndex };
  }

  function handleMouseMove(event: ReactMouseEvent<HTMLDivElement>) {
    if (!isEnabled) return;
    const pt = coordsFromPointer(event);
    const inside = pt !== null;
    setInRegion((old) => (old === inside ? old : inside));
    if (lens.mode === "pin" || lens.mode === "keyboard") return;
    if (!pt) {
      if (lens.mode === "hover") {
        clearHoverTimer();
        setLens(OFF);
      }
      return;
    }
    scheduleHoverLog();
    setLens((old) =>
      old.mode === "hover" &&
      old.regionIndex === pt.regionIndex &&
      Math.abs(old.u - pt.u) < 1e-4 &&
      Math.abs(old.v - pt.v) < 1e-4
        ? old
        : { mode: "hover", u: pt.u, v: pt.v, regionIndex: pt.regionIndex },
    );
  }

  function handleMouseLeave() {
    setInRegion(false);
    if (lens.mode === "hover") {
      clearHoverTimer();
      setLens(OFF);
    }
  }

  function handleClick(event: ReactMouseEvent<HTMLDivElement>) {
    if (!isEnabled || !allowPin) return;
    if ((event.target as Element | null)?.closest?.(".mag-bar")) return;
    const pt = coordsFromPointer(event);
    if (!pt) return;
    clearHoverTimer();
    if (lens.mode === "pin") {
      const dist = Math.hypot(pt.u - lens.u, pt.v - lens.v);
      if (pt.regionIndex === lens.regionIndex && dist < 0.04) {
        dismiss(false);
      } else {
        setLens({ mode: "pin", u: pt.u, v: pt.v, regionIndex: pt.regionIndex });
      }
    } else {
      recordFirstActivation("pin");
      setLens({ mode: "pin", u: pt.u, v: pt.v, regionIndex: pt.regionIndex });
    }
  }

  function toggleKeyboard() {
    if (!isEnabled) return;
    clearHoverTimer();
    if (lens.mode === "keyboard" || lens.mode === "pin") {
      dismiss(false);
    } else {
      const start = regionCenter(effectiveRegions[0]);
      recordFirstActivation("keyboard");
      setLens({ mode: "keyboard", u: start.u, v: start.v, regionIndex: 0 });
    }
  }

  function stepKeyboard(dx: number, dy: number) {
    setLens((old) => {
      const idx = clamp(old.regionIndex, 0, effectiveRegions.length - 1);
      const reg = effectiveRegions[idx];
      const nextU = old.u + dx;
      const nextV = old.v + dy;
      const clamped = clampToRect(nextU, nextV, reg);
      const hitEdge =
        (dx < 0 && old.u <= reg.x + 1e-4) ||
        (dx > 0 && old.u >= reg.x + reg.w - 1e-4) ||
        (dy < 0 && old.v <= reg.y + 1e-4) ||
        (dy > 0 && old.v >= reg.y + reg.h - 1e-4);
      if (hitEdge && effectiveRegions.length > 1) {
        const jump = findAdjacentRegion(idx, dx, dy, old.u, old.v, effectiveRegions);
        if (jump) {
          return { ...old, regionIndex: jump.regionIndex, u: jump.u, v: jump.v };
        }
      }
      return { ...old, regionIndex: idx, u: clamped.u, v: clamped.v };
    });
  }

  function handleKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    if (lens.mode !== "keyboard" && lens.mode !== "pin") return;
    const step = event.shiftKey ? 0.02 : 0.06;
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      stepKeyboard(-step, 0);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      stepKeyboard(step, 0);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      stepKeyboard(0, -step);
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      stepKeyboard(0, step);
    } else if ((event.key === "]" || event.key === "PageDown") && effectiveRegions.length > 1) {
      event.preventDefault();
      setLens((old) => {
        const nextIdx = (old.regionIndex + 1) % effectiveRegions.length;
        const c = regionCenter(effectiveRegions[nextIdx]);
        return { ...old, regionIndex: nextIdx, u: c.u, v: c.v };
      });
    } else if ((event.key === "[" || event.key === "PageUp") && effectiveRegions.length > 1) {
      event.preventDefault();
      setLens((old) => {
        const nextIdx = (old.regionIndex - 1 + effectiveRegions.length) % effectiveRegions.length;
        const c = regionCenter(effectiveRegions[nextIdx]);
        return { ...old, regionIndex: nextIdx, u: c.u, v: c.v };
      });
    } else if (event.key === "Home") {
      event.preventDefault();
      setLens((old) => {
        const reg = effectiveRegions[clamp(old.regionIndex, 0, effectiveRegions.length - 1)];
        const c = regionCenter(reg);
        return { ...old, u: c.u, v: c.v };
      });
    } else if (event.key === "Escape") {
      event.preventDefault();
      dismiss(true);
    }
  }

  if (!isEnabled) {
    return <>{children}</>;
  }

  const pinned = lens.mode === "pin" || lens.mode === "keyboard";
  const activeReg = effectiveRegions[clamp(lens.regionIndex, 0, effectiveRegions.length - 1)];
  const multiRegion = effectiveRegions.length > 1;
  const pinLabel = activeReg.label
    ? `${lens.mode === "keyboard" ? "Arrows" : "Pinned"} · ${activeReg.label}`
    : lens.mode === "keyboard"
      ? "Arrows move"
      : "Pinned";

  return (
    <div
      ref={surfaceRef}
      className={`mag-surface${active ? " mag-active" : ""}${pinned ? " mag-pinned" : ""}${allowPin ? " mag-pinnable" : ""}${inRegion ? " mag-in-region" : ""}${className ? ` ${className}` : ""}`}
      data-in-region={inRegion ? "true" : "false"}
      data-mag-regions={hasExplicitRegions ? String(effectiveRegions.length) : "full"}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      onClick={handleClick}
      onKeyDown={handleKeyDown}
    >
      {children}

      {active && (
        <span
          ref={reticleRef}
          className={`mag-reticle${pinned ? " pinned" : ""}`}
          style={{ visibility: "hidden" }}
          aria-hidden="true"
        />
      )}

      {showAffordance && (
        <div className="mag-bar">
          <button
            ref={toggleRef}
            type="button"
            className={`mag-toggle${pinned ? " on" : ""}`}
            aria-pressed={pinned}
            aria-label={pinned ? `Close ${zoom}x magnifier on ${label}` : `Inspect ${label} at ${zoom}x magnification`}
            onClick={(event) => {
              event.stopPropagation();
              toggleKeyboard();
            }}
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="11" cy="11" r="7" />
              <path d="m20 20-3.5-3.5" />
            </svg>
            <span>{pinned ? "Close zoom" : `${zoom}× zoom`}</span>
          </button>
          <span className="mag-hint" aria-live="polite">
            {lens.mode === "keyboard"
              ? multiRegion
                ? "Arrows move · [ ] switch region · Esc closes"
                : "Arrow keys move · Esc closes"
              : lens.mode === "pin"
                ? "Pinned · click to move · Esc closes"
                : allowPin
                  ? "Hover visual to magnify · click to pin"
                  : "Hover visual to magnify"}
          </span>
        </div>
      )}

      {active && typeof document !== "undefined" && createPortal(
        <div
          ref={portalRef}
          className={`mag-portal${pinned ? " pinned" : ""}`}
          style={{ left: "-9999px", top: "-9999px", width: `${lensSize}px`, visibility: "hidden" }}
          role={pinned ? "region" : undefined}
          aria-label={pinned ? `Magnified view (${zoom}x)` : undefined}
        >
          <div className="mag-lens" style={{ width: `${lensSize}px`, height: `${lensSize}px` }}>
            <canvas
              ref={canvasRef}
              className="mag-canvas"
              style={{
                display: "none",
                imageRendering: pixelated ? "pixelated" : "auto",
              }}
            />
            <div
              ref={svgHostRef}
              className="mag-svg-host"
              style={{ display: "none" }}
            />
            <svg className="mag-crosshair" viewBox="0 0 100 100" aria-hidden="true">
              <line x1="50" y1="34" x2="50" y2="43" />
              <line x1="50" y1="57" x2="50" y2="66" />
              <line x1="34" y1="50" x2="43" y2="50" />
              <line x1="57" y1="50" x2="66" y2="50" />
            </svg>
            <span className="mag-badge" aria-hidden="true">{zoom}×</span>
          </div>
          {pinned && (
            <div className="mag-pin-bar">
              <span>{pinLabel}</span>
              <button
                type="button"
                className="mag-close"
                aria-label="Dismiss magnifier"
                onClick={() => dismiss(lens.mode === "keyboard")}
              >
                Esc ×
              </button>
            </div>
          )}
        </div>,
        document.body,
      )}
    </div>
  );
}
