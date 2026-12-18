// Motion preference and the timeline behind every animated scene.
//
// Reduced motion comes from the operating system or from the "Reduce motion" switch in Session help. With it, no scene
// moves by itself: lessons show their result and can be stepped through as stills (MotionRecord "static").
// Nothing ever waits for an animation: every timeline can be stepped, finished at once or replayed.

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

const STORAGE_KEY = "hci-reduce-motion";

interface MotionSetting {
  reduced: boolean;
  setReduced: (value: boolean) => void;
}

const MotionContext = createContext<MotionSetting>({ reduced: false, setReduced: () => undefined });

function systemPrefersReduced() {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

export function MotionProvider({ children }: { children: ReactNode }) {
  const [choice, setChoice] = useState<boolean | null>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      return saved === null ? null : saved === "true";
    } catch {
      return null;
    }
  });
  const [system, setSystem] = useState(systemPrefersReduced);
  useEffect(() => {
    const query = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!query) return;
    const update = () => setSystem(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  const reduced = choice ?? system;
  useEffect(() => {
    document.documentElement.classList.toggle("reduce-motion", reduced);
  }, [reduced]);
  const setReduced = useCallback((value: boolean) => {
    setChoice(value);
    try {
      localStorage.setItem(STORAGE_KEY, String(value));
    } catch {
      // The choice still holds for this page.
    }
  }, []);
  return <MotionContext.Provider value={{ reduced, setReduced }}>{children}</MotionContext.Provider>;
}

export const useMotion = () => useContext(MotionContext);

export interface Timeline {
  t: number; // progress, from 0 to `end`
  end: number;
  playing: boolean;
  atStart: boolean;
  atEnd: boolean;
  play: () => void; // from the start if at the end
  pause: () => void;
  step: () => void; // one discrete step forward, as a still
  replay: () => void;
  finish: () => void; // jump to the result
  reset: () => void;
}

interface TimelineOptions {
  end: number; // e.g. number of cells, or input turns
  speed: number; // units per second
  stepSize?: number;
  autoPlay?: boolean; // ignored with reduced motion
  startAtEnd?: boolean; // show the result first (the reference drawer)
  reduced: boolean;
  /** Called when the timeline reaches the end by playing (not by finish()). */
  onPlayedThrough?: () => void;
}

export function useTimeline({ end, speed, stepSize = 1, autoPlay = false, startAtEnd = false, reduced, onPlayedThrough }: TimelineOptions): Timeline {
  // With reduced motion the result is shown first; Step starts the stills from the beginning.
  const [t, setT] = useState(() => (reduced || startAtEnd ? end : 0));
  const [playing, setPlaying] = useState(() => autoPlay && !reduced);
  const frame = useRef<number | null>(null);
  const last = useRef<number | null>(null);
  const current = useRef(t);
  current.current = t; // the updater below runs later, so the frame loop reads this instead
  const done = useRef(onPlayedThrough);
  done.current = onPlayedThrough;

  useEffect(() => {
    if (!playing) return;
    const tick = (now: number) => {
      const previous = last.current ?? now;
      last.current = now;
      const next = Math.min(end, current.current + ((now - previous) / 1000) * speed);
      current.current = next;
      setT(next);
      if (next >= end) {
        setPlaying(false);
        last.current = null;
        done.current?.();
        return;
      }
      frame.current = requestAnimationFrame(tick);
    };
    frame.current = requestAnimationFrame(tick);
    return () => {
      if (frame.current !== null) cancelAnimationFrame(frame.current);
      last.current = null;
    };
  }, [playing, end, speed]);

  const play = useCallback(() => {
    if (reduced) return;
    setT((value) => (value >= end ? 0 : value));
    setPlaying(true);
  }, [reduced, end]);
  const pause = useCallback(() => setPlaying(false), []);
  const step = useCallback(() => {
    setPlaying(false);
    setT((value) => (value >= end ? 0 : Math.min(end, Math.floor(value / stepSize + 1e-6) * stepSize + stepSize)));
  }, [end, stepSize]);
  const replay = useCallback(() => {
    setT(0);
    setPlaying(!reduced);
  }, [reduced]);
  const finish = useCallback(() => {
    setPlaying(false);
    setT(end);
  }, [end]);
  const reset = useCallback(() => {
    setPlaying(false);
    setT(0);
  }, []);

  return { t, end, playing, atStart: t <= 0, atEnd: t >= end, play, pause, step, replay, finish, reset };
}

/** The buttons under an animated scene. Every control is a real button with a name, usable from the keyboard. */
export function PlayerControls({ timeline, stepLabel = "Step", children }: {
  timeline: Timeline;
  stepLabel?: string;
  children?: ReactNode;
}) {
  const { reduced } = useMotion();
  const { playing, atEnd, atStart } = timeline;
  return (
    <div className="player" role="group" aria-label="Animation controls">
      {!reduced && (playing
        ? <button type="button" className="player-button" onClick={timeline.pause}><PlayerIcon kind="pause" />Pause</button>
        : <button type="button" className="player-button" onClick={atEnd ? timeline.replay : timeline.play}>
          <PlayerIcon kind={atEnd ? "replay" : "play"} />{atEnd ? "Replay" : atStart ? "Play" : "Resume"}
        </button>)}
      <button type="button" className="player-button" onClick={timeline.step}>
        <PlayerIcon kind="step" />{atEnd ? "Step from the start" : stepLabel}
      </button>
      {!atEnd && <button type="button" className="player-button quiet" onClick={timeline.finish}>Show the result</button>}
      {children}
    </div>
  );
}

export function PlayerIcon({ kind }: { kind: "play" | "pause" | "replay" | "step" }) {
  const paths = {
    play: "M8 5.5v13l10-6.5-10-6.5Z",
    pause: "M8 5h3v14H8zM13 5h3v14h-3z",
    replay: "M4 12a8 8 0 1 0 2.4-5.7M4 4v4h4",
    step: "M6 6v12M10 6l8 6-8 6V6Z",
  };
  return (
    <svg className="icon" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" fill={kind === "replay" ? "none" : "currentColor"}
      stroke={kind === "replay" ? "currentColor" : "none"} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d={paths[kind]} />
    </svg>
  );
}
