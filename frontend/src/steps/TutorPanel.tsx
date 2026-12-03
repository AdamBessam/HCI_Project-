// The "AI Tutor" panel shown next to training problems (SPEC §6).
// The hints are identical in every version; only WHO decides which level is shown changes:
//   answer_first  one button -> shows the full solution (level 4), nothing else
//   system        one button -> shows the next level, 1 -> 2 -> 3 -> 4, disabled after level 4
//   learner       four buttons, any level in any order
// The server enforces these rules and logs every click (help_requested).
// All buttons look the same on purpose: the layout must not push towards one level.

import { useState } from "react";
import { HttpError, requestHelp } from "../api";
import type { RevealedHint, TutorState, TutorTexts } from "../types";

const LEVELS = [1, 2, 3, 4];
const FULL_SOLUTION = 4;

interface Props {
  token: string;
  stepIndex: number;
  tutor: TutorState; // mode + hints already shown (restored after a refresh)
  texts: TutorTexts;
  errorText: string;
  disabled: boolean; // true once the problem is being submitted
}

export default function TutorPanel({ token, stepIndex, tutor, texts, errorText, disabled }: Props) {
  const [revealed, setRevealed] = useState<RevealedHint[]>(tutor.revealed);
  const [asking, setAsking] = useState(false);
  const [failed, setFailed] = useState(false);

  const shown = new Set(revealed.map((hint) => hint.level));
  const busy = disabled || asking;

  async function ask(level: number) {
    setAsking(true);
    setFailed(false);
    try {
      const result = await requestHelp(token, stepIndex, level);
      setRevealed(result.revealed);
    } catch (error) {
      // 409: this problem is already over (e.g. the timer just submitted it). The next screen is coming.
      if (!(error instanceof HttpError && error.status === 409)) setFailed(true);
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
    // answer_first jumps to the full solution; system asks for the next level.
    const nextLevel = tutor.mode === "answer_first" ? FULL_SOLUTION : revealed.length + 1;
    buttons = (
      <button
        type="button"
        className="tutor-ask"
        disabled={busy || shown.has(FULL_SOLUTION)}
        onClick={() => ask(nextLevel)}
      >
        {texts.ask_button}
      </button>
    );
  }

  return (
    <aside className="card tutor" aria-label={texts.title}>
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
 * Hint text with a tiny bit of formatting (see README "Writing hints"):
 *   ```code block```  -> monospace block (an optional first line like "python" is dropped)
 *   `inline code`     -> monospace
 * Line breaks are kept.
 */
export function HintText({ text }: { text: string }) {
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
              .map((part, i) => (i % 2 === 1 ? <code key={i}>{part}</code> : part))}
          </p>
        );
      })}
    </>
  );
}
