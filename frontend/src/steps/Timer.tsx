// The countdown of timed steps (SPEC §3.2). The server sends the remaining time with every state, so after a
// page refresh the countdown continues from the original start time. ParticipantApp runs ONE countdown for the
// current step and shows it in the header; the problem screen submits when it reaches 0.

import { useEffect, useMemo, useRef, useState } from "react";
import { Icon } from "../icons";
import type { UiTexts } from "../types";

const TICK_MS = 250;
const WARNING_S = 30; // amber below 30 s
const DANGER_S = 10; // red below 10 s

/**
 * Milliseconds left on the current step, updated 4 times per second; null for an untimed step.
 * It starts again from the server's remaining time each time `stepKey` changes (a new step).
 */
export function useStepCountdown(stepKey: number | null, initialRemainingMs: number | null): number | null {
  const deadline = useMemo(() => (initialRemainingMs === null ? null : performance.now() + initialRemainingMs), [stepKey, initialRemainingMs]);
  const [now, setNow] = useState(() => performance.now());

  useEffect(() => {
    if (deadline === null) return;
    setNow(performance.now());
    const interval = window.setInterval(() => setNow(performance.now()), TICK_MS);
    return () => window.clearInterval(interval);
  }, [deadline]);

  if (deadline === null || initialRemainingMs === null) return null;
  return Math.max(0, Math.min(initialRemainingMs, deadline - now));
}

/** Seconds shown on the timer: rounded up, so it never shows 00:00 while time is left. */
function shownSeconds(ms: number): number {
  return Math.ceil(ms / 1000);
}

/** 125 000 ms -> "02:05" */
export function formatTime(ms: number): string {
  const seconds = shownSeconds(ms);
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}

/** A sentence for screen readers when the timer goes below 1 minute and below 10 seconds (once each). */
function useAnnouncement(remainingMs: number, enabled: boolean, texts: UiTexts): string {
  const previous = useRef(shownSeconds(remainingMs));
  const [announcement, setAnnouncement] = useState("");
  const seconds = shownSeconds(remainingMs);

  useEffect(() => {
    const before = previous.current;
    previous.current = seconds;
    if (!enabled) return;
    if (before > 60 && seconds <= 60) setAnnouncement(texts.timer_one_minute);
    else if (before > DANGER_S && seconds <= DANGER_S) setAnnouncement(texts.timer_ten_seconds);
  }, [seconds, enabled, texts]);

  return announcement;
}

interface TimerProps {
  remainingMs: number;
  texts: UiTexts;
  warn?: boolean; // amber / red and announcements; not wanted for the break, which has no deadline
  announce?: boolean; // false for a second copy of the timer (the protection cover), so it is announced once
  total?: number | null; // the step's full time, for the ring
}

/** mm:ss with a label that also says the state (neutral, below 30 s, below 10 s): never colour alone. */
export function Timer({ remainingMs, texts, warn = true, announce = true, total = null }: TimerProps) {
  const seconds = shownSeconds(remainingMs);
  const level = !warn ? "normal" : seconds < DANGER_S ? "danger" : seconds < WARNING_S ? "warning" : "normal";
  const label = level === "danger" ? texts.timer_danger : level === "warning" ? texts.timer_warning : texts.time_left;
  const announcement = useAnnouncement(remainingMs, warn && announce, texts);
  const share = total ? Math.max(0, Math.min(1, remainingMs / total)) : null;

  return (
    <>
      <div className={`timer ${level}`} role="timer" aria-label={`${label}: ${formatTime(remainingMs)}`}>
        {share !== null ? (
          <svg className="timer-ring" width="18" height="18" viewBox="0 0 20 20" aria-hidden="true">
            <circle cx="10" cy="10" r="8" className="track" />
            <circle cx="10" cy="10" r="8" className="value" pathLength={1} strokeDasharray={`${share} 1`} transform="rotate(-90 10 10)" />
          </svg>
        ) : <Icon name={level === "normal" ? "clock" : "alert"} />}
        <span className="timer-label">{label}</span>
        <span className="timer-time">{formatTime(remainingMs)}</span>
      </div>
      <span className="sr-only" aria-live="assertive">
        {announcement}
      </span>
    </>
  );
}
