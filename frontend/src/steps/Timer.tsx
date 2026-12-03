// Countdown for timed steps. The server sends the remaining time with every state, so after a
// page refresh the countdown continues from the original start time.

import { useEffect, useRef, useState } from "react";

const TICK_MS = 250;
const WARNING_MS = 30_000;

/** Milliseconds left, updated 4 times per second. Calls `onZero` once when it reaches 0. */
export function useCountdown(initialRemainingMs: number, onZero: () => void): number {
  const deadline = useRef(performance.now() + initialRemainingMs);
  const [remainingMs, setRemainingMs] = useState(initialRemainingMs);
  const onZeroRef = useRef(onZero);
  onZeroRef.current = onZero;

  useEffect(() => {
    let fired = false;
    const tick = () => {
      const left = Math.max(0, deadline.current - performance.now());
      setRemainingMs(left);
      if (left === 0 && !fired) {
        fired = true;
        onZeroRef.current();
      }
    };
    tick();
    const interval = window.setInterval(tick, TICK_MS);
    return () => window.clearInterval(interval);
  }, []);

  return remainingMs;
}

export function formatTime(ms: number): string {
  const totalSeconds = Math.ceil(ms / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

/** `warn`: turn red in the last 30 s (not wanted for the break). */
export function Timer({ remainingMs, label, warn = true }: { remainingMs: number; label: string; warn?: boolean }) {
  return (
    <div className={warn && remainingMs <= WARNING_MS ? "timer warning" : "timer"} role="timer">
      <span className="timer-label">{label}</span>
      <span className="timer-time">{formatTime(remainingMs)}</span>
    </div>
  );
}
