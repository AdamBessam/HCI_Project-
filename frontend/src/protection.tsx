// Screenshot and copy protection (SPEC §4.1). A web page CANNOT block screenshots (PrintScreen, Snipping Tool,
// a phone camera): these measures deter, detect and log, and above all keep the hints and solutions from being
// copied into the post-test. They are the same in all three versions, so they are not a difference between
// conditions. Everything is logged with logger.log(); the server counts the events (backend/metrics.py).
//
//   useWindowActive     every step: logs focus_lost / focus_back (with the time away)
//   copyBlockers        problem screens: no copy, cut, drag or right-click menu, except in the participant's own
//                       inputs (the blanks and the chat box); logs copy_attempt
//   usePrintScreen      problem screens: PrintScreen hides the content for 2 s and empties the clipboard
//   useFullscreen       problem screens: watches full screen (the consent button turns it on)
//   Watermark           the participant code, very faint, over the problem and the tutor
// Paste and drop are blocked in the blanks themselves (CodeWithBlanks.tsx, paste_blocked).

import { useCallback, useEffect, useRef, useState, type SyntheticEvent } from "react";
import type { EventLogger } from "./events";

const SCREENSHOT_HIDE_MS = 2000;

/**
 * Is this window active? false from the moment the participant switches to another window or tab (`blur`, or the
 * page is hidden) until the window gets the focus back. Logs focus_lost {reason} and focus_back {away_ms}; both
 * are logged on the step where the window was lost, so the time away counts for that step.
 */
export function useWindowActive(logger: EventLogger, stepIndex: number | null): boolean {
  const [active, setActive] = useState(true);
  const stepRef = useRef(stepIndex);
  stepRef.current = stepIndex;

  useEffect(() => {
    let lostAt: number | null = null; // performance.now() when the window was lost
    let lostStep: number | null = null;
    const lose = (reason: "blur" | "hidden") => {
      if (lostAt !== null) return;
      lostAt = performance.now();
      lostStep = stepRef.current;
      logger.log("focus_lost", lostStep, { reason });
      setActive(false);
    };
    const comeBack = () => {
      if (lostAt === null) return;
      logger.log("focus_back", lostStep, { away_ms: Math.round(performance.now() - lostAt) });
      lostAt = null;
      setActive(true);
    };
    const onBlur = (event: FocusEvent) => event.target === window && lose("blur");
    const onFocus = (event: FocusEvent) => event.target === window && comeBack();
    const onVisibilityChange = () => {
      if (document.hidden) lose("hidden");
      else if (document.hasFocus()) comeBack();
    };
    window.addEventListener("blur", onBlur);
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      window.removeEventListener("blur", onBlur);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [logger]);

  return active;
}

function isEditable(target: EventTarget): boolean {
  return target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement;
}

/**
 * Event handlers for the problem screen: copy, cut, drag and the right-click menu do nothing, except in the
 * participant's own inputs, and each try is logged as copy_attempt {action, area}. `area` comes from the closest
 * data-area attribute ("problem", "hints" or "chat"). Text selection is turned off in CSS (.protected).
 */
export function copyBlockers(logger: EventLogger, stepIndex: number) {
  const block = (action: string) => (event: SyntheticEvent) => {
    if (isEditable(event.target)) return;
    event.preventDefault();
    const area = event.target instanceof Element ? event.target.closest("[data-area]")?.getAttribute("data-area") : null;
    logger.log("copy_attempt", stepIndex, { action, area: area ?? "other" });
  };
  return { onCopy: block("copy"), onCut: block("cut"), onContextMenu: block("context_menu"), onDragStart: block("drag") };
}

/** [true for `durationMs` after show() was called, show]. Calling show() again starts the time again. */
export function useTemporaryFlag(durationMs: number): [boolean, () => void] {
  const [on, setOn] = useState(false);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const show = useCallback(() => {
    setOn(true);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setOn(false), durationMs);
  }, [durationMs]);
  return [on, show];
}

/**
 * PrintScreen (keyup: Windows does not always send keydown): logs screenshot_key, returns true for 2 seconds so the
 * screen hides the content, and tries to empty the clipboard. That often fails (the browser may refuse, and over
 * the local network the page has no clipboard access at all); failures are ignored.
 */
export function usePrintScreen(logger: EventLogger, stepIndex: number): boolean {
  const [hidden, hide] = useTemporaryFlag(SCREENSHOT_HIDE_MS);
  useEffect(() => {
    const onKeyUp = (event: KeyboardEvent) => {
      if (event.key !== "PrintScreen") return;
      logger.log("screenshot_key", stepIndex);
      hide();
      try {
        navigator.clipboard?.writeText("").catch(() => {});
      } catch {
        // no clipboard access: nothing to do
      }
    };
    window.addEventListener("keyup", onKeyUp);
    return () => window.removeEventListener("keyup", onKeyUp);
  }, [logger, stepIndex, hide]);
  return hidden;
}

/** Ask for full screen. Needs a click (the browser refuses otherwise); a refusal is ignored. */
export function requestFullscreen(): void {
  if (document.fullscreenEnabled && !document.fullscreenElement) {
    document.documentElement.requestFullscreen().catch(() => {});
  }
}

function isFullscreen(): boolean {
  return !document.fullscreenEnabled || document.fullscreenElement !== null; // no full screen API: never nag
}

/**
 * Is the page in full screen? Leaving it logs fullscreen_exit. The screen shows a banner (never a blocker) while
 * this is false, also when full screen was never entered (e.g. after a page refresh, which leaves full screen).
 */
export function useFullscreen(logger: EventLogger, stepIndex: number): boolean {
  const [fullscreen, setFullscreen] = useState(isFullscreen);
  useEffect(() => {
    const onChange = () => {
      const now = isFullscreen();
      setFullscreen(now);
      if (!now) logger.log("fullscreen_exit", stepIndex);
    };
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, [logger, stepIndex]);
  return fullscreen;
}

/** The participant code repeated diagonally, very faint, so that a leaked screenshot can be traced to a session. */
export function Watermark({ code }: { code: string }) {
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="260" height="170">` +
    `<text x="130" y="93" text-anchor="middle" transform="rotate(-25 130 85)" ` +
    // White: the theme is dark. Its faintness is set by .watermark's opacity in styles.css.
    `font-family="sans-serif" font-size="22" fill="#fff">${code}</text></svg>`;
  const image = `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
  return <div className="watermark" aria-hidden="true" style={{ backgroundImage: image }} />;
}
