// The "AI Tutor" hint panel shown next to system and learner training problems (SPEC §6.1).
// The hints are identical in both versions; only WHO decides which level is shown changes:
//   system        one button -> shows the next level, 1 -> 2 -> 3 -> 4, disabled after level 4.
//                 After levels 1-3 the button is LOCKED ("Try this hint first") until the participant
//                 changes a blank and clicks Run, or the countdown ends (SPEC §6.1.1).
//   learner       four buttons, any level in any order, never locked
// (Version 1, answer_first, is the chatbot: ChatPanel.tsx.)
// The server enforces these rules and logs every click (help_requested); the lock shown here is the
// server's (from the state, the help response or the Run response), so a refresh restores it.
// All buttons look the same on purpose: the layout must not push towards one level.

import { useEffect, useMemo, useRef, useState } from "react";
import { HttpError, lockFromError, requestHelp } from "../api";
import type { HintLock, RevealedHint, TutorState, TutorTexts } from "../types";

const LEVELS = [1, 2, 3, 4];
const FULL_SOLUTION = 4;
const TICK_MS = 250; // countdown refresh while locked
const HIGHLIGHT_MS = 1500; // the button's short highlight when it unlocks

interface Props {
  token: string;
  stepIndex: number;
  tutor: TutorState; // mode + hints already shown (restored after a refresh)
  lock: HintLock | null; // system mode: the server's lock (null = not locked)
  onLockChange: (lock: HintLock | null) => void;
  answers: string[]; // the current blanks: sent with each request (a later Run that changes them is an attempt)
  texts: TutorTexts;
  errorText: string;
  disabled: boolean; // true once the problem is being submitted
}

export default function TutorPanel(props: Props) {
  const { token, stepIndex, tutor, lock, onLockChange, answers, texts, errorText, disabled } = props;
  const [revealed, setRevealed] = useState<RevealedHint[]>(tutor.revealed);
  const [asking, setAsking] = useState(false);
  const [failed, setFailed] = useState(false);
  const countdown = useLockCountdown(lock, answers);
  const { justUnlocked, announcement } = useUnlockSignal(countdown.locked, texts.unlocked);

  const shown = new Set(revealed.map((hint) => hint.level));
  const busy = disabled || asking;

  async function ask(level: number) {
    setAsking(true);
    setFailed(false);
    try {
      const result = await requestHelp(token, stepIndex, level, answers);
      setRevealed(result.revealed);
      onLockChange(result.lock);
    } catch (error) {
      const serverLock = lockFromError(error);
      if (serverLock) onLockChange(serverLock); // still locked on the server: show its countdown
      // Other 409: this problem is already over (e.g. the timer just submitted it). The next screen is coming.
      else if (!(error instanceof HttpError && error.status === 409)) setFailed(true);
    } finally {
      setAsking(false);
    }
  }

  let buttons;
  if (tutor.mode === "learner") {
    buttons = (
      <div className="tutor-levels">
        {LEVELS.map((level) => (
          <button key={level} type="button" disabled={busy || shown.has(level)} onClick={() => ask(level)}>
            {texts.level_labels[level]}
          </button>
        ))}
      </div>
    );
  } else {
    const nextLevel = revealed.length + 1; // system: always the next level
    const finished = shown.has(FULL_SOLUTION);
    const locked = countdown.locked && !finished;
    const help = lock?.requires_run === false ? texts.locked_help_no_run : texts.locked_help;
    buttons = (
      <>
        <button
          type="button"
          className={justUnlocked ? "tutor-ask just-unlocked" : "tutor-ask"}
          disabled={busy || finished || locked}
          aria-describedby={locked ? "hint-lock-help" : undefined}
          onClick={() => ask(nextLevel)}
        >
          {locked ? texts.locked_button : texts.ask_button}
        </button>
        {locked && (
          <p id="hint-lock-help" className="hint-lock">
            <ProgressRing fraction={1 - countdown.remainingMs / countdown.totalMs} />
            <span>{help.replace("{time}", formatSeconds(countdown.remainingMs))}</span>
          </p>
        )}
        <p className="sr-only" aria-live="polite">
          {announcement}
        </p>
      </>
    );
  }

  return (
    <aside className="card tutor" aria-label={texts.title} data-area="hints">
      <h2>{texts.title}</h2>
      {buttons}
      {failed && <p className="tutor-error">{errorText}</p>}
      {revealed.map((hint) => (
        <section key={hint.level} className="hint">
          <h3>{texts.level_labels[hint.level]}</h3>
          {hint.level === FULL_SOLUTION ? <pre className="hint-code">{hint.text}</pre> : <HintText text={hint.text} />}
        </section>
      ))}
    </aside>
  );
}

