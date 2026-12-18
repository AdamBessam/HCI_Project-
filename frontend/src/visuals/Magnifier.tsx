// Interactive 3x viewing magnifier for photographs, pixel grids, contour maps, elevation profiles, and 3D terrain.
//
// Pure viewing aid: magnifies only what is already rendered in the DOM (original natural resolution for bitmaps
// with nearest-neighbour crispness; native vector scaling for SVGs; DPR canvas sampling for 3D relief).
// Never computes brightness values, never reveals hidden data, and never pauses or resets any timer.

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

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
  /** Disable magnification (e.g. over interactive comparison sliders or tiny inset overlays). */
  enabled?: boolean;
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
}

const OFF: LensState = { mode: "off", u: 0.5, v: 0.5 };
const MIN_HOVER_LOG_MS = 350;

function clamp(value: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, value));
}

function findMedia(root: HTMLElement | null): HTMLImageElement | HTMLCanvasElement | SVGSVGElement | null {
  if (!root) return null;
  return root.querySelector("img, canvas, svg");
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
  className = "",
  contentKey,
  label = "diagram",
}: MagnifierProps) {
  const { onUse, questionIndex = null } = useContext(MagnifierContext);
  const surfaceRef = useRef<HTMLDivElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const svgHostRef = useRef<HTMLDivElement>(null);
  const [lens, setLens] = useState<LensState>(OFF);
  const [box, setBox] = useState<{ left: number; top: number } | null>(null);
  const [mediaKind, setMediaKind] = useState<"raster" | "svg">("raster");
  const [layoutTick, setLayoutTick] = useState(0);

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
      setBox((old) => (old === null ? old : null));
      if (returnFocus) {
        toggleRef.current?.focus({ preventScroll: true });
      }
    },
    [clearHoverTimer],
  );

  useEffect(() => () => clearHoverTimer(), [clearHoverTimer]);
  useEffect(() => {
    if (!enabled) dismiss(false);
  }, [enabled, dismiss]);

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

  // Listen to scroll/resize and async image loads while active without calling setState recursively.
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

  // Phase 1: compute lens viewport box & media kind (guarded so unchanged coordinates never re-trigger state).
  useLayoutEffect(() => {
    if (lens.mode === "off") {
      setBox((old) => (old === null ? old : null));
      return;
    }
    const media = findMedia(surfaceRef.current);
    if (!media) return;
    const rect = media.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return;

    const anchorX = rect.left + lens.u * rect.width;
    const anchorY = rect.top + lens.v * rect.height;
    const pinned = lens.mode === "pin" || lens.mode === "keyboard";
    const nextPos = placeLens(anchorX, anchorY, lensSize, pinned);
    setBox((old) => (old && old.left === nextPos.left && old.top === nextPos.top ? old : nextPos));
    const nextKind: "raster" | "svg" = media instanceof SVGSVGElement ? "svg" : "raster";
    setMediaKind((old) => (old === nextKind ? old : nextKind));
  }, [lens, lensSize, layoutTick]);

  // Phase 2: draw into the mounted portal canvas/SVG host (runs immediately on first portal mount too!).
  const portalMounted = lens.mode !== "off" && box !== null;
  useLayoutEffect(() => {
    if (!portalMounted) return;
    const media = findMedia(surfaceRef.current);
    if (!media) return;
    const rect = media.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return;

    if (media instanceof SVGSVGElement) {
      const host = svgHostRef.current;
      if (!host) return;
      let clone = host.firstElementChild as SVGSVGElement | null;
      const sig = `${contentKey ?? ""}:${Math.round(rect.width)}x${Math.round(rect.height)}:${media.childElementCount}:${media.innerHTML.length}`;
      if (!clone || host.dataset.sig !== sig) {
        clone = media.cloneNode(true) as SVGSVGElement;
        clone.removeAttribute("id");
        clone.querySelectorAll("[id]").forEach((el) => el.removeAttribute("id"));
        clone.setAttribute("aria-hidden", "true");
        clone.style.width = `${rect.width}px`;
        clone.style.height = `${rect.height}px`;
        clone.style.maxWidth = "none";
        clone.style.display = "block";
        clone.style.pointerEvents = "none";
        host.innerHTML = "";
        host.appendChild(clone);
        host.dataset.sig = sig;
      }
      const tx = lensSize / 2 - lens.u * rect.width * zoom;
      const ty = lensSize / 2 - lens.v * rect.height * zoom;
      clone.style.transformOrigin = "0 0";
      clone.style.transform = `translate(${tx.toFixed(2)}px, ${ty.toFixed(2)}px) scale(${zoom})`;
      return;
    }

    const out = canvasRef.current;
    if (!out) return;
    const dpr = Math.min(3, window.devicePixelRatio || 1);
    const pxSize = Math.round(lensSize * dpr);
    if (out.width !== pxSize || out.height !== pxSize) {
      out.width = pxSize;
      out.height = pxSize;
    }
    const ctx = out.getContext("2d");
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

    // Boundary-safe clipping: never stretch or distort edge pixels near the 4 borders.
    const csx = Math.max(0, sx);
    const csy = Math.max(0, sy);
    const cex = Math.min(natW, sx + sw);
    const cey = Math.min(natH, sy + sh);
    if (cex > csx && cey > csy) {
      const dx = ((csx - sx) / sw) * pxSize;
      const dy = ((csy - sy) / sh) * pxSize;
      const dw = ((cex - csx) / sw) * pxSize;
      const dh = ((cey - csy) / sh) * pxSize;
      ctx.drawImage(media, csx, csy, cex - csx, cey - csy, dx, dy, dw, dh);
    }
    ctx.restore();
  }, [portalMounted, mediaKind, lens, lensSize, zoom, pixelated, contentKey, layoutTick]);

  function coordsFromPointer(event: ReactMouseEvent<HTMLDivElement>): { u: number; v: number } | null {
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
    return {
      u: clamp((event.clientX - rect.left) / rect.width, 0, 1),
      v: clamp((event.clientY - rect.top) / rect.height, 0, 1),
    };
  }

  function handleMouseMove(event: ReactMouseEvent<HTMLDivElement>) {
    if (!enabled) return;
    if (lens.mode === "pin" || lens.mode === "keyboard") return;
    const pt = coordsFromPointer(event);
    if (!pt) {
      if (lens.mode === "hover") {
        clearHoverTimer();
        setLens(OFF);
      }
      return;
    }
    scheduleHoverLog();
    setLens((old) =>
      old.mode === "hover" && Math.abs(old.u - pt.u) < 1e-4 && Math.abs(old.v - pt.v) < 1e-4
        ? old
        : { mode: "hover", u: pt.u, v: pt.v },
    );
  }

  function handleMouseLeave() {
    if (lens.mode === "hover") {
      clearHoverTimer();
      setLens(OFF);
    }
  }

  function handleClick(event: ReactMouseEvent<HTMLDivElement>) {
    if (!enabled || !allowPin) return;
    if ((event.target as HTMLElement)?.closest(".mag-toggle")) return;
    const pt = coordsFromPointer(event);
    if (!pt) return;
    clearHoverTimer();
    if (lens.mode === "pin") {
      const dist = Math.hypot(pt.u - lens.u, pt.v - lens.v);
      if (dist < 0.04) {
        dismiss(false);
      } else {
        setLens({ mode: "pin", u: pt.u, v: pt.v });
      }
    } else {
      recordFirstActivation("pin");
      setLens({ mode: "pin", u: pt.u, v: pt.v });
    }
  }

  function toggleKeyboard() {
    if (!enabled) return;
    clearHoverTimer();
    if (lens.mode === "keyboard" || lens.mode === "pin") {
      dismiss(false);
    } else {
      recordFirstActivation("keyboard");
      setLens({ mode: "keyboard", u: 0.5, v: 0.5 });
    }
  }

  function handleKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    if (lens.mode !== "keyboard" && lens.mode !== "pin") return;
    const step = event.shiftKey ? 0.02 : 0.06;
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      setLens((old) => ({ ...old, u: clamp(old.u - step, 0, 1) }));
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      setLens((old) => ({ ...old, u: clamp(old.u + step, 0, 1) }));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setLens((old) => ({ ...old, v: clamp(old.v - step, 0, 1) }));
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      setLens((old) => ({ ...old, v: clamp(old.v + step, 0, 1) }));
    } else if (event.key === "Home") {
      event.preventDefault();
      setLens((old) => ({ ...old, u: 0.5, v: 0.5 }));
    } else if (event.key === "Escape") {
      event.preventDefault();
      dismiss(true);
    }
  }

  if (!enabled) {
    return <>{children}</>;
  }

  const active = lens.mode !== "off";
  const pinned = lens.mode === "pin" || lens.mode === "keyboard";
  const media = surfaceRef.current ? findMedia(surfaceRef.current) : null;
  const surfRect = surfaceRef.current?.getBoundingClientRect();
  const mediaRect = media?.getBoundingClientRect();
  const ringStyle =
    active && surfRect && mediaRect
      ? {
          left: `${mediaRect.left - surfRect.left + lens.u * mediaRect.width}px`,
          top: `${mediaRect.top - surfRect.top + lens.v * mediaRect.height}px`,
        }
      : null;

  return (
    <div
      ref={surfaceRef}
      className={`mag-surface${active ? " mag-active" : ""}${pinned ? " mag-pinned" : ""}${allowPin ? " mag-pinnable" : ""}${className ? ` ${className}` : ""}`}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      onClick={handleClick}
      onKeyDown={handleKeyDown}
    >
      {children}

      {ringStyle && (
        <span className={`mag-reticle${pinned ? " pinned" : ""}`} style={ringStyle} aria-hidden="true" />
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
              ? "Arrow keys move · Esc closes"
              : lens.mode === "pin"
                ? "Pinned · click to move · Esc closes"
                : allowPin
                  ? "Hover to magnify · click to pin"
                  : "Hover to magnify"}
          </span>
        </div>
      )}

      {portalMounted && box && typeof document !== "undefined" && createPortal(
        <div
          className={`mag-portal${pinned ? " pinned" : ""}`}
          style={{ left: `${box.left}px`, top: `${box.top}px`, width: `${lensSize}px` }}
          role={pinned ? "region" : undefined}
          aria-label={pinned ? `Magnified view (${zoom}x)` : undefined}
        >
          <div className="mag-lens" style={{ width: `${lensSize}px`, height: `${lensSize}px` }}>
            <canvas
              ref={canvasRef}
              className="mag-canvas"
              style={{
                display: mediaKind === "raster" ? "block" : "none",
                imageRendering: pixelated ? "pixelated" : "auto",
              }}
            />
            <div
              ref={svgHostRef}
              className="mag-svg-host"
              style={{ display: mediaKind === "svg" ? "block" : "none" }}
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
              <span>{lens.mode === "keyboard" ? "Arrows move" : "Pinned"}</span>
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