/**
 * Is the system tutor's button locked right now, and for how long? Re-renders every TICK_MS while locked.
 * The end of the countdown is computed on this computer's clock when the lock arrives (no clock sync needed:
 * it ends a little after the server's, never before). With requires_run = false, changing a blank unlocks it.
 */
function useLockCountdown(lock: HintLock | null, answers: string[]) {
  const unlockAt = useMemo(() => (lock ? Date.now() + lock.remaining_ms : 0), [lock]);
  const [now, setNow] = useState(() => Date.now());
  const shownAnswers = lock?.answers;
  const changed = lock?.requires_run === false && !!shownAnswers && answers.some((a, i) => a !== shownAnswers[i]);
  const locked = lock !== null && now < unlockAt && !changed;

  useEffect(() => {
    if (!locked) return;
    const timer = window.setInterval(() => setNow(Date.now()), TICK_MS);
    return () => window.clearInterval(timer);
  }, [locked]);

  const remainingMs = lock ? Math.max(0, Math.min(lock.remaining_ms, unlockAt - now)) : 0;
  return { locked, remainingMs, totalMs: lock?.total_ms || 1 };
}

/** When the button goes from locked to unlocked: a short highlight, and a sentence for screen readers. */
function useUnlockSignal(locked: boolean, unlockedText: string) {
  const wasLocked = useRef(locked);
  const [justUnlocked, setJustUnlocked] = useState(false);
  const [announcement, setAnnouncement] = useState("");

  useEffect(() => {
    if (locked) {
      wasLocked.current = true;
      setJustUnlocked(false);
      setAnnouncement("");
      return;
    }
    if (!wasLocked.current) return;
    wasLocked.current = false;
    setJustUnlocked(true);
    setAnnouncement(unlockedText);
    const timer = window.setTimeout(() => setJustUnlocked(false), HIGHLIGHT_MS);
    return () => window.clearTimeout(timer);
  }, [locked, unlockedText]);

  return { justUnlocked, announcement };
}

/** 24 300 ms -> "0:25" (rounded up, so it never shows 0:00 while still locked). */
function formatSeconds(ms: number): string {
  const seconds = Math.ceil(ms / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

/** A small ring that fills up while the lock's countdown runs (decorative: the text says the same). */
function ProgressRing({ fraction }: { fraction: number }) {
  const radius = 7;
  const circumference = 2 * Math.PI * radius;
  return (
    <svg className="progress-ring" width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
      <circle className="progress-ring-track" cx="9" cy="9" r={radius} />
      <circle
        className="progress-ring-value"
        cx="9"
        cy="9"
        r={radius}
        strokeDasharray={circumference}
        strokeDashoffset={circumference * (1 - Math.min(1, Math.max(0, fraction)))}
        transform="rotate(-90 9 9)"
      />
    </svg>
  );
}

/**
 * Hint (or chat reply) text with a tiny bit of formatting (see README "Writing hints"):
 *   ```code block```  -> monospace block (an optional first line like "python" is dropped)
 *   `inline code`     -> monospace
 *   **bold**          -> bold, only with `bold` (chat replies; hints are shown exactly as written)
 * Line breaks are kept.
 */
export function HintText({ text, bold = false }: { text: string; bold?: boolean }) {
  const pieces = text.split("```"); // odd positions are inside a code block
  return (
    <>
      {pieces.map((piece, position) => {
        if (position % 2 === 1) {
          const code = piece.replace(/^[a-z]*\n/, "").replace(/\n$/, "");
          return (
            <pre key={position} className="hint-code">
              {code}
            </pre>
          );
        }
        if (piece.trim() === "") return null;
        return (
          <p key={position} className="hint-text">
            {piece
              .trim()
              .split("`")
              .map((part, i) => {
                if (i % 2 === 1) return <code key={i}>{part}</code>;
                return bold ? <BoldText key={i} text={part} /> : part;
              })}
          </p>
        );
      })}
    </>
  );
}

function BoldText({ text }: { text: string }) {
  return <>{text.split("**").map((part, i) => (i % 2 === 1 ? <strong key={i}>{part}</strong> : part))}</>;
}
